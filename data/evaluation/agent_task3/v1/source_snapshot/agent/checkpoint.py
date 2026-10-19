"""Transactional, local task checkpoints with deterministic operation replay.

Successful external operations are restored, never called again. Pure control flow
is replayed to rebuild loop cursors/RRF routes without duplicating retry counters.
"""
import ctypes
import hashlib
import json
import os
import sqlite3
import uuid
from copy import deepcopy
from contextlib import contextmanager
from pathlib import Path
from time import time

ROOT = Path(__file__).resolve().parents[1]
VERSION = 1
NONRECOVERABLE = {'invalid_arguments', 'not_found', 'invalid_data', 'unknown_tool', 'result_validation_failed', 'access_denied'}

class TaskConflict(RuntimeError):
    pass

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def dependencies(client=None):
    files = {}
    for folder in ('agent', 'retrieval', 'ranking', 'tools'):
        for p in sorted((ROOT / folder).glob('*.py')):
            files[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
    from retrieval.catalog import PRODUCTS, DATA
    for p in (PRODUCTS, DATA / 'users.csv'):
        files[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    for p in sorted((ROOT / 'models').rglob('*')):
        if not p.is_file() or p.suffix not in {'.npz','.safetensors','.bin','.json'}:continue
        st = p.stat()
        files[str(p.relative_to(ROOT))] = [st.st_size, st.st_mtime_ns]
    result = {'version': VERSION, 'files': files, 'llm': None if client is None else
              [client.provider, client.model, client.endpoint, getattr(client, 'request_options', {})]}
    from agent.accounts import CURRENT_USER
    if CURRENT_USER.get():
        from agent.user_memory import account_memory
        result['account_profile'] = digest(account_memory(CURRENT_USER.get()))
    return result

def alive(pid):
    if not pid: return False
    if os.name == 'nt':
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle: return ctypes.get_last_error() == 5
        code = ctypes.c_ulong()
        try: return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally: kernel.CloseHandle(handle)
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except PermissionError: return True

class TaskStore:
    def __init__(self, path=None):
        self.path = Path(path or ROOT / 'data/agent_tasks/tasks.sqlite3')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated REAL NOT NULL)')
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=30)
        try:
            with db:yield db
        finally:db.close()
    def get(self, task_id):
        with self.connect() as db:
            row = db.execute('SELECT payload FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not row: raise KeyError(task_id)
        item = json.loads(row[0])
        if item['execution_status'] == 'running' and not alive(item.get('owner')):
            item['execution_status'] = 'interrupted'
        return item
    def create(self, request, fingerprint, task_id=None):
        task_id = task_id or uuid.uuid4().hex
        if len(task_id) != 32 or any(c not in '0123456789abcdef' for c in task_id):
            raise ValueError('Invalid task ID')
        item = dict(task_id=task_id, request=request, fingerprint=fingerprint,
                    execution_status='pending', owner=None, operations=[], failures=[], state=None, response=None)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT payload FROM tasks WHERE id=?', (task_id,)).fetchone()
            if old:
                previous = json.loads(old[0])
                if previous['request'] != request: raise TaskConflict('同一请求标识不能用于不同需求。')
                return previous, False
            db.execute('INSERT INTO tasks VALUES (?,?,?)', (task_id, json.dumps(item, ensure_ascii=False), time()))
        return item, True
    def save(self, item):
        with self.connect() as db:
            db.execute('UPDATE tasks SET payload=?,updated=? WHERE id=?',
                       (json.dumps(item, ensure_ascii=False, allow_nan=False), time(), item['task_id']))
    def claim(self, task_id, fingerprint):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM tasks WHERE id=?', (task_id,)).fetchone()
            if not row: raise KeyError(task_id)
            item = json.loads(row[0])
            if item['fingerprint'] != fingerprint: raise TaskConflict('目录、索引、画像、排序配置或模型配置已变化，请重新开始。')
            if item['execution_status'] == 'running' and alive(item.get('owner')):
                raise TaskConflict('任务正在执行，请勿重复恢复。')
            if item['execution_status'] in {'completed', 'clarify', 'out_of_scope', 'blocked', 'responded'}:
                raise TaskConflict('任务已结束或不支持恢复，请重新开始。')
            item.update(execution_status='running', owner=os.getpid())
            db.execute('UPDATE tasks SET payload=?,updated=? WHERE id=?',
                       (json.dumps(item, ensure_ascii=False), time(), task_id))
        return item

class Checkpoint:
    def __init__(self, store, item, after_commit=None):
        self.store, self.item, self.cursor = store, item, 0
        self.state = None
        self.after_commit = after_commit
    def save(self, state=None):
        if self.cursor < len(self.item['operations']): return
        if state is not None: self.item['state'] = state.model_dump(mode='json')
        self.store.save(self.item)
    def boundary(self):
        return deepcopy(self.item.get('boundary'))
    def finish_stage(self,state,analysis,rankings,route_ids,attempted,next_stage):
        if state.status!='running' or self.cursor<len(self.item['operations']):return
        self.item['boundary']={'state':state.model_dump(mode='json'),'analysis':analysis.model_dump(mode='json') if analysis else None,
            'rankings':deepcopy(rankings),'routes':[[q,m,r] for (q,m),r in route_ids.items()],
            'attempted':[list(t) for t in sorted(attempted)],'next_stage':next_stage,'cursor':self.cursor}
        self.save(state)
    def call(self, kind, args, execute, model):
        key = digest([kind, args])
        operations = self.item['operations']
        if self.cursor < len(operations):
            op = operations[self.cursor]
            if op['key'] != key: raise TaskConflict('执行路径与检查点不一致，请重新开始。')
            self.cursor += 1
            return model.model_validate(deepcopy(op['value']))
        value = execute()
        operations.append({'key': key, 'kind': kind, 'value': value.model_dump(mode='json')})
        self.cursor += 1
        self.save(self.state)
        if self.after_commit: self.after_commit(kind, self.cursor)
        return value
    def registry(self, original):
        checkpoint = self
        class CachedRegistry:
            def invoke(self, name, arguments, state=None, target=None):
                from agent.access import authorize_tool
                authorize_tool(name, arguments)
                from tools.agent_tools import ToolResult
                from agent.state import ToolCall
                key = digest([name, arguments, target])
                ops = checkpoint.item['operations']
                if checkpoint.cursor < len(ops):
                    op = ops[checkpoint.cursor]
                    if op['key'] != key: raise TaskConflict('工具执行路径已变化，请重新开始。')
                    checkpoint.cursor += 1
                    result = ToolResult.model_validate(deepcopy(op['value']))
                    state.tool_history.append(ToolCall.model_validate(op['history']))
                    state.warnings.extend(result.warnings)
                    if target: setattr(state, target, deepcopy(result.data['user_profile' if target == 'user_profile' else 'results']))
                    return result
                result = original.invoke(name, arguments, state, target)
                if result.status == 'success':
                    ops.append({'key': key, 'kind': name, 'value': result.model_dump(mode='json'),
                                'history': state.tool_history[-1].model_dump(mode='json')})
                    checkpoint.cursor += 1
                else:
                    checkpoint.item['failures'].append(state.tool_history[-1].model_dump(mode='json'))
                checkpoint.save(state)
                if result.status == 'success' and checkpoint.after_commit:
                    checkpoint.after_commit(name, checkpoint.cursor)
                return result
        return CachedRegistry()

def run_task(store, task_id, client=None, registry=None, after_commit=None, current_catalog=None, executor=None, on_plan=None):
    from agent.dynamic_memory import MemoryStore, PROFILE_SNAPSHOT
    from agent.accounts import CURRENT_USER, get_store
    item = store.get(task_id)
    snapshot = item['request'].get('memory_snapshot')
    if CURRENT_USER.get() and item['request'].get('user_id') != CURRENT_USER.get():
        raise TaskConflict('资源不存在。')
    if snapshot is not None:
        try:
            MemoryStore(get_store()).validate_snapshot(item['request']['user_id'], snapshot)
        except ValueError as exc:
            raise TaskConflict(str(exc)) from None
    binding = PROFILE_SNAPSHOT.set(snapshot)
    try:
        return _run_task(store, task_id, client, registry, after_commit, current_catalog, executor, on_plan)
    finally:
        PROFILE_SNAPSHOT.reset(binding)


def _run_task(store, task_id, client=None, registry=None, after_commit=None, current_catalog=None, executor=None, on_plan=None):
    from agent.planned_pipeline import run_planned_pipeline
    from agent.state import ToolCall
    item = store.claim(task_id, dependencies(client))
    checkpoint = Checkpoint(store, item, after_commit)
    request = item['request']
    args = {k: request[k] for k in ('query', 'user_id', 'mode', 'top_k', 'planner_mode', 'conversation') if k in request}
    try:
        state = (executor or run_planned_pipeline)(args.pop('query'), args.pop('user_id',None), args.pop('mode','rules'), args.pop('top_k',10), **args, client=client, planner_client=client, registry=registry, checkpoint=checkpoint, current_catalog=current_catalog,on_plan=on_plan)
        # Keep earlier unsuccessful attempts as diagnostics, without replaying them.
        current_failures = [h.model_dump(mode='json') for h in state.tool_history if h.status == 'failed']
        prior = item['failures'][:-len(current_failures)] if current_failures else item['failures']
        state.tool_history = [ToolCall.model_validate(h) for h in prior] + state.tool_history
        blocked = state.error and state.error.code in NONRECOVERABLE
        item.update(state=state.model_dump(mode='json'), owner=None,
                    execution_status=('blocked' if blocked else 'failed') if state.status == 'failed' else state.status)
        store.save(item)
        return state
    except TaskConflict:
        item.update(execution_status='blocked',owner=None)
        store.save(item)
        raise
    except BaseException:
        item.update(execution_status='interrupted', owner=None)
        store.save(item)
        raise

def progress(item):
    state = item.get('state') or {}
    return {'task_id':item['task_id'], 'execution_status':item['execution_status'],
            'resumable':item['execution_status'] in {'failed','interrupted','pending'},
            'steps':state.get('step_history', []), 'saved_operations':len(item['operations']),
            'retry_count':state.get('retry_count',0)}

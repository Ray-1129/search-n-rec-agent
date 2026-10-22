"""ASGI boundary: authenticate data APIs, bound bodies, and project responses."""
import json
import hashlib
import re
from uuid import uuid4

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from agent.access import ACCESS, AccessContext, project, require_input
from agent.safety import SafetyUnavailable, classify, message, public_result

DATA_PATHS = {'/search', '/product/ask', '/rag/ask', '/recall'}
DEV_PREFIXES = ('/query', '/vector', '/rerank', '/compare', '/recall/status', '/search/vector', '/search/rerank', '/search/multi', '/search/filtered')
MAX_JSON = 65536
MAX_RESPONSE = 4_000_000


def blocked_response(result, query=''):
    return dict(status='blocked', execution_status='blocked', resumable=False,
                query=query, message=message(result), answer='', results=[], steps=[], plan=None,
                counts={'candidates': 0, 'filtered': 0, 'returned': 0}, warnings=[],
                safety=public_result(result), conversation_id=None, clarification=None,
                error={'code': 'safety_blocked', 'message': message(result)})


def output_check(value):
    clean = project(value)
    ctx = ACCESS.get()
    key = hashlib.sha256(json.dumps(clean, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if key in ctx.output_checked:
        return clean
    texts = []
    def collect(v):
        if isinstance(v, dict):
            for key, item in v.items():
                if key == 'recommendation_reasons' and isinstance(item, list):
                    texts.extend(reason for reason in item if isinstance(reason, str))
                elif key in {'answer', 'text', 'quote', 'content', 'title', 'description', 'appearance_description'} and isinstance(item, str):
                    texts.append(item)
                else:
                    collect(item)
        elif isinstance(v, list):
            for item in v:
                collect(item)
    collect(clean)
    batch, length = [], 0
    def review():
        result = classify(json.dumps(batch, ensure_ascii=False), stage='output',
                          request_id=ctx.request_id, user_id=ctx.user_id)
        if result.decision != 'allow':
            raise PermissionError('输出未通过安全检查。')
    for text in dict.fromkeys(texts):
        if not text:
            continue
        if len(text) > 6000:
            raise SafetyUnavailable('输出过长，无法完成安全检查。')
        if length + len(text) > 6000:
            review(); batch, length = [], 0
        batch.append(text); length += len(text)
    if batch:
        review()
    ctx.output_checked.add(key)
    return clean


class SafetyMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        path = scope['path']
        # Experimental handlers remain available to offline Python evaluations only.
        if any(path == p or path.startswith(p + '/') for p in DEV_PREFIXES):
            return await JSONResponse({'detail': '实验接口不对在线用户开放。'}, 404)(scope, receive, send)
        data_api = path in DATA_PATHS or path.startswith(('/agent/', '/account/', '/product/'))
        if not data_api or path.endswith(('.js', '.css')):
            return await self.app(scope, receive, send)
        user = scope.get('state', {}).get('user')
        if not user:
            return await JSONResponse({'detail': '请先登录。'}, 401)(scope, receive, send)
        ctx = AccessContext(user_id=user['id'], request_id=uuid4().hex)
        binding = ACCESS.set(ctx)
        try:
            body = b''
            content_type = dict(scope.get('headers', [])).get(b'content-type', b'')
            json_write = scope['method'] in {'POST', 'PUT', 'PATCH'} and (
                path in DATA_PATHS or path in {'/agent/search', '/agent/recommend', '/agent/chat', '/account/profile', '/account/memories'} or
                bool(re.fullmatch(r'/agent/tasks/[0-9a-f]{32}/recommendations\.docx', path)) or
                (path.startswith('/agent/image/') and path != '/agent/image/recognize'))
            if json_write and b'application/json' not in content_type:
                return await JSONResponse({'detail': '请使用application/json。'}, 415)(scope, receive, send)
            if scope['method'] in {'POST', 'PUT', 'PATCH'} and b'application/json' in content_type:
                while True:
                    item = await receive()
                    if item['type'] == 'http.disconnect':
                        return
                    body += item.get('body', b'')
                    if len(body) > MAX_JSON:
                        return await JSONResponse({'detail': '请求过长。'}, 413)(scope, receive, send)
                    if not item.get('more_body'):
                        break
                try:
                    data = json.loads(body)
                    if data is None and path.endswith('/resume'):
                        data = {}
                    if not isinstance(data, dict):
                        raise ValueError()
                except (ValueError, UnicodeError):
                    return await JSONResponse({'detail': '请求必须为JSON对象。'}, 422)(scope, receive, send)
                async def replay():
                    return {'type': 'http.request', 'body': body, 'more_body': False}
                receive = replay
                if type(data.get('top_k')) is int and data['top_k'] > 50:
                    return await JSONResponse({'detail': '最多返回50条商品。'}, 422)(scope, receive, send)
                # Agent search needs ownership/context resolution before classification.
                if path != '/agent/search' and not path.endswith('/resume'):
                    if path in DATA_PATHS or path.startswith('/agent/image/') or path in {'/account/profile', '/account/memories'}:
                        result = await run_in_threadpool(require_input, json.dumps(data, ensure_ascii=False),
                                                        stage='memory' if path.startswith('/account/') else 'input')
                        if result.decision != 'allow':
                            return await JSONResponse({'detail': message(result), 'safety': public_result(result)}, 403)(scope, receive, send)
            start, chunks, size = None, [], 0
            async def capture(item):
                nonlocal start, size
                if item['type'] == 'http.response.start':
                    start = item
                elif item['type'] == 'http.response.body':
                    size += len(item.get('body', b''))
                    export = (scope['method'] == 'POST' and
                              re.fullmatch(r'/agent/tasks/[0-9a-f]{32}/recommendations\.docx', path) and start and
                              dict(start.get('headers', [])).get(b'content-type', b'').startswith(
                                  b'application/vnd.openxmlformats-officedocument.wordprocessingml.document'))
                    if size > (10 * 1024 * 1024 if export else MAX_RESPONSE):
                        raise SafetyUnavailable('返回内容超过安全检查上限。')
                    chunks.append(item.get('body', b''))
            await self.app(scope, receive, capture)
            if start is None:
                return
            headers = dict(start.get('headers', []))
            if b'application/json' in headers.get(b'content-type', b''):
                value = project(json.loads(b''.join(chunks)))
                check = start['status'] < 400 and (path in DATA_PATHS or path.startswith('/product/') or path == '/account/chats' or
                        (path.startswith('/agent/') and path not in {'/agent/models', '/agent/image/status'}))
                if check and value.get('status') != 'blocked':
                    try:
                        value = await run_in_threadpool(output_check, value)
                    except PermissionError:
                        value = {'detail': '回答未通过安全检查，请重新提交公开商品查询。'}
                        start['status'] = 403
                encoded = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
                start['headers'] = [(k, v) for k, v in start.get('headers', []) if k not in {b'content-length', b'etag'}]
                start['headers'].append((b'content-length', str(len(encoded)).encode()))
                chunks = [encoded]
            await send(start)
            await send({'type': 'http.response.body', 'body': b''.join(chunks)})
        except PermissionError:
            await JSONResponse({'detail': '操作或资料未通过权限与安全检查。'}, 403)(scope, receive, send)
        except HTTPException as exc:
            await JSONResponse({'detail': exc.detail}, exc.status_code)(scope, receive, send)
        except SafetyUnavailable as exc:
            await JSONResponse({'detail': str(exc)}, 503)(scope, receive, send)
        finally:
            ACCESS.reset(binding)

"""python -m evaluation.model_comparison: prepare, smoke, run, report.

Formal live execution requires an explicit human review attestation bound to the dataset hashes.
"""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from retrieval.catalog import ROOT, PRODUCTS, load_products
from evaluation.model_comparison_data import (make_questions, make_smoke_questions, build_qrels,
                                              validate_dataset, write_review)
from evaluation.model_comparison_metrics import normalize_usage

DEFAULT_DATA = ROOT / 'data/evaluation/model_comparison'
PRICES = Path(__file__).with_name('model_comparison_prices.json')
MODELS = ('default', 'qwen_plus')
REQUIRED_MODELS = {'default': 'deepseek-flash', 'qwen_plus': 'qwen-plus'}
DATA_FILES = ('questions.jsonl', 'qrels.jsonl', 'products.jsonl', 'smoke_questions.jsonl', 'smoke_qrels.jsonl')


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def json_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def read_jsonl(path):
    # Never silently discard a damaged/torn journal: preserves billing evidence.
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()] if Path(path).exists() else []


def write_jsonl(path, rows):
    Path(path).write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


def append_jsonl(path, row):
    with Path(path).open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())


def source_hashes():
    paths = []
    for directory in ('agent', 'tools', 'retrieval', 'ranking', 'evaluation', 'backend'):
        paths.extend((ROOT / directory).glob('*.py'))
    paths.append(ROOT / 'main.py')
    paths.extend(p for p in (ROOT / 'backend/static').iterdir() if p.suffix in ('.html', '.js'))
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)}


def archive_sources(directory, hashes):
    for name, checksum in hashes.items():
        if digest(ROOT / name) != checksum:
            raise ValueError('Source changed while archiving')
        destination = directory / 'source_snapshot' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)


def asset_hashes():
    from retrieval.vector_search import INDEX_PATH, MODEL_DIR as EMBEDDING_DIR
    from ranking.reranker import MODEL_DIR as RERANK_DIR
    paths = [INDEX_PATH]
    paths.extend(p for p in RERANK_DIR.rglob('*') if p.is_file())
    # Snapshot paths contain the actual embedding model/tokenizer files, not lock/temp files.
    paths.extend(p for p in EMBEDDING_DIR.rglob('*') if p.is_file() and
                 ('snapshots' in p.parts or 'blobs' in p.parts) and not p.name.endswith('.incomplete'))
    if not INDEX_PATH.is_file() or not any(p.suffix == '.safetensors' for p in paths if RERANK_DIR in p.parents):
        raise ValueError('Local embedding index/reranker assets missing; prepare them before benchmarking')
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(set(paths))}


def runtime_snapshot(include_assets=True):
    versions = {}
    for package in ('pydantic', 'numpy', 'torch', 'transformers', 'sentence-transformers', 'faiss-cpu'):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    from agent.query_enhancement import SYSTEM
    from agent.planner import PROMPT
    from retrieval.vector_search import MODEL_ID, MODEL_REVISION
    from ranking.reranker import MODEL_ID as RERANK_ID, REVISION
    head = subprocess.run(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'],
                          cwd=ROOT, capture_output=True, text=True)
    return dict(source_hashes=source_hashes(), catalog_file_sha256=digest(PRODUCTS),
                asset_hashes=asset_hashes() if include_assets else {},
                prompt_hashes={'intent': json_hash(SYSTEM), 'planner': json_hash(PROMPT)},
                embedding={'id': MODEL_ID, 'revision': MODEL_REVISION},
                reranker={'id': RERANK_ID, 'revision': REVISION},
                git_head=head.stdout.strip() if head.returncode == 0 else None,
                python=platform.python_version(), packages=versions,
                threads={name: os.environ.get(name) for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS')},
                parameters={'mode': 'llm', 'planner_mode': 'rules', 'top_k': 10, 'user_id': None,
                            'temperature': 0, 'intent_max_tokens': 1600, 'plan_max_tokens': 2000,
                            'thinking': False, 'bootstrap_repeats': 2000, 'seed': 20261010})


def dataset_hashes(directory):
    return {f: digest(directory / f) for f in DATA_FILES}


def review_attestation(directory):
    review = read_json(directory / 'review.json')
    questions = read_jsonl(directory / 'questions.jsonl')
    ready = {q['id'] for q in questions if q['expected']['status'] == 'ready'}
    if (review.get('confirmed') is not True or not str(review.get('reviewer', '')).strip() or
            not review.get('confirmed_at') or review.get('dataset_hashes') != dataset_hashes(directory) or
            set(review.get('reviewed_question_ids', [])) != {q['id'] for q in questions} or
            set(review.get('reviewed_qrels_ids', [])) != ready):
        raise ValueError('Human review pending/stale. Review review.html and complete review.json; no formal API calls sent.')
    return review


def prepare(directory, freeze=False, refresh=False):
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'freeze.json').exists():
        raise ValueError('Dataset already frozen; create a new directory for a revised experiment')
    if not (directory / 'questions.jsonl').exists():
        if any((directory / f).exists() for f in DATA_FILES):
            raise ValueError('Partial existing dataset: inspect rather than overwrite')
        products = load_products()
        questions = make_questions(products)
        smoke = make_smoke_questions(products)
        for name, rows in [('products.jsonl', products), ('questions.jsonl', questions),
                           ('qrels.jsonl', build_qrels(questions, products)),
                           ('smoke_questions.jsonl', smoke), ('smoke_qrels.jsonl', build_qrels(smoke, products))]:
            write_jsonl(directory / name, rows)
    products = read_jsonl(directory / 'products.jsonl')
    questions, qrels = read_jsonl(directory / 'questions.jsonl'), read_jsonl(directory / 'qrels.jsonl')
    validate_dataset(questions, qrels, products)
    validate_dataset(read_jsonl(directory / 'smoke_questions.jsonl'), read_jsonl(directory / 'smoke_qrels.jsonl'), products, formal=False)
    if json_hash(products) != json_hash(load_products()):
        raise ValueError('Draft catalog differs from live catalog; use a new benchmark directory')
    write_review(directory, questions, qrels, products)
    hashes = dataset_hashes(directory)
    if not (directory / 'review.json').exists():
        write_json(directory / 'review.json', dict(confirmed=False, reviewer='', confirmed_at=None,
                   dataset_hashes=hashes, reviewed_question_ids=[], reviewed_qrels_ids=[],
                   instruction='只有实际逐题检查意图及全量标签后才确认。文件编辑后需更新dataset_hashes。'))
    if freeze:
        review = review_attestation(directory)
        snapshot = runtime_snapshot()
        write_review(directory, questions, qrels, products, reviewer=review['reviewer'])
        write_json(directory / 'freeze.json', dict(created_at=now(), dataset_hashes=hashes,
                   review_sha256=digest(directory / 'review.json'), reviewer=review['reviewer'], runtime=snapshot))
    else:
        write_json(directory / 'draft.manifest.json', dict(created_at=now(), dataset_hashes=hashes,
                   question_count=len(questions), relevant_label_count=sum(len(r['grades']) for r in qrels),
                   human_review='pending', synthetic_only=True))
    print(json.dumps({'dataset': str(directory), 'questions': len(questions), 'frozen': freeze,
                      'human_review': 'confirmed' if freeze else 'pending'}, ensure_ascii=False))


def check_frozen(directory, snapshot):
    frozen = read_json(directory / 'freeze.json')
    review_attestation(directory)
    if (frozen['dataset_hashes'] != dataset_hashes(directory) or
            frozen['review_sha256'] != digest(directory / 'review.json') or frozen['runtime'] != snapshot):
        raise ValueError('Frozen dataset/review/code/assets/runtime changed; no formal API calls sent')
    return frozen


class JournalObserver:
    def __init__(self, path, trial, secrets=()):
        self.path, self.trial, self.secrets = path, trial, [s for s in secrets if s]
        self.request_number = 0

    def redact(self, value):
        if not isinstance(value, str):
            return None
        for secret in self.secrets:
            value = value.replace(secret, '[REDACTED]')
        value = re.sub(r'(?i)Bearer\s+[\w.\-]+|\bsk-[\w\-]+', '[REDACTED]', value)
        value = re.sub(r'(?i)(api[_ -]?key\s*[=:]\s*)[^\s,;"\'}]+', r'\1[REDACTED]', value)
        return value

    def redact_tree(self, value):
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, list):
            return [self.redact_tree(v) for v in value]
        if isinstance(value, dict):
            return {self.redact(k): self.redact_tree(v) for k, v in value.items()}
        return value

    def __call__(self, event):
        # Strict allowlist: never serialize the response object/headers/endpoint arbitrarily.
        record = dict(trial_id=self.trial['trial_id'], question_id=self.trial['question_id'],
                      model=self.trial['model'], phase=self.trial['phase'], recorded_at=now(), event=event['event'])
        if event['event'] == 'request':
            self.request_number += 1
            response = event.get('response')
            response = response if isinstance(response, dict) else {}
            choices = response.get('choices')
            first = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
            message = first.get('message')
            message = message if isinstance(message, dict) else {}
            record.update(request_number=self.request_number, attempt=event['attempt'],
                          requested_model=event['requested_model'], actual_model=self.redact(response.get('model')),
                          started_at=event['started_at'], http_status=event['http_status'],
                          error=event['error'], retry_scheduled=event['retry_scheduled'],
                          latency_ms=event['latency_ms'], usage=normalize_usage(response),
                          finish_reason=self.redact(first.get('finish_reason')),
                          output=self.redact(message.get('content')))
        else:
            record.update(stage=event.get('stage'), valid=event.get('valid'), error=event.get('error'))
        append_jsonl(self.path, record)


def identity(client):
    return dict(model_id=client.model, provider=client.provider, endpoint_sha256=json_hash(client.endpoint),
                request_options=getattr(client, 'request_options', {}), deepseek=client.is_deepseek)


def price_cards(path, clients):
    value = read_json(path)
    if value.get('currency') != 'CNY':
        raise ValueError('Price file must use CNY per million tokens')
    if not isinstance(value.get('models'), dict) or not value.get('checked_at') or not value.get('billing_basis'):
        raise ValueError('Price file requires models, checked_at and billing_basis')
    for selection, client in clients.items():
        card = value.get('models', {}).get(selection)
        if card and (card.get('model_id') != client.model or
                     card.get('endpoint_host') != urlsplit(client.endpoint).hostname):
            card['verified'] = False
            card['note'] = '配置模型/地域与价格卡不一致，成本未知。'
        if card and card.get('verified'):
            if type(card.get('max_input_tokens')) is not int or card['max_input_tokens'] <= 0:
                raise ValueError('Price input tier must be a positive integer')
            for rates in (card.get('rates'), card.get('peak_rates', card.get('rates'))):
                if not isinstance(rates, dict) or any(type(rates.get(k)) not in (int, float) or
                    not math.isfinite(rates[k]) or rates[k] < 0 for k in ('input', 'cached_input', 'output')):
                    raise ValueError('Invalid price rates; require finite nonnegative CNY per million tokens')
    return value


def warmup():
    from retrieval.hybrid_search import hybrid_search
    from ranking.reranker import rerank_products
    found = hybrid_search('奶瓶', 5)
    if not found:
        raise ValueError('Local retrieval preflight returned no products')
    rerank_products('奶瓶', found, 5)


def run_trial(question, model, phase, client, directory, pipeline=None):
    from agent.planned_pipeline import run_planned_pipeline
    pipeline = pipeline or run_planned_pipeline
    trial = dict(trial_id=uuid.uuid4().hex, question_id=question['id'], model=model, phase=phase)
    append_jsonl(directory / 'events.jsonl', dict(trial, event='start', recorded_at=now()))
    observer = JournalObserver(directory / 'events.jsonl', trial, (client.api_key,))
    client.observer = observer
    started = time.perf_counter()
    try:
        state = pipeline(question['query'], mode='llm', planner_mode='llm' if phase == 'plan' else 'rules',
                         user_id=None, top_k=10, client=client, planner_client=client, plan_only=phase == 'plan')
        result = dict(trial, query=question['query'], status=state.status,
                      intent=state.intent.model_dump() if state.intent else None,
                      plan=state.plan.model_dump() if state.plan else None,
                      rewritten_queries=state.rewritten_queries,
                      candidate_ids=[p.product_id for p in state.candidates],
                      filtered_ids=[p.product_id for p in state.filtered_candidates],
                      result_ids=[p.product_id for p in state.results],
                      results=[p.model_dump() for p in state.results],
                      search_rounds=state.search_rounds, routing_history=state.routing_history,
                      validation=state.validation_report.model_dump() if state.validation_report else None,
                      error=state.error.model_dump() if state.error else None)
    except Exception as exc:
        # Do not serialize exception messages: transports may embed credentials or URLs.
        result = dict(trial, query=question['query'], status='failed', intent=None, plan=None,
                      result_ids=[], error={'code': type(exc).__name__})
    finally:
        client.observer = None
    result.update(latency_ms=(time.perf_counter() - started) * 1000, completed_at=now())
    result = observer.redact_tree(result)
    append_jsonl(directory / 'results.jsonl', result)
    return result


def recover_interrupted(directory):
    results = read_jsonl(directory / 'results.jsonl')
    completed = {r['trial_id'] for r in results}
    for event in read_jsonl(directory / 'events.jsonl'):
        if event.get('event') == 'start' and event['trial_id'] not in completed:
            record = {k: event[k] for k in ('trial_id', 'question_id', 'model', 'phase')}
            append_jsonl(directory / 'events.jsonl', dict(record, event='interrupted', recorded_at=now()))
            append_jsonl(directory / 'results.jsonl', dict(record, status='failed', intent=None, plan=None,
                         result_ids=[], latency_ms=None, completed_at=now(), error={'code': 'interrupted_unknown_billing'}))
            completed.add(event['trial_id'])


def execute(directory, run_directory, smoke=False, phases=('main', 'plan'), prices=PRICES):
    from agent.model_registry import model_client, require_model
    run_directory = run_directory.resolve()
    if directory.resolve() == run_directory:
        raise ValueError('Run output must be separate from the dataset directory')
    # Human-review gate runs before model initialization or any billable request.
    if not smoke and not (directory / 'freeze.json').exists():
        raise ValueError('Human review and prepare --freeze required before run; no formal API calls sent')
    snapshot = runtime_snapshot()
    frozen = check_frozen(directory, snapshot) if not smoke else None
    data_hashes = dataset_hashes(directory)
    products = read_jsonl(directory / 'products.jsonl')
    prefix = 'smoke_' if smoke else ''
    questions = read_jsonl(directory / f'{prefix}questions.jsonl')
    qrels = read_jsonl(directory / f'{prefix}qrels.jsonl')
    validate_dataset(questions, qrels, products, formal=not smoke)
    if json_hash(products) != json_hash(load_products()):
        raise ValueError('Benchmark catalog differs from current catalog')
    clients = {selection: model_client(selection) for selection in MODELS}
    for selection, client in clients.items():
        require_model(selection, client)
        if client.model != REQUIRED_MODELS[selection]:
            raise ValueError('Selected models do not match DeepSeek Flash / Qwen Plus benchmark')
    cards = price_cards(prices, clients)
    signature = dict(dataset_hashes=data_hashes, runtime=snapshot,
                     model_identities={s: identity(c) for s, c in clients.items()}, prices=cards,
                     phases=list(phases), smoke=smoke, question_count=len(questions),
                     freeze_sha256=digest(directory / 'freeze.json') if frozen else None)
    run_directory.mkdir(parents=True, exist_ok=True)
    lock = run_directory / 'run.lock'
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(descriptor, str(os.getpid()).encode())
        if (run_directory / 'run.json').exists():
            previous = read_json(run_directory / 'run.json')
            if previous['signature'] != signature:
                raise ValueError('Resume signature changed. Use a new run directory; never overwrite formal results')
        else:
            if any((run_directory / f).exists() for f in ('results.jsonl', 'events.jsonl')):
                raise ValueError('Orphan journal without run metadata; inspect before running')
            write_json(run_directory / 'run.json', dict(created_at=now(), signature=signature,
                       dataset_directory=str(directory.resolve()), human_review=bool(frozen)))
            archive_sources(run_directory, snapshot['source_hashes'])
        print('Local retrieval/reranker warmup (no LLM calls)', flush=True)
        try:
            warmup()
        except Exception as exc:
            write_json(run_directory / 'preflight_failure.json', dict(recorded_at=now(),
                       stage='local_warmup', error_type=type(exc).__name__, api_requests_sent=0))
            raise ValueError('Local model warmup failed; see preflight_failure.json. No API calls sent.') from None
        recover_interrupted(run_directory)
        rows = read_jsonl(run_directory / 'results.jsonl')
        completed = {(r['phase'], r['question_id'], r['model']) for r in rows}
        if len(completed) != len(rows):
            raise ValueError('Duplicate trial keys in journal')
        for phase in phases:
            for index, question in enumerate(questions):
                for model in (MODELS if index % 2 == 0 else MODELS[::-1]):
                    key = (phase, question['id'], model)
                    if key in completed:
                        continue
                    if source_hashes() != snapshot['source_hashes'] or digest(PRODUCTS) != snapshot['catalog_file_sha256'] or dataset_hashes(directory) != data_hashes:
                        raise ValueError('Code/catalog/dataset changed during run; stopped before next request')
                    current = model_client(model)
                    if identity(current) != signature['model_identities'][model]:
                        raise ValueError('Model configuration changed during run')
                    require_model(model, current)
                    result = run_trial(question, model, phase, current, run_directory)
                    completed.add(key)
                    print(f'{phase} {question["id"]} {model}: {result["status"]} ({result["latency_ms"]:.0f} ms)', flush=True)
        if asset_hashes() != snapshot['asset_hashes']:
            raise ValueError('Assets changed during run; results cannot be presented as a frozen experiment')
        write_json(run_directory / 'completion.json', dict(completed_at=now(), trials=len(completed),
                   expected=len(questions) * len(MODELS) * len(phases), signature_sha256=json_hash(signature)))
    finally:
        os.close(descriptor)
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--dataset', type=Path, default=DEFAULT_DATA)
    prep.add_argument('--freeze', action='store_true')
    prep.add_argument('--refresh-review', action='store_true')
    for name in ('smoke', 'run'):
        run = sub.add_parser(name)
        run.add_argument('--dataset', type=Path, default=DEFAULT_DATA)
        run.add_argument('--output', type=Path, required=True)
        run.add_argument('--phase', choices=('both', 'main', 'plan'), default='both')
        run.add_argument('--prices', type=Path, default=PRICES)
    report = sub.add_parser('report')
    report.add_argument('--run', type=Path, required=True)
    report.add_argument('--allow-report-revision', action='store_true', help='仅允许报告逻辑修订，评分代码必须与冻结版本一致')
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            prepare(args.dataset, args.freeze, args.refresh_review)
        elif args.command in ('smoke', 'run'):
            phases = ('main', 'plan') if args.phase == 'both' else (args.phase,)
            execute(args.dataset, args.output, args.command == 'smoke', phases, args.prices)
            from evaluation.model_comparison_report import report_run
            report_run(args.output)
        else:
            from evaluation.model_comparison_report import report_run
            report_run(args.run, allow_report_revision=args.allow_report_revision)
    except (ValueError, OSError) as exc:
        # Errors produced here are controlled local validation errors; live exception messages aren't logged.
        parser.exit(2, f'{type(exc).__name__}: {exc}\n')


if __name__ == '__main__':
    main()

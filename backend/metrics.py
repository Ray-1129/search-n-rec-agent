"""Bounded, process-local JSON metrics; no request text or identity labels."""
import json
from datetime import datetime, timezone
from threading import Lock
from time import perf_counter
from fastapi import APIRouter, Request
from pydantic import BaseModel
from backend.auth import current_user


class RouteMetrics(BaseModel):
    method: str
    route: str
    requests: int
    errors: int
    average_ms: float
    max_ms: float
    statuses: dict[str, int]
    agent_statuses: dict[str, int]


class MetricsResponse(BaseModel):
    scope: str
    started_at: str
    uptime_seconds: float
    requests: int
    errors: int
    routes: list[RouteMetrics]
    search_cache: dict
    rerank_cache: dict = {}


class Metrics:
    def __init__(self):
        self.lock = Lock()
        self.started = perf_counter()
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.rows = {}

    def record(self, method, route, status, elapsed, business=None):
        with self.lock:
            row = self.rows.setdefault((method, route), dict(method=method, route=route,
                requests=0, errors=0, total_ms=0., max_ms=0., statuses={}, agent_statuses={}))
            row['requests'] += 1
            row['errors'] += int(status >= 400)
            row['total_ms'] += elapsed
            row['max_ms'] = max(row['max_ms'], elapsed)
            key = str(status)
            row['statuses'][key] = row['statuses'].get(key, 0) + 1
            if business:
                row['agent_statuses'][business] = row['agent_statuses'].get(business, 0) + 1

    def snapshot(self):
        with self.lock:
            rows = [{**r, 'statuses': dict(r['statuses']), 'agent_statuses': dict(r['agent_statuses']),
                     'average_ms': round(r['total_ms'] / r['requests'], 3), 'max_ms': round(r['max_ms'], 3)}
                    for _, r in sorted(self.rows.items())]
        for row in rows:
            row.pop('total_ms')
        return dict(scope='process', started_at=self.started_at,
                    uptime_seconds=round(perf_counter() - self.started, 3),
                    requests=sum(r['requests'] for r in rows), errors=sum(r['errors'] for r in rows), routes=rows)


metrics = Metrics()
router = APIRouter(tags=['Task 4 Backend'])


@router.get('/metrics', response_model=MetricsResponse, summary='当前进程的聚合运行指标')
def get_metrics(http: Request):
    current_user(http)
    from retrieval.search_cache import get_search_cache
    from ranking.reranker import get_rerank_cache
    return {**metrics.snapshot(), 'search_cache': get_search_cache().snapshot(),
            'rerank_cache': get_rerank_cache().snapshot()}


class MetricsMiddleware:
    def __init__(self, app):
        self.app = app
        self.templates = None

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['path'] == '/metrics':
            return await self.app(scope, receive, send)
        started, status, chunks, size = perf_counter(), 500, [], 0
        collect = scope['path'] in {'/agent/search', '/agent/recommend', '/agent/chat'} or scope['path'].endswith('/resume')
        async def capture(item):
            nonlocal status, size
            if item['type'] == 'http.response.start':
                status = item['status']
            elif collect and item['type'] == 'http.response.body':
                size += len(item.get('body', b''))
                if size <= 4_000_000:
                    chunks.append(item.get('body', b''))
            await send(item)
        from retrieval.performance import trace_request
        try:
            with trace_request('http') as trace:
                try:
                    await self.app(scope, receive, capture)
                finally:
                    trace['status'] = status
                    trace['route'] = getattr(scope.get('route'), 'path', '<unmatched>')
        finally:
            route = getattr(scope.get('route'), 'path', None)
            if route is None:
                # Authentication may short-circuit before routing. Match templates,
                # never put arbitrary raw URLs into metric labels.
                from starlette.routing import compile_path
                if self.templates is None:
                    self.templates = [(path, compile_path(path)[0], set(operations))
                                      for path, operations in scope['app'].openapi()['paths'].items()]
                route = '<unmatched>'
                for path, pattern, methods in self.templates:
                    if scope['method'].lower() in methods and pattern.fullmatch(scope['path']):
                        route = path
                        break
            business = None
            if collect and status < 400 and size <= 4_000_000:
                try:
                    value = json.loads(b''.join(chunks)).get('status')
                    if value in {'completed', 'clarify', 'blocked', 'failed', 'responded',
                                 'running', 'interrupted', 'out_of_scope', 'answered',
                                 'evidence_only', 'insufficient_evidence'}:
                        business = value
                except (ValueError, AttributeError):
                    pass
            method = scope['method'] if scope['method'] in {'GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'} else 'OTHER'
            metrics.record(method, route, status, (perf_counter() - started) * 1000, business)

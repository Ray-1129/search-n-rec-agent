"""Optional process-owned Redis cache for non-personalized retrieval results."""
import atexit
from copy import deepcopy
import hashlib
import json
import math
import os
from functools import lru_cache
from threading import Lock
from time import monotonic

RETRIEVAL_VERSION = 1
METHODS = ('bm25', 'vector', 'hybrid', 'rerank')


def cache_key(method, query, top_k, version, prefix='search-cache:v1'):
    payload = json.dumps([RETRIEVAL_VERSION, query.strip(), top_k, version],
                         ensure_ascii=False, sort_keys=True, allow_nan=False)
    return f'{prefix}:{method}:' + hashlib.sha256(payload.encode()).hexdigest()


def valid_results(value, top_k, method):
    if not isinstance(value, list) or len(value) > top_k:
        return False
    if method == 'rerank':
        return (all(isinstance(p, dict) and set(p) == {'product_id', 'score'} and
                    isinstance(p['product_id'], str) and p['product_id'] and
                    type(p['score']) in (int, float) and math.isfinite(p['score']) for p in value)
                and len({p['product_id'] for p in value}) == len(value))
    ids = set()
    for row in value:
        if not isinstance(row, dict):
            return False
        if any(not isinstance(row.get(k), str) for k in ('product_id', 'title', 'category', 'brand')):
            return False
        if not row['product_id'] or row['product_id'] in ids or not isinstance(row.get('attributes'), dict):
            return False
        ids.add(row['product_id'])
        if any(type(row.get(k)) not in (int, float) for k in ('price', 'score')):
            return False
        if any(not math.isfinite(row[k]) for k in ('price', 'score')) or row['price'] < 0:
            return False
        if method == 'hybrid' and (not isinstance(row.get('sources'), list) or
                any(not isinstance(row.get(k), dict) for k in ('route_scores', 'route_ranks'))):
            return False
        if method == 'hybrid':
            sources = row['sources']
            if (not sources or any(s not in ('bm25', 'vector') for s in sources) or
                    len(set(sources)) != len(sources) or
                    set(row['route_scores']) != set(sources) or set(row['route_ranks']) != set(sources)):
                return False
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in row['route_scores'].values()):
                return False
            if any(type(v) is not int or v < 1 for v in row['route_ranks'].values()):
                return False
    return True


class SearchCache:
    def __init__(self, *, enabled=False, client=None, ttl=300, empty_ttl=30,
                 prefix='search-cache:v1', clock=monotonic):
        self.enabled, self.client = enabled, client
        self.ttl, self.empty_ttl, self.prefix = ttl, empty_ttl, prefix
        self.clock, self.retry_at = clock, 0
        self.lock = Lock()
        self.rows = {m: dict(hit=0, miss=0, skipped=0, errors=0, writes=0) for m in METHODS}

    def count(self, method, event):
        with self.lock:
            self.rows[method][event] += 1

    def snapshot(self):
        with self.lock:
            return dict(scope='process', enabled=self.enabled, methods=deepcopy(self.rows))

    def failed(self, method):
        with self.lock:
            self.rows[method]['errors'] += 1
            self.retry_at = self.clock() + 5

    def connection(self):
        with self.lock:
            if self.client is None:
                from redis import Redis
                from redis.backoff import NoBackoff
                from redis.retry import Retry
                self.client = Redis.from_url(os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379/0'),
                    socket_connect_timeout=.2, socket_timeout=.2,
                    retry=Retry(NoBackoff(), 0), retry_on_timeout=False)
            return self.client

    def search(self, method, query, top_k, version, compute):
        if not self.enabled or self.clock() < self.retry_at:
            self.count(method, 'skipped')
            return compute()
        key = cache_key(method, query, top_k, version, self.prefix)
        try:
            client = self.connection()
            from retrieval.performance import span
            with span('redis.' + method + '.get'):
                raw = client.get(key)
        except Exception:
            # Only cache operations are caught; retrieval exceptions propagate.
            self.failed(method)
            return compute()
        if raw is not None:
            try:
                value = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                if not valid_results(value, top_k, method):
                    raise ValueError('Invalid cached result')
                self.count(method, 'hit')
                return value
            except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
                self.count(method, 'errors')
        self.count(method, 'miss')
        result = compute()
        try:
            if not valid_results(result, top_k, method):
                raise ValueError('Invalid result for cache')
            payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
            with span('redis.' + method + '.set'):
                client.set(key, payload, ex=self.ttl if result else self.empty_ttl)
            self.count(method, 'writes')
        except Exception:
            self.failed(method)
        return deepcopy(result)

    def close(self):
        with self.lock:
            client, self.client = self.client, None
        if client is not None:
            client.close()


@lru_cache(maxsize=1)
def get_search_cache():
    enabled = os.environ.get('SEARCH_CACHE_ENABLED', 'false').lower() == 'true'
    ttl = int(os.environ.get('SEARCH_CACHE_TTL_SECONDS', '300'))
    if ttl <= 0:
        raise ValueError('SEARCH_CACHE_TTL_SECONDS must be positive')
    cache = SearchCache(enabled=enabled, ttl=ttl)
    atexit.register(cache.close)
    return cache

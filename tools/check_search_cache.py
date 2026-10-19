"""Real Redis acceptance; dedicated keys only, no flush commands."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter, sleep
from uuid import uuid4
from unittest.mock import patch

from retrieval.search_cache import SearchCache
from retrieval.keyword_search import search_by_keyword
from retrieval.vector_search import vector_search
from retrieval.hybrid_search import hybrid_search


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='data/search/redis_acceptance.json')
    args = parser.parse_args()
    report = {'status': 'failed', 'methods': {}, 'scope': 'retrieval only; models warmed before timing',
              'started_at': datetime.now(timezone.utc).isoformat(),
              'query': '宝宝辅食奶锅', 'top_k': 10, 'samples_per_scenario': 1,
              'ttl_seconds': 1}
    cache = SearchCache(enabled=True, ttl=1, empty_ttl=1,
                        prefix='search-cache:acceptance:' + uuid4().hex)
    try:
        cache.connection().ping()
        server = cache.connection().info('server')
        report['server'] = {k: server.get(k) for k in ('redis_version', 'redis_mode', 'os', 'tcp_port')}
        for method, search in [('bm25', search_by_keyword), ('vector', vector_search), ('hybrid', hybrid_search)]:
            def call():
                started = perf_counter()
                result = search('宝宝辅食奶锅', 10)
                return result, round((perf_counter() - started) * 1000, 3)
            with patch('retrieval.search_cache.get_search_cache', return_value=cache):
                cache.enabled = False
                call()  # Warm model/index, excluded from timings.
                baseline, baseline_ms = call()
                cache.enabled = True
                cold, miss_ms = call()
                warm, hit_ms = call()
                assert baseline == cold == warm
                assert cache.rows[method]['hit'] == 1
                sleep(1.1)
                expired, expiry_ms = call()
                assert expired == baseline and cache.rows[method]['miss'] == 2
                # Exercise a real refused Redis connection without stopping a shared server.
                from redis import Redis
                from redis.retry import Retry
                from redis.backoff import NoBackoff
                unavailable = Redis.from_url('redis://127.0.0.1:0/0', socket_connect_timeout=.2,
                                             socket_timeout=.2, retry=Retry(NoBackoff(), 0))
                broken = SearchCache(enabled=True, client=unavailable)
                try:
                    with patch('retrieval.search_cache.get_search_cache', return_value=broken):
                        fallback, fallback_ms = call()
                    assert fallback == baseline and broken.rows[method]['errors'] == 1
                    with patch('retrieval.search_cache.get_search_cache', return_value=broken):
                        cooldown, cooldown_ms = call()
                    assert cooldown == baseline and broken.rows[method]['skipped'] == 1
                finally:
                    broken.close()
            report['methods'][method] = dict(equal=True, baseline_ms=baseline_ms,
                miss_ms=miss_ms, hit_ms=hit_ms, expiry_ms=expiry_ms, fallback_ms=fallback_ms,
                cooldown_ms=cooldown_ms, fallback_metrics=broken.snapshot()['methods'][method],
                checks=dict(hit=True, expiry=True, fallback=True, cooldown=True),
                metrics=cache.snapshot()['methods'][method])
        report['status'] = 'passed'
    except Exception as exc:
        # Do not expose a Redis URL/password in the persisted error.
        report['error_type'] = type(exc).__name__
    finally:
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        cache.close()
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())

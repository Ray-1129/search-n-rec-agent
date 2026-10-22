"""Explicitly warm non-personalized demo queries through the normal ranking path."""
import argparse
from time import perf_counter

from ranking.service import compare_rerank
from ranking.reranker import get_rerank_cache


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--query', action='append', required=True)
    args = parser.parse_args()
    if not get_rerank_cache().enabled:
        parser.error('Enable RERANK_CACHE_ENABLED before warming')
    get_rerank_cache().connection().ping()
    for query in args.query:
        start = perf_counter()
        result = compare_rerank(query, 10)
        print(dict(returned=len(result['reranked_results']), elapsed_ms=round((perf_counter()-start)*1000, 2)), flush=True)
    print(get_rerank_cache().snapshot())


if __name__ == '__main__':
    main()

"""BM25 + BGE text search; separate from profile-based /recall hybrid."""
from functools import lru_cache
from retrieval.performance import measured

from retrieval.catalog import fingerprint
from retrieval.keyword_search import get_keyword_engine, validate_search
from retrieval.vector_search import VectorUnavailable, get_vector_engine

RRF_CONSTANT = 60

def candidate_depth(top_k):
    return min(1000, max(50, 3 * top_k))

@measured('retrieval.rrf')
def fuse_rankings(rankings, top_k):
    """RRF uses ranks rather than mixing BM25 and cosine score scales."""
    combined = {}
    for source, products in rankings.items():
        seen = set()
        for rank, product in enumerate(products, 1):
            pid = product["product_id"]
            if pid in seen:
                continue
            seen.add(pid)
            if pid not in combined:
                combined[pid] = {"product": product, "score": 0.0, "sources": [],
                                 "route_scores": {}, "route_ranks": {}}
            entry = combined[pid]
            entry["score"] += 1 / (RRF_CONSTANT + rank)
            entry["sources"].append(source)
            entry["route_scores"][source] = product["score"]
            entry["route_ranks"][source] = rank
    order = sorted(combined, key=lambda pid: (-combined[pid]["score"], pid))
    output = []
    for pid in order[:top_k]:
        entry = combined[pid]
        output.append(dict(entry["product"], score=round(entry["score"], 8),
                           sources=entry["sources"], route_scores=entry["route_scores"],
                           route_ranks=entry["route_ranks"]))
    return output

class HybridSearch:
    def __init__(self, keyword=None, vector=None):
        self.keyword = get_keyword_engine() if keyword is None else keyword
        self.vector = get_vector_engine() if vector is None else vector
        # A running process must not merge different product snapshots.
        if fingerprint(self.keyword.products) != fingerprint(self.vector.products):
            raise VectorUnavailable("BM25/vector catalogs differ. Rebuild embeddings and restart the service.")

    @measured('retrieval.hybrid')
    def search(self, query, top_k=10):
        query = validate_search(query, top_k)
        depth = candidate_depth(top_k)
        return fuse_rankings({"bm25": self.keyword.search(query, depth),
                              "vector": self.vector.search(query, depth)}, top_k)

@lru_cache(maxsize=1)
def get_hybrid_engine():
    return HybridSearch()

def hybrid_search(query, top_k=10):
    query = validate_search(query, top_k)
    engine = get_hybrid_engine()
    from retrieval.search_cache import get_search_cache
    cache = get_search_cache()
    # Disabled mode preserves lightweight injected engines used by offline tests.
    if not cache.enabled:
        cache.count('hybrid', 'skipped')
        return engine.search(query, top_k)
    version = {'catalog': engine.keyword.catalog_sha256, 'vector': engine.vector.metadata,
               'rrf_constant': RRF_CONSTANT, 'candidate_depth': candidate_depth(top_k)}
    return cache.search('hybrid', query, top_k, version, lambda: engine.search(query, top_k))

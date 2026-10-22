"""Standalone BM25 retrieval, independent of the rule intent parser and BGE."""
from functools import lru_cache
from retrieval.performance import measured

from retrieval.catalog import fingerprint, load_products
from retrieval.strategy import Strategy

def validate_search(query, top_k):
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise ValueError("query must contain 1-2000 characters and cannot be blank")
    if type(top_k) is not int or not 1 <= top_k <= 1000:
        raise ValueError("top_k must be an integer between 1 and 1000")
    return query.strip()

class KeywordSearch:
    def __init__(self, products=None):
        self.products = load_products() if products is None else products
        if len({p["product_id"] for p in self.products}) != len(self.products):
            raise ValueError("Duplicate product IDs")
        self.catalog_sha256 = fingerprint(self.products)
        self.index = Strategy(self.products)

    @measured('retrieval.bm25')
    def search(self, query, top_k=10):
        query = validate_search(query, top_k)
        scores = self.index.score_text(query)
        ranked = sorted((i for i, score in scores.items() if score > 0),
                        key=lambda i: (-scores[i], self.products[i]["product_id"]))
        return [dict(self.products[i], score=round(float(scores[i]), 6))
                for i in ranked[:top_k]]

@lru_cache(maxsize=1)
def get_keyword_engine():
    return KeywordSearch()

def search_by_keyword(query, top_k=10):
    query = validate_search(query, top_k)
    engine = get_keyword_engine()
    from retrieval.search_cache import get_search_cache
    return get_search_cache().search('bm25', query, top_k,
        {'catalog': engine.catalog_sha256}, lambda: engine.search(query, top_k))

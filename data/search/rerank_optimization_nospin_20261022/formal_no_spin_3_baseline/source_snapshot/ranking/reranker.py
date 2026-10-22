"""Local cross-encoder reranking; scores are logits, not probabilities."""
from functools import lru_cache
from copy import deepcopy
import math
from pathlib import Path
import os
import hashlib
from retrieval.keyword_search import validate_search
from retrieval.performance import measured, span

MODEL_ID = 'BAAI/bge-reranker-base'
REVISION = '2cfc18c9415c912f9d8155881c133215df768a70'
MODEL_DIR = Path(__file__).resolve().parents[1] / 'models/reranker'

class RerankerUnavailable(RuntimeError):
    pass

class BGEReranker:
    def __init__(self):
        try:
            import torch
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            self.torch = torch
            if 'RERANK_THREADS' in os.environ:
                threads = int(os.environ['RERANK_THREADS'])
                if not 1 <= threads <= 64:
                    raise ValueError('RERANK_THREADS must be between 1 and 64')
                torch.set_num_threads(threads)
            self.tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
            self.model = AutoModelForSequenceClassification.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False, use_safetensors=True).eval()
        except (ImportError, OSError, ValueError) as exc:
            raise RerankerUnavailable('Run python -m tools.prepare_reranker first.') from exc

    def score(self, query, products):
        return self.score_texts(query, [document(p) for p in products])

    @measured('rerank.score_texts')
    def score_texts(self, query, texts, strict=False):
        pairs = [(query, text) for text in texts]
        if strict and any(len(ids)>512 for ids in self.tokenizer(pairs,truncation=False)["input_ids"]):
            raise RerankerUnavailable("Question plus evidence exceeds reranker token limit; shorten question")
        batch_size = int(os.environ.get('RERANK_BATCH_SIZE', '4'))
        if not 1 <= batch_size <= 64:
            raise ValueError('RERANK_BATCH_SIZE must be between 1 and 64')
        # Stable length buckets reduce padding without dropping/truncating extra tokens.
        bucket = os.environ.get('RERANK_LENGTH_BUCKETS', 'false').lower() == 'true'
        order = sorted(range(len(pairs)), key=lambda i: len(texts[i])) if bucket else list(range(len(pairs)))
        scores = [0.] * len(pairs)
        with self.torch.inference_mode():
            for start in range(0,len(pairs),batch_size):
                indices = order[start:start+batch_size]
                with span('rerank.tokenize'):
                    inputs=self.tokenizer([pairs[i] for i in indices],padding=True,truncation=True,max_length=512,return_tensors='pt')
                with span('rerank.forward'):
                    values=self.model(**inputs).logits.reshape(-1).float().tolist()
                for i, value in zip(indices, values):
                    scores[i] = value
        return scores

def document(p):
    import json
    return f"标题：{p.get('title','')}；品类：{p.get('category','')}；品牌：{p.get('brand','')}；价格：{p.get('price','')}元；属性：{json.dumps(p.get('attributes',{}),ensure_ascii=False,sort_keys=True)}；描述：{p.get('description','')}"

@lru_cache(maxsize=1)
def get_reranker():
    backend = os.environ.get('RERANK_BACKEND', 'torch')
    if backend == 'torch':
        return BGEReranker()
    if backend in ('onnx_fp32', 'onnx_int8'):
        from ranking.onnx_backend import ONNXReranker
        return ONNXReranker(backend)
    raise RerankerUnavailable('Unknown RERANK_BACKEND; choose torch, onnx_fp32 or onnx_int8')

@lru_cache(maxsize=1)
def get_rerank_cache():
    from retrieval.search_cache import SearchCache
    import atexit
    ttl = int(os.environ.get('RERANK_CACHE_TTL_SECONDS', '300'))
    if ttl <= 0:
        raise ValueError('RERANK_CACHE_TTL_SECONDS must be positive')
    cache = SearchCache(enabled=os.environ.get('RERANK_CACHE_ENABLED',
                        os.environ.get('SEARCH_CACHE_ENABLED', 'false')).lower() == 'true',
                        ttl=ttl, prefix='rerank-cache:v1')
    atexit.register(cache.close)
    return cache


def cache_version(products):
    # Full model-visible content + order, not IDs alone. No profiles/final results.
    import json
    content = [(p['product_id'], document(p)) for p in products]
    backend = os.environ.get('RERANK_BACKEND', 'torch')
    identity = None
    if backend in ('onnx_fp32', 'onnx_int8'):
        from ranking.onnx_backend import artifact_identity
        identity = artifact_identity(backend)
    return dict(algorithm=2, backend=backend, precision='int8' if backend == 'onnx_int8' else 'fp32',
                onnx_spinning=os.environ.get('RERANK_ONNX_SPINNING','true').lower() if backend!='torch' else None,
                artifact=identity, threads=os.environ.get('RERANK_THREADS', 'default'), model=MODEL_ID, revision=REVISION,
                files=[(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(MODEL_DIR.iterdir()) if p.is_file()],
                candidates=hashlib.sha256(json.dumps(content, ensure_ascii=False).encode()).hexdigest(),
                batch_size=os.environ.get('RERANK_BATCH_SIZE', '4'),
                buckets=os.environ.get('RERANK_LENGTH_BUCKETS', 'false'))


@measured('rerank.products')
def rerank_products(query, products, top_k=10, scorer=None):
    query=validate_search(query,top_k)
    if len(products)>50 or len({p['product_id'] for p in products})!=len(products):
        raise ValueError('Reranker requires at most 50 unique candidates')
    if not products:
        return []
    def compute():
        scores=(scorer or get_reranker()).score(query,products)
        if len(scores)!=len(products) or any(not math.isfinite(float(s)) for s in scores):
            raise RerankerUnavailable('Invalid reranker scores')
        order=sorted(range(len(products)),key=lambda i:(-float(scores[i]),i))
        return [dict(product_id=products[i]['product_id'], score=float(scores[i])) for i in order]
    cache = get_rerank_cache()
    ranking = (cache.search('rerank', query, len(products), cache_version(products), compute)
               if scorer is None and cache.enabled else compute())
    if len(ranking) != len(products) or {p['product_id'] for p in ranking} != {p['product_id'] for p in products}:
        cache.count('rerank', 'errors')
        ranking = compute()
    by_id = {p['product_id']: i for i, p in enumerate(products)}
    order = [by_id[p['product_id']] for p in ranking]
    scores = {p['product_id']: p['score'] for p in ranking}
    return [dict(deepcopy(products[i]),recall_rank=i+1,recall_score=products[i]['score'],rerank_score=scores[products[i]['product_id']],
                 rerank_rank=rank,score=scores[products[i]['product_id']]) for rank,i in enumerate(order[:top_k],1)]

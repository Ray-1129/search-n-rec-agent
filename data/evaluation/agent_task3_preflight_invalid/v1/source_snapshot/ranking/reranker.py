"""Local cross-encoder reranking; scores are logits, not probabilities."""
from functools import lru_cache
import math
from pathlib import Path
from retrieval.keyword_search import validate_search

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
            self.tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
            self.model = AutoModelForSequenceClassification.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False, use_safetensors=True).eval()
        except (ImportError, OSError, ValueError) as exc:
            raise RerankerUnavailable('Run python -m tools.prepare_reranker first.') from exc

    def score(self, query, products):
        return self.score_texts(query, [document(p) for p in products])

    def score_texts(self, query, texts, strict=False):
        pairs = [(query, text) for text in texts]
        if strict and any(len(ids)>512 for ids in self.tokenizer(pairs,truncation=False)["input_ids"]):
            raise RerankerUnavailable("Question plus evidence exceeds reranker token limit; shorten question")
        scores = []
        with self.torch.inference_mode():
            for start in range(0,len(pairs),4):
                inputs=self.tokenizer(pairs[start:start+4],padding=True,truncation=True,max_length=512,return_tensors='pt')
                scores.extend(self.model(**inputs).logits.reshape(-1).float().tolist())
        return scores

def document(p):
    import json
    return f"标题：{p.get('title','')}；品类：{p.get('category','')}；品牌：{p.get('brand','')}；价格：{p.get('price','')}元；属性：{json.dumps(p.get('attributes',{}),ensure_ascii=False,sort_keys=True)}；描述：{p.get('description','')}"

@lru_cache(maxsize=1)
def get_reranker():
    return BGEReranker()

def rerank_products(query, products, top_k=10, scorer=None):
    validate_search(query,top_k)
    if len(products)>50 or len({p['product_id'] for p in products})!=len(products):
        raise ValueError('Reranker requires at most 50 unique candidates')
    if not products:
        return []
    scores=(scorer or get_reranker()).score(query,products)
    if len(scores)!=len(products) or any(not math.isfinite(float(s)) for s in scores):
        raise RerankerUnavailable('Invalid reranker scores')
    order=sorted(range(len(products)),key=lambda i:(-float(scores[i]),i))
    return [dict(products[i],recall_rank=i+1,recall_score=products[i]['score'],rerank_score=float(scores[i]),
                 rerank_rank=rank,score=float(scores[i])) for rank,i in enumerate(order[:top_k],1)]

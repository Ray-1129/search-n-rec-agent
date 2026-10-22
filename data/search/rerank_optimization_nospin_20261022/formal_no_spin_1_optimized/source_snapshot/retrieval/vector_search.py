"""Chinese text embeddings and a persisted, exact FAISS cosine index."""
import json
import os
import tempfile
from zipfile import BadZipFile
from functools import lru_cache
from pathlib import Path

import numpy as np
from retrieval.performance import measured, span

from retrieval.catalog import ROOT, fingerprint, load_products

MODEL_ID = "BAAI/bge-small-zh-v1.5"
MODEL_REVISION = "7999e1d3359715c523056ef9478215996d62a620"
QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："
FORMAT_VERSION = 1
MODEL_DIR = ROOT / "models/embedding"
INDEX_PATH = MODEL_DIR / "products.npz"


class VectorUnavailable(RuntimeError):
    """Missing dependencies, model, or incompatible index; safe for API output."""


def faiss_module():
    try:
        import faiss
        return faiss
    except ImportError as exc:
        raise VectorUnavailable("Install requirements-embedding.txt first.") from exc


def product_document(product):
    """Stable document composition; query and product encodings stay distinct."""
    attrs = json.dumps(product["attributes"], ensure_ascii=False, sort_keys=True)
    return (f"标题：{product['title']}\n品类：{product['category']}\n"
            f"品牌：{product['brand']}\n属性：{attrs}\n描述：{product['description']}")


def normalized(vectors, rows):
    values = np.asarray(vectors, dtype=np.float32)
    if values.ndim != 2 or values.shape[0] != rows or values.shape[1] == 0:
        raise ValueError("Invalid embedding shape")
    if not np.isfinite(values).all():
        raise ValueError("Non-finite embeddings")
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    if np.any(norms <= 0) or not np.isfinite(norms).all():
        raise ValueError("Invalid embedding norm")
    return np.ascontiguousarray(values / norms)


class TextEncoder:
    def __init__(self, *, allow_download=False):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise VectorUnavailable("Install requirements-embedding.txt first.") from exc
        try:
            self.model = SentenceTransformer(
                MODEL_ID, revision=MODEL_REVISION, device="cpu",
                cache_folder=str(MODEL_DIR / "cache"),
                local_files_only=not allow_download, trust_remote_code=False,
            )
        except (OSError, ValueError) as exc:
            raise VectorUnavailable("Local embedding model unavailable. Run python -m tools.prepare_embeddings.") from exc

    def encode_documents(self, documents, batch_size=32):
        return self.model.encode(documents, batch_size=batch_size,
                                 normalize_embeddings=True, show_progress_bar=True)

    @measured('retrieval.embedding')
    def encode_query(self, query):
        return self.model.encode([QUERY_INSTRUCTION + query],
                                 normalize_embeddings=True, show_progress_bar=False)


def build_index(products, encoder, path=INDEX_PATH, batch_size=32):
    """Publish metadata + FAISS bytes together so interrupted rebuilds stay safe."""
    if not products or len({p["product_id"] for p in products}) != len(products):
        raise ValueError("A nonempty catalog with unique product IDs is required")
    if type(batch_size) is not int or batch_size < 1:
        raise ValueError("batch_size must be a positive integer")
    faiss = faiss_module()
    vectors = normalized(encoder.encode_documents(
        [product_document(p) for p in products], batch_size=batch_size), len(products))
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    metadata = {
        "format_version": FORMAT_VERSION, "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION, "query_instruction": QUERY_INSTRUCTION,
        "catalog_sha256": fingerprint(products),
        "product_ids": [p["product_id"] for p in products],
        "dimension": vectors.shape[1], "product_count": len(products),
        "metric": "cosine", "index_type": "IndexFlatIP",
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
            temp_path = Path(stream.name)
            np.savez(stream, index=faiss.serialize_index(index),
                     metadata=np.array(json.dumps(metadata, ensure_ascii=False)))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return metadata


class VectorSearch:
    def __init__(self, products=None, encoder=None, path=INDEX_PATH):
        self.products = load_products() if products is None else products
        faiss = faiss_module()
        try:
            with np.load(path, allow_pickle=False) as bundle:
                metadata = json.loads(str(bundle["metadata"].item()))
                if not isinstance(metadata, dict):
                    raise ValueError("Index metadata must be an object")
                expected = {
                    "format_version": FORMAT_VERSION, "model_id": MODEL_ID,
                    "model_revision": MODEL_REVISION, "query_instruction": QUERY_INSTRUCTION,
                    "catalog_sha256": fingerprint(self.products),
                    "product_ids": [p["product_id"] for p in self.products],
                    "product_count": len(self.products), "metric": "cosine",
                    "index_type": "IndexFlatIP",
                }
                if any(metadata.get(k) != v for k, v in expected.items()):
                    raise ValueError("Stale or incompatible index")
                self.index = faiss.deserialize_index(bundle["index"])
                if (not isinstance(self.index, faiss.IndexFlatIP)
                        or self.index.ntotal != len(self.products)
                        or self.index.d != metadata["dimension"]):
                    raise ValueError("Index metadata mismatch")
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, BadZipFile) as exc:
            raise VectorUnavailable("Embedding index missing, invalid or stale. Run python -m tools.prepare_embeddings.") from exc
        self.metadata = metadata
        self.encoder = encoder if encoder is not None else TextEncoder()

    @measured('retrieval.vector')
    def search(self, query, top_k=10):
        if not isinstance(query, str) or not query.strip() or len(query) > 2000:
            raise ValueError("query must contain 1–2000 characters, excluding blank-only input")
        if type(top_k) is not int or not 1 <= top_k <= 1000:
            raise ValueError("top_k must be an integer between 1 and 1000")
        vector = normalized(self.encoder.encode_query(query.strip()), 1)
        if vector.shape[1] != self.index.d:
            raise VectorUnavailable("Query embedding dimension does not match index. Rebuild the index.")
        # Full exact search makes ties at the top-k boundary deterministic.
        with span('retrieval.faiss'):
            scores, indices = self.index.search(vector, self.index.ntotal)
        hits = sorted(zip(indices[0].tolist(), scores[0].tolist()),
                      key=lambda hit: (-hit[1], self.products[hit[0]]["product_id"]))
        return [dict(self.products[i], score=round(float(score), 6))
                for i, score in hits[:top_k]]


@lru_cache(maxsize=1)
def get_vector_engine():
    return VectorSearch()


def vector_search(query, top_k=10):
    """Return semantic top-k products; this primitive does not apply hard filters."""
    from retrieval.keyword_search import validate_search
    from retrieval.search_cache import get_search_cache
    query = validate_search(query, top_k)
    engine = get_vector_engine()
    return get_search_cache().search('vector', query, top_k, engine.metadata,
        lambda: engine.search(query, top_k))

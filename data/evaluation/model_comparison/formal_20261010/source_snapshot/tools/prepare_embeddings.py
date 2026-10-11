"""Download the pinned text model once and build embeddings for the full catalog."""
import argparse
import json
import time

from retrieval.catalog import load_products
from retrieval.vector_search import INDEX_PATH, TextEncoder, build_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be positive")
    started = time.perf_counter()
    metadata = build_index(load_products(), TextEncoder(allow_download=True),
                           batch_size=args.batch_size)
    print(json.dumps({"index_path": str(INDEX_PATH), "model": metadata["model_id"],
                      "product_count": metadata["product_count"],
                      "dimension": metadata["dimension"],
                      "elapsed_seconds": round(time.perf_counter() - started, 2)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

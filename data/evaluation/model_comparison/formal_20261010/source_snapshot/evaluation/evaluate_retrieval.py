"""Re-evaluate saved weights against held-out synthetic interactions without retraining."""
import csv
import json

import numpy as np

from retrieval.catalog import DATA
from retrieval.service import get_engine
from tools.prepare_retrieval import evaluate

def main():
    engine = get_engine()
    with (DATA / "interactions.csv").open(encoding="utf-8-sig", newline="") as stream:
        events = list(csv.DictReader(stream))
    user_ids = list(engine.users)
    users = np.stack([engine.features.user_vector(engine.users[uid]) for uid in user_ids])
    products = engine.features.product_matrix(engine.products)
    result = evaluate(engine.model, users, products, events, user_ids, [p["product_id"] for p in engine.products])
    print(json.dumps({"test_metrics": result, "synthetic_only": True}, indent=2))

if __name__ == "__main__":
    main()

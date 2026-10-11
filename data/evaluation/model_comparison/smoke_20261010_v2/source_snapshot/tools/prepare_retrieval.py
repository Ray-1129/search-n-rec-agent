"""Generate reproducible fake users/interactions, train towers, evaluate held-out events."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from retrieval.catalog import DATA, PRODUCTS, ROOT, fingerprint, load_products
from retrieval.features import Features
from retrieval.two_tower import TwoTower

MODEL_DIR = ROOT / "models/retrieval"

def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value for key, value in row.items()})

def generate(products, user_count=1000, seed=20260924):
    rng = np.random.default_rng(seed)
    categories = sorted({p["category"] for p in products})
    category_brands = {c: sorted({p["brand"] for p in products if p["category"] == c}) for c in categories}
    users, events = [], []
    prices = np.array([p["price"] for p in products])
    for index in range(user_count):
        category = categories[index % len(categories)]
        secondary = str(rng.choice([c for c in categories if c != category]))
        preferred = [str(rng.choice(category_brands[category]))]
        budget = float(rng.choice([40, 80, 150, 300, 600]))
        user = {"user_id": f"U{index + 1:04d}", "preferred_categories": [category, secondary],
                "preferred_brands": preferred, "budget_target": budget,
                "baby_age_months": int(rng.integers(1, 49)), "is_synthetic": True}
        users.append(user)
        # Labels depend on synthetic preferences, not on future model predictions.
        affinity = np.array([5.0 if p["category"] == category else 2.0 if p["category"] == secondary else -3.0 for p in products])
        affinity += np.array([1.5 if p["brand"] in preferred else 0 for p in products])
        affinity -= 1.8 * np.abs(np.log((prices + 1) / (budget + 1)))
        weights = np.exp(affinity - affinity.max())
        selected = rng.choice(len(products), 24, replace=False, p=weights / weights.sum())
        for sequence, item in enumerate(selected):
            split = "train" if sequence < 16 else "validation" if sequence < 20 else "test"
            events.append({"user_id": user["user_id"], "product_id": products[int(item)]["product_id"],
                           "event": "positive", "sequence": sequence + 1, "split": split, "is_synthetic": True})
    return users, events

def evaluate(model, user_features, item_features, events, user_ids, product_ids):
    u_map, p_map = {u: i for i, u in enumerate(user_ids)}, {p: i for i, p in enumerate(product_ids)}
    seen = defaultdict(set)
    relevant = defaultdict(set)
    popularity = np.zeros(len(product_ids))
    for event in events:
        uid, pid = u_map[event["user_id"]], p_map[event["product_id"]]
        if event["split"] == "test":
            relevant[uid].add(pid)
        else:
            seen[uid].add(pid)
        if event["split"] == "train":
            popularity[pid] += 1
    item_vectors = model.encode(item_features, "i")
    user_vectors = model.encode(user_features, "u")
    metrics = {name: [] for name in ["recall_at_50", "recall_at_500", "popularity_recall_at_500", "random_expected_recall_at_500"]}
    for uid, vector in enumerate(user_vectors):
        scores = item_vectors @ vector
        scores[list(seen[uid])] = -np.inf
        order = np.argsort(-scores, kind="stable")
        pop = popularity.copy()
        pop[list(seen[uid])] = -np.inf
        pop_order = np.argsort(-pop, kind="stable")
        for k in [50, 500]:
            metrics[f"recall_at_{k}"].append(len(set(order[:k]) & relevant[uid]) / len(relevant[uid]))
        metrics["popularity_recall_at_500"].append(len(set(pop_order[:500]) & relevant[uid]) / len(relevant[uid]))
        metrics["random_expected_recall_at_500"].append(min(500, len(product_ids) - len(seen[uid])) / (len(product_ids) - len(seen[uid])))
    return {key: round(float(np.mean(values)), 6) for key, values in metrics.items()}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--users", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20260924)
    args = parser.parse_args()
    if args.epochs < 1 or args.users < 1:
        parser.error("epochs and users must be positive")
    products = load_products(PRODUCTS)
    users, events = generate(products, args.users, args.seed)
    DATA.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(DATA / "users.csv", users)
    write_csv(DATA / "interactions.csv", events)
    features = Features(sorted({p["category"] for p in products}), sorted({p["brand"] for p in products}))
    uf = np.stack([features.user_vector(user) for user in users])
    pf = features.product_matrix(products)
    user_map = {u["user_id"]: i for i, u in enumerate(users)}
    product_map = {p["product_id"]: i for i, p in enumerate(products)}
    train = np.array([(user_map[e["user_id"]], product_map[e["product_id"]]) for e in events if e["split"] == "train"])
    seen = defaultdict(set)
    for uid, pid in train:
        seen[int(uid)].add(int(pid))
    model = TwoTower(features.dim, seed=args.seed)
    history = model.fit(uf, pf, train, seen, epochs=args.epochs, seed=args.seed)
    model.save(MODEL_DIR / "two_tower.npz")
    report = {"seed": args.seed, "user_count": len(users), "product_count": len(products),
              "interaction_count": len(events), "train_count": len(train),
              "validation_count": sum(e["split"] == "validation" for e in events),
              "test_count": sum(e["split"] == "test" for e in events), "epochs": args.epochs,
              "loss_history": history, "test_metrics": evaluate(model, uf, pf, events, list(user_map), list(product_map)),
              "limitation": "Synthetic preference labels; held-out synthetic results do not estimate real user relevance."}
    metadata = {"version": 1, "catalog_sha256": fingerprint(products),
                "categories": features.categories, "brands": features.brands,
                "input_dim": features.dim, "hidden_dim": 48, "embedding_dim": 24}
    (MODEL_DIR / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (DATA / "training_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

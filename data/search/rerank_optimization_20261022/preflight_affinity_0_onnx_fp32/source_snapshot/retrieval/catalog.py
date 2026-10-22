"""Catalog loading, typed attributes and shared hard filters."""
import csv
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCTS = ROOT / "data/week1_task2/products.csv"
DATA = ROOT / "data/retrieval"

def load_products(path=PRODUCTS):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        row["price"] = float(row["price"])
        row["sales"] = int(row["sales"])
        row["rating"] = float(row["rating"])
        row["attributes"] = json.loads(row["attributes"])
    if len({p["product_id"] for p in rows}) != len(rows):
        raise ValueError("Duplicate product IDs")
    return rows

def fingerprint(products):
    content = json.dumps(products, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(content.encode()).hexdigest()

def subset_indices(products, limit=None):
    if limit is None or limit >= len(products):
        return list(range(len(products)))
    # Stable shuffled sample, not the first rows (which are all milk powder).
    return sorted(range(len(products)), key=lambda i: hashlib.sha256(products[i]["product_id"].encode()).hexdigest())[:limit]

def equal_value(actual, expected):
    if actual is None:
        return False
    if isinstance(actual, bool):
        return str(actual).lower() == str(expected).lower()
    try:
        return math.isclose(float(actual), float(expected), abs_tol=1e-6)
    except (ValueError, TypeError):
        a, b = str(actual).lower(), str(expected).lower()
        return a == b or (b == "不锈钢" and a.endswith("不锈钢"))

def attribute_value(product, key):
    attrs = product["attributes"]
    if key == "size_cm":
        match = re.fullmatch(r"(\d+(?:\.\d+)?)cm", str(attrs.get("size", "")))
        return float(match[1]) if match else None
    return attrs.get(key)

def age_matches(product, months):
    value = product["attributes"].get("age_range")
    if value is None:
        return True  # Missing age metadata is unknown, not a medical suitability claim.
    interval = re.fullmatch(r"(\d+)[–—-](\d+)个月", value)
    if interval:
        return float(interval[1]) <= months <= float(interval[2])
    lower = re.fullmatch(r"(\d+)个月以上", value)
    return months >= float(lower[1]) if lower else True

def eligible(product, parsed):
    if parsed is None:
        return True
    if parsed.categories and product["category"] not in parsed.categories:
        return False
    if parsed.brands and product["brand"] not in parsed.brands:
        return False
    if product["category"] in parsed.excluded_categories or product["brand"] in parsed.excluded_brands:
        return False
    if parsed.price_min is not None and product["price"] < parsed.price_min:
        return False
    if parsed.price_max is not None and product["price"] > parsed.price_max:
        return False
    for key, value in parsed.attributes.items():
        if key == "age_months":
            if not age_matches(product, value):
                return False
        elif not equal_value(attribute_value(product, key), value):
            return False
    for key, values in parsed.excluded_attributes.items():
        if any(equal_value(attribute_value(product, key), v) for v in values):
            return False
    return True

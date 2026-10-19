"""Versioned, human-reviewed product-search evaluation data (no auto gold labels)."""
import csv
import gzip
import hashlib
import io
import json
import math
import random
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from evaluation.search_dataset_seed import CATEGORY_QUOTAS, TYPE_QUOTAS, calibration_queries, pending
from retrieval.catalog import PRODUCTS, fingerprint, load_products

DEFAULT_BASE = Path(__file__).resolve().parents[1] / "data/evaluation/search_v1"
CONFIG = {"routes": ["bm25", "vector", "hybrid", "hybrid_rerank"], "top_k": 10,
          "rerank_depth": 50, "supplement_limit": 5, "shuffle_seed": 4101,
          "scope": "pooled_judgments", "split": "development_regression"}


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_rows(path, rows):
    atomic_write(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def atomic_write(path, text):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def mutable(base):
    if (base / "release.json").exists():
        raise ValueError("Published dataset is immutable; create a new version directory")


def semantic_hash(queries):
    return digest(encoded([{k: v for k, v in q.items() if k != "review"} for q in queries]))


def approved(review):
    if not isinstance(review, dict) or review.get("status") != "approved":
        return False
    if not all(isinstance(review.get(k), str) and review[k].strip() for k in ("reviewer", "reviewed_at")):
        return False
    try:
        datetime.fromisoformat(review["reviewed_at"].replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def field(product, key):
    if key.startswith("attributes."):
        return product.get("attributes", {}).get(key.split(".", 1)[1])
    return product.get(key)


def same(actual, expected):
    # In particular, False != 0 != "false" for human evidence checking.
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    return actual == expected


def constraint_issues(product, constraints):
    conflicts, missing = [], []
    for key, expected in constraints.items():
        negative = key.startswith("not.")
        name = key[4:] if negative else key
        actual = field(product, "price" if name in ("price_min", "price_max") else name)
        if actual is None:
            missing.append(key)
            continue
        if name == "price_min":
            matches = actual >= expected
        elif name == "price_max":
            matches = actual <= expected
        else:
            choices = expected if isinstance(expected, list) else [expected]
            matches = any(same(actual, choice) for choice in choices)
            if negative:
                matches = not matches
        if not matches:
            conflicts.append(key)
    return conflicts, missing


def check_queries(queries, products):
    if len(queries) not in (14, 100):
        raise ValueError("Expected 14 calibration queries or exactly 100 full queries")
    ids = [q["query_id"] for q in queries]
    texts = [re.sub(r"\s+", "", q["query"]).casefold() for q in queries]
    if len(set(ids)) != len(ids) or len(set(texts)) != len(texts) or not all(texts):
        raise ValueError("Duplicate or empty query ID/text")
    types = Counter(q["primary_type"] for q in queries)
    categories = Counter(q["category"] for q in queries)
    if types != (TYPE_QUOTAS if len(queries) == 100 else {k: 2 for k in TYPE_QUOTAS}):
        raise ValueError("Query type quotas mismatch")
    if len(queries) == 100 and categories != CATEGORY_QUOTAS:
        raise ValueError("Category quotas mismatch")
    known = {key for p in products for key in p if key != "attributes"}
    known |= {"attributes." + key for p in products for key in p["attributes"]}
    for q in queries:
        if not re.fullmatch(r"SQ\d{3}", q["query_id"]) or len(q["query"]) > 2000:
            raise ValueError("Invalid query ID or length")
        if not q.get("intent_group_id") or not q.get("intent") or not isinstance(q.get("tags"), list):
            raise ValueError("Missing query intent/group/tags")
        if not isinstance(q.get("soft_preferences"), dict) or not isinstance(q.get("review"), dict):
            raise ValueError("Missing preferences/review")
        if q["category"] not in CATEGORY_QUOTAS or q["hard_constraints"].get("category") != q["category"]:
            raise ValueError("Query category and constraints disagree")
        for key, value in q["hard_constraints"].items():
            name = key.removeprefix("not.")
            if name not in known | {"price_min", "price_max"}:
                raise ValueError(f"Unknown constraint field: {key}")
            if name in ("price_min", "price_max") and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
                raise ValueError("Invalid price constraint")
            if value is None or isinstance(value, dict) or value == []:
                raise ValueError("Invalid constraint value")
        if not any(not any(constraint_issues(p, q["hard_constraints"])) for p in products):
            raise ValueError(f"No catalog product satisfies declared constraints: {q['query_id']}")


def load(base):
    manifest = read_json(base / "manifest.json")
    if manifest["type_quotas"] != TYPE_QUOTAS or manifest["category_quotas"] != CATEGORY_QUOTAS:
        raise ValueError("Manifest quotas do not match dataset specification")
    if manifest["config"] != CONFIG:
        raise ValueError("Manifest candidate configuration mismatch")
    raw = gzip.decompress((base / "catalog.csv.gz").read_bytes())
    if digest(raw) != manifest["catalog_file_sha256"]:
        raise ValueError("Catalog snapshot hash mismatch")
    products = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    for p in products:
        p["price"] = float(p["price"])
        p["sales"] = int(p["sales"])
        p["rating"] = float(p["rating"])
        p["attributes"] = json.loads(p["attributes"])
    if fingerprint(products) != manifest["catalog_sha256"]:
        raise ValueError("Catalog semantic hash mismatch")
    queries = read_rows(base / "queries.jsonl")
    check_queries(queries, products)
    if semantic_hash(queries) != manifest["queries_sha256"]:
        raise ValueError("Query content changed; create a new version instead of reusing old judgments")
    return manifest, products, queries


def prepare(base, catalog=PRODUCTS, queries_path=None):
    base = Path(base)
    mutable(base)
    if (base / "manifest.json").exists():
        if queries_path is None:
            raise ValueError("Already prepared; use --queries to expand after calibration review")
        report = validate(base)
        manifest, products, old = load(base)
        if len(old) != 14 or not report["expansion_ready"]:
            raise ValueError("Complete human calibration review and labels before expansion")
        queries = read_rows(queries_path)
        check_queries(queries, products)
        if len(queries) != 100 or queries[:14] != old:
            raise ValueError("Expansion must retain the first 14 reviewed queries unchanged")
        # Preserve approved calibration pools and labels, extend only the remaining queries.
        manifest.update(queries_sha256=semantic_hash(queries), stage="expanded_draft")
        write_rows(base / "queries.jsonl", queries)
        write_json(base / "manifest.json", manifest)
        return validate(base)
    if base.exists() and any(base.iterdir()):
        raise ValueError("Target directory must be empty")
    raw = Path(catalog).read_bytes()
    products = load_products(catalog)
    if not products or any(not math.isfinite(p["price"]) or p["price"] < 0 or not isinstance(p["attributes"], dict) for p in products):
        raise ValueError("Invalid product catalog")
    queries = calibration_queries() if queries_path is None else read_rows(queries_path)
    if len(queries) != 14:
        raise ValueError("Begin with 14 calibration queries; full expansion requires reviewed calibration")
    check_queries(queries, products)
    base.mkdir(parents=True, exist_ok=True)
    (base / "catalog.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
    write_rows(base / "queries.jsonl", queries)
    write_rows(base / "qrels.jsonl", [])
    write_json(base / "manifest.json", {
        "version": base.name, "created_at": now(), "stage": "calibration_draft",
        "target_query_count": 100, "catalog_product_count": len(products),
        "catalog_file_sha256": digest(raw), "catalog_sha256": fingerprint(products),
        "queries_sha256": semantic_hash(queries), "config": CONFIG,
        "type_quotas": TYPE_QUOTAS, "category_quotas": CATEGORY_QUOTAS,
        "calibration_ids": [q["query_id"] for q in queries], "pool_files": {},
        "synthetic_only": True, "human_review_complete": False})
    return validate(base)


def supplemental(query, products, excluded):
    ordered = sorted((p for p in products if p["product_id"] not in excluded and p["category"] == query["category"]),
                     key=lambda p: digest(encoded([query["query_id"], p["product_id"]])))
    positive, near = [], []
    for p in ordered:
        conflict, missing = constraint_issues(p, query["hard_constraints"])
        if not conflict and not missing:
            positive.append(p)
        elif len(conflict) == 1 and not missing:
            near.append(p)
    chosen = positive[:3] + near[:2]
    chosen_ids = {p["product_id"] for p in chosen}
    return (chosen + [p for p in positive if p["product_id"] not in chosen_ids])[:5]


def pool(base):
    from retrieval.keyword_search import KeywordSearch
    from retrieval.vector_search import VectorSearch, MODEL_ID, MODEL_REVISION
    from retrieval.hybrid_search import HybridSearch, RRF_CONSTANT, candidate_depth
    from ranking.reranker import get_reranker, rerank_products, MODEL_ID as RERANK_MODEL, REVISION
    base = Path(base)
    mutable(base)
    manifest, products, queries = load(base)
    # Validate existing data before resuming; no silent replacement of human work.
    validate(base, allow_missing_labels=True)
    sync_labels(base, manifest)
    validate(base)
    remaining = [q for q in queries if q["query_id"] not in manifest["pool_files"]]
    if not remaining:
        return {"status": "already_complete", "query_count": len(queries)}
    try:
        keyword = KeywordSearch(products)
        vector = VectorSearch(products)
        hybrid = HybridSearch(keyword, vector)
        scorer = get_reranker()
        model_config = {"embedding_model": MODEL_ID, "embedding_revision": MODEL_REVISION,
                        "reranker_model": RERANK_MODEL, "reranker_revision": REVISION,
                        "rrf_constant": RRF_CONSTANT, "hybrid10_depth_per_route": candidate_depth(10),
                        "hybrid50_depth_per_route": candidate_depth(50)}
        if manifest.get("models") not in (None, model_config):
            raise ValueError("Model configuration changed during pooling")
        manifest["models"] = model_config
        (base / "pools").mkdir(exist_ok=True)
        for query in remaining:
            qid, text = query["query_id"], query["query"]
            routes = {"bm25": keyword.search(text, 10), "vector": vector.search(text, 10),
                      "hybrid": hybrid.search(text, 10),
                      "hybrid_rerank": rerank_products(text, hybrid.search(text, 50), 10, scorer)}
            candidates = {}
            for route, results in routes.items():
                for rank, p in enumerate(results, 1):
                    candidates.setdefault(p["product_id"], []).append({"route": route, "rank": rank, "score": p["score"]})
            for p in supplemental(query, products, candidates):
                candidates[p["product_id"]] = [{"route": "catalog_supplement"}]
            record = {"query_id": qid, "query_sha256": semantic_hash([query]),
                      "candidates": [{"product_id": pid, "sources": candidates[pid]} for pid in sorted(candidates)]}
            path = base / "pools" / (qid + ".json")
            write_json(path, record)
            # Commit pool manifest first; missing blank labels are safely recoverable on resume.
            manifest["pool_files"][qid] = digest(path.read_bytes())
            write_json(base / "manifest.json", manifest)
            sync_labels(base, manifest)
            print(f"Pooled {qid}: {len(candidates)} candidates", flush=True)
    except Exception as exc:
        write_json(base / "pool_failure.json", {"at": now(), "error_type": type(exc).__name__, "error": str(exc),
                                                "completed_query_ids": list(manifest["pool_files"])})
        raise
    (base / "pool_failure.json").unlink(missing_ok=True)
    return validate(base)


def sync_labels(base, manifest):
    rows = read_rows(base / "qrels.jsonl")
    keys = {(r["query_id"], r["product_id"]) for r in rows}
    for qid in manifest["pool_files"]:
        record = read_json(base / "pools" / (qid + ".json"))
        for c in record["candidates"]:
            key = (qid, c["product_id"])
            if key not in keys:
                rows.append({"query_id": qid, "product_id": c["product_id"], "grade": None,
                             "reason": "", "evidence": [], "review": pending(),
                             "disputed": False, "adjudication": pending(), "spot_check": pending()})
                keys.add(key)
    write_rows(base / "qrels.jsonl", rows)


def audit_keys(rows):
    keys = [(r["query_id"], r["product_id"]) for r in rows]
    return set(sorted(keys, key=lambda k: digest(encoded(["spot-check-v1", *k])))[:math.ceil(len(keys) * .1)])


def validate(base, require_release=False, allow_missing_labels=False):
    base = Path(base)
    manifest, products, queries = load(base)
    by_product = {p["product_id"]: p for p in products}
    by_query = {q["query_id"]: q for q in queries}
    expected = set()
    for qid, expected_hash in manifest["pool_files"].items():
        path = base / "pools" / (qid + ".json")
        if qid not in by_query or digest(path.read_bytes()) != expected_hash:
            raise ValueError("Pool integrity mismatch")
        record = read_json(path)
        if record["query_sha256"] != semantic_hash([by_query[qid]]) or record["query_id"] != qid:
            raise ValueError("Pool query binding mismatch")
        ids = [c["product_id"] for c in record["candidates"]]
        if not 1 <= len(ids) <= 45 or len(ids) != len(set(ids)) or any(pid not in by_product for pid in ids):
            raise ValueError("Invalid pool product IDs/count")
        expected.update((qid, pid) for pid in ids)
    rows = read_rows(base / "qrels.jsonl")
    keys = [(r["query_id"], r["product_id"]) for r in rows]
    if (len(keys) != len(set(keys)) or not set(keys).issubset(expected)
            or (not allow_missing_labels and set(keys) != expected)):
        raise ValueError("Labels must match pool exactly, without missing/duplicate/extra pairs")
    positives = Counter()
    reviewed = 0
    sampled = audit_keys(rows)
    audit_pending = 0
    for r in rows:
        key = r["query_id"], r["product_id"]
        p, q = by_product[key[1]], by_query[key[0]]
        grade = r["grade"]
        if grade is not None and (type(grade) is not int or grade not in range(4)):
            raise ValueError(f"Invalid grade: {key}")
        for evidence in r["evidence"]:
            actual = field(p, evidence["field"])
            if actual is None or not same(actual, evidence["value"]):
                raise ValueError(f"Invalid evidence reference: {key}")
        conflict, missing = constraint_issues(p, q["hard_constraints"])
        if grade is not None and ((conflict and grade > 0) or (missing and grade >= 2)):
            raise ValueError(f"Grade contradicts hard constraints or missing evidence: {key}")
        if approved(r["review"]):
            if grade is None or not r["reason"].strip() or not r["evidence"]:
                raise ValueError(f"Approved judgment requires grade, reason and evidence: {key}")
            reviewed += 1
            if grade >= 2:
                positives[key[0]] += 1
        if key in sampled and not approved(r["spot_check"]):
            audit_pending += 1
        if r["disputed"] and not approved(r["adjudication"]):
            audit_pending += 1
    complete = (set(keys) == expected and len(manifest["pool_files"]) == len(queries) and reviewed == len(rows)
                and all(approved(q["review"]) and positives[q["query_id"]] for q in queries))
    ready = len(queries) == 100 and complete and audit_pending == 0
    report = {"status": "READY_TO_PUBLISH" if ready else "DRAFT_NOT_GOLDEN",
              "query_count": len(queries), "target_query_count": 100,
              "type_counts": dict(Counter(q["primary_type"] for q in queries)),
              "category_counts": dict(Counter(q["category"] for q in queries)),
              "pooled_query_count": len(manifest["pool_files"]), "judgment_count": len(rows),
              "human_reviewed_judgments": reviewed, "human_reviewed_queries": sum(approved(q["review"]) for q in queries),
              "queries_without_reviewed_positive": [q["query_id"] for q in queries if not positives[q["query_id"]]],
              "audit_pending": audit_pending, "calibration_ready": len(queries) == 14 and complete and audit_pending == 0,
              "expansion_ready": len(queries) == 14 and complete,
              "publish_ready": ready, "scope": "pooled_judgments_not_exhaustive_catalog_recall",
              "draft_integrity_valid": True}
    if (base / "release.json").exists():
        release = read_json(base / "release.json")
        for name, hash_value in release["files"].items():
            if digest((base / name).read_bytes()) != hash_value:
                raise ValueError(f"Published artifact changed: {name}")
        if not ready:
            raise ValueError("Published data no longer meets release criteria")
        report["status"] = "PUBLISHED"
    else:
        write_json(base / "quality_report.json", report)
        manifest["review_statistics"] = {
            key: report[key] for key in ("query_count", "pooled_query_count", "judgment_count",
                                        "human_reviewed_queries", "human_reviewed_judgments", "audit_pending")
        }
        write_json(base / "manifest.json", manifest)
    if require_release and not ready:
        raise ValueError("Publication blocked: 100 queries, complete human review, positive labels and audits required")
    return report


def export_review(base):
    base = Path(base)
    mutable(base)
    validate(base)
    manifest, products, queries = load(base)
    by_product = {p["product_id"]: p for p in products}
    rows = read_rows(base / "qrels.jsonl")
    sampled = audit_keys(rows)
    boundaries = [0, 14, 36, 58, 79, 100]
    for batch in range(5):
        subset = queries[boundaries[batch]:boundaries[batch + 1]]
        if not subset:
            continue
        lines = [f"# 搜索评测审核：第 {batch + 1} 批", "",
                 "等级来源及确认方式见各记录的 review / ai_review；用户批量确认不代表独立盲审。发布状态见 manifest.json。",
                 "等级：3=充分匹配；2=核心与硬条件满足、软偏好一般；1=部分相关/证据不足；0=无关或违反硬条件。",
                 "证据格式：{\"field\": \"attributes.material\", \"value\": \"304不锈钢\"}；引用值必须与冻结商品一致。",
                 "review 填 status=approved、真实 reviewer、ISO reviewed_at。抽查项另填 spot_check；争议项填 adjudication。", ""]
        for q in subset:
            lines += [f"## {q['query_id']} · {q['query']}", "", f"类型：{q['primary_type']}；品类：{q['category']}",
                      f"解释：{q['intent']}", f"硬条件：`{json.dumps(q['hard_constraints'], ensure_ascii=False)}`",
                      f"软偏好：`{json.dumps(q['soft_preferences'], ensure_ascii=False)}`", ""]
            selected = sorted([r for r in rows if r["query_id"] == q["query_id"]], key=lambda r: r["product_id"])
            random.Random(f"{CONFIG['shuffle_seed']}:{q['query_id']}").shuffle(selected)
            if not selected:
                lines += ["候选未生成。", ""]
            for r in selected:
                p = by_product[r["product_id"]]
                audit_label = (" · 抽查已登记通过" if approved(r['spot_check']) else " · 需抽查") if (q['query_id'], p['product_id']) in sampled else ""
                lines += [f"### {p['product_id']}" + audit_label,
                          f"标题：{p['title']}", f"品类：{p['category']}；品牌：{p['brand']}；整件价格：{p['price']} CNY",
                          f"属性：`{json.dumps(p['attributes'], ensure_ascii=False)}`", f"描述：{p['description']}",
                          f"{'AI建议等级' if r.get('ai_review') and not approved(r['review']) else '当前人工等级'}：{r['grade'] if r['grade'] is not None else '待标注'}；人工审核状态：{r['review']['status']}",
                          f"判断理由：{r['reason'] or '待填写'}",
                          f"确认说明：{r['review'].get('notes', '')}",
                          f"抽查说明：{r['spot_check'].get('notes', '')}" if audit_label else "",
                          f"证据：`{json.dumps(r['evidence'], ensure_ascii=False)}`", ""]
        atomic_write(base / f"review_batch_{batch + 1}.md", "\n\n".join(lines) + "\n")
    return {"exported_batches": 1 if len(queries) == 14 else 5}


def publish(base):
    base = Path(base)
    mutable(base)
    report = validate(base, require_release=True)
    manifest = read_json(base / "manifest.json")
    manifest.update(stage="published", human_review_complete=True,
                    human_reviewed_judgments=report["human_reviewed_judgments"], published_at=now())
    write_json(base / "manifest.json", manifest)
    report["status"] = "PUBLISHED"
    write_json(base / "quality_report.json", report)
    files = ["catalog.csv.gz", "queries.jsonl", "qrels.jsonl", "manifest.json", "quality_report.json"]
    files += ["pools/" + qid + ".json" for qid in manifest["pool_files"]]
    files += sorted(p.name for pattern in ("human_confirmation*.json", "ai_review_summary.*", "review_batch_*.md") for p in base.glob(pattern))
    write_json(base / "release.json", {"published_at": now(), "files": {name: digest((base / name).read_bytes()) for name in files}})
    return validate(base)

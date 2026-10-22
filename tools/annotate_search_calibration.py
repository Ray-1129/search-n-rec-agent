"""Suggest grades for authored search intents; never create human approvals."""
from collections import Counter
import json

from evaluation import search_dataset as ds
from evaluation.search_dataset_seed import calibration_queries
from evaluation.search_dataset_expansion import expanded_queries


def annotate(base=ds.DEFAULT_BASE):
    ds.mutable(base)
    ds.validate(base)
    manifest, products, queries = ds.load(base)
    inherited_ids = set(manifest.get("inheritance", {}).get("query_ids", []))
    if manifest.get("specification") == "search_v2":
        from evaluation.search_dataset_bilingual import bilingual_queries
        expected = bilingual_queries()
        authored = [q for q in queries if q["query_id"] not in inherited_ids]
    else:
        expected = calibration_queries() if len(queries) == 14 else expanded_queries(calibration_queries())
        authored = queries
    if ds.semantic_hash(authored) != ds.semantic_hash(expected):
        raise ValueError("This annotation policy only covers the authored search intents")
    by_product = {p["product_id"]: p for p in products}
    by_query = {q["query_id"]: q for q in queries}
    rows = ds.read_rows(base / "qrels.jsonl")
    timestamp = ds.now()
    names = {"category": "品类", "brand": "品牌", "price_min": "最低价格", "price_max": "最高价格",
             "attributes.material": "材质", "attributes.stage": "段数", "attributes.net_weight_g": "单件净含量",
             "attributes.coating": "涂层", "attributes.size": "尺寸/尺码", "attributes.neck_type": "口径",
             "attributes.capacity_ml": "容量", "attributes.includes_nipple_brush": "附带奶嘴刷",
             "attributes.brush_material": "刷毛材质", "attributes.package_type": "包装类型",
             "attributes.lid_included": "附带锅盖", "attributes.cup_type": "杯型",
             "attributes.pack_count": "整件包装数量", "attributes.pieces_per_pack": "每包片数",
             "attributes.sheets_per_pack": "每包抽数", "attributes.color": "颜色",
             "attributes.scent": "香型", "attributes.volume_ml": "单瓶容量",
             "attributes.handle_type": "刷柄类型", "attributes.set_pieces": "餐具套装件数"}
    show = lambda value: json.dumps(value, ensure_ascii=False)
    for r in rows:
        if r["query_id"] in inherited_ids:
            continue
        if ds.approved(r["review"]):
            continue
        if r["grade"] is not None and not r.get("ai_review"):
            raise ValueError("Existing non-AI draft judgment must not be overwritten")
        q, p = by_query[r["query_id"]], by_product[r["product_id"]]
        conflicts, missing = ds.constraint_issues(p, q["hard_constraints"])
        evidence, checks = {}, []
        for key, expected in q["hard_constraints"].items():
            name = key.removeprefix("not.")
            actual_field = "price" if name.startswith("price_") else name
            actual = ds.field(p, actual_field)
            if actual is not None:
                evidence[actual_field] = actual
            relation = "排除" if key.startswith("not.") else "要求"
            checks.append(f"{names.get(name, name)}{relation}{show(expected)}，实际{show(actual)}"
                          + ("（不符合）" if key in conflicts else "（缺少证据）" if key in missing else "（符合）"))
        if conflicts:
            grade, conclusion = 0, "违反明确硬条件，判为不相关。"
        elif missing:
            grade, conclusion = 1, "关键字段缺失，无法确认满足全部需求。"
        else:
            grade, conclusion = 3, "核心需求与全部硬条件均满足；查询未要求的价格、品牌或规格不作为扣分理由。"
        soft = q["soft_preferences"]
        if "preferred_sizes" in soft:
            value = ds.field(p, "attributes.size")
            if value is not None:
                evidence["attributes.size"] = value
            checks.append(f"小锅软偏好：14/16cm优于18cm，实际{show(value)}")
            if grade == 3 and value not in soft["preferred_sizes"]:
                grade, conclusion = 2, "奶锅品类满足，但尺寸不符合优先选择的小尺寸，软偏好匹配一般。"
        if "lid_included" in soft:
            value = ds.field(p, "attributes.lid_included")
            if value is not None:
                evidence["attributes.lid_included"] = value
            checks.append(f"带盖为软偏好，实际lid_included={show(value)}；不能因不带盖直接判0分")
            if grade == 3 and value is not True:
                grade, conclusion = 2, "预算、材质和无涂层条件满足，但带盖软偏好未满足。"
        if q["query_id"] == "SQ012":
            value = ds.field(p, "attributes.age_range")
            if value is not None:
                evidence["attributes.age_range"] = value
            checks.append(f"年龄字段为{show(value)}；仅引用目录记录，不推断儿童实际年龄或医学安全性")
            if grade == 3 and value != "6个月以上":
                grade, conclusion = 1, "材质和品类匹配，但缺少本题解释所需的年龄证据。"
        r.update(grade=grade, reason=conclusion + "；".join(checks) + "。",
                 evidence=[{"field": key, "value": value} for key, value in evidence.items()],
                 ai_review={"status": "completed", "reviewer": "Codex AI", "reviewed_at": timestamp,
                            "method": "authored_intent_rules_v2" if inherited_ids else "calibration_intent_rules_v1", "human_confirmed": False})
    for q in queries:
        if q["query_id"] not in inherited_ids and not ds.approved(q["review"]):
            q["review"]["notes"] = "Codex已核对查询、硬条件与软偏好的对应关系；AI初审完成，尚未经真人逐题确认。"
    ds.write_rows(base / "queries.jsonl", queries)
    ds.write_rows(base / "qrels.jsonl", rows)
    report = ds.validate(base)
    counts = Counter(r["grade"] for r in rows)
    summary = {"status": "AI_PREANNOTATED_NOT_HUMAN_GOLD", "at": timestamp,
               "query_count": len(queries), "judgment_count": len(rows),
               "grade_counts": dict(sorted(counts.items())),
               "human_reviewed_judgments": report["human_reviewed_judgments"],
               "per_query": [{"query_id": q["query_id"], "query": q["query"],
                              "grades": dict(sorted(Counter(r["grade"] for r in rows if r["query_id"] == q["query_id"]).items())),
                              "suggested_relevant_product_ids": [r["product_id"] for r in rows if r["query_id"] == q["query_id"] and r["grade"] >= 2]}
                             for q in queries]}
    ds.write_json(base / "ai_review_summary.json", summary)
    lines = [f"# {len(queries)}题：建议标注汇总", "", f"等级初稿由Codex按查询意图及冻结商品字段生成，已有{report['human_reviewed_judgments']}项经用户批量确认；其余仍待确认。抽查独立记录，未正式发布。", "",
             "| Query ID | 查询 | 0分 | 1分 | 2分 | 3分 |", "|---|---|---:|---:|---:|---:|"]
    for item in summary["per_query"]:
        c = item["grades"]
        lines.append(f"| {item['query_id']} | {item['query']} | {c.get(0, 0)} | {c.get(1, 0)} | {c.get(2, 0)} | {c.get(3, 0)} |")
    ds.atomic_write(base / "ai_review_summary.md", "\n".join(lines) + "\n")
    ds.export_review(base)
    ds.export_records(base)
    return {k: v for k, v in summary.items() if k != "per_query"}


def main():
    print(json.dumps(annotate(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

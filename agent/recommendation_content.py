"""Grounded public presentation shared by result cards and Word exports."""
from copy import deepcopy
import math

from retrieval.catalog import equal_value, attribute_value

SPEC_NAMES = {'material': '材质', 'size': '尺寸或尺码', 'capacity_ml': '容量 ml',
              'volume_ml': '单件容量 ml', 'coating': '涂层', 'lid_included': '附带盖子',
              'neck_type': '口径', 'stage': '段数', 'net_weight_g': '单件净含量 g',
              'pack_count': '包装数量', 'pieces_per_pack': '每包片数', 'sheets_per_pack': '每包抽数',
              'cup_type': '杯型', 'brush_material': '刷毛材质', 'includes_nipple_brush': '附带奶嘴刷',
              'package_type': '包装类型', 'set_pieces': '套装件数', 'scent': '香型'}


def shown(value):
    return ('是' if value else '否') if isinstance(value, bool) else str(value)


def price_text(product):
    value = product.get('price')
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        return '暂无价格'
    return f"{value:.2f} {product.get('currency') or 'CNY'}"


def reasons(product, intent=None):
    intent = intent or {}
    attrs = product.get('attributes') or product.get('specs') or {}
    product = {**product, 'attributes': attrs}
    matches = []
    price = product.get('price')
    lower, upper = intent.get('price_min'), intent.get('price_max')
    if type(price) in (int, float) and math.isfinite(price) and (lower is not None or upper is not None):
        if (lower is None or price >= lower) and (upper is None or price <= upper):
            matches.append(f"价格为{price_text(product)}，符合本次预算条件。")
    requested = dict(intent.get('attributes') or {})
    for name in ('material', 'coating', 'size_cm'):
        if intent.get(name) is not None:
            requested.setdefault(name, intent[name])
    for key, wanted in requested.items():
        actual = attribute_value(product, key)
        if key == 'coating' and type(actual) is not bool:
            continue
        if actual is not None and equal_value(actual, wanted):
            if key == 'coating':
                matches.append('商品字段明确标注无涂层，符合本次要求。' if actual is False else '商品字段标注带涂层，符合本次要求。')
            else:
                matches.append(f"{SPEC_NAMES.get(key, '规格')}为{shown(actual)}，与本次要求匹配。")
    excluded_attributes = dict(intent.get('excluded_attributes') or {})
    if intent.get('excluded_materials'):
        excluded_attributes.setdefault('material', intent['excluded_materials'])
    for key, excluded in excluded_attributes.items():
        actual = attribute_value(product, key)
        if actual is not None and not any(equal_value(actual, v) for v in excluded):
            matches.append(f"{SPEC_NAMES.get(key, '规格')}为{shown(actual)}，未使用本次排除的规格。")
    wanted_brands = intent.get('brands') or ([intent['brand']] if intent.get('brand') else [])
    if product.get('brand') in wanted_brands:
        matches.append(f"品牌为{product['brand']}，符合指定品牌。")
    # Factual fallback for broad queries; no invented functionality or ranking claims.
    if not matches:
        for key in ('material', 'capacity_ml', 'size', 'stage', 'package_type'):
            if attrs.get(key) is not None:
                matches.append(f"商品资料标注{SPEC_NAMES[key]}为{shown(attrs[key])}，可用于比较选择。")
                break
    if not matches:
        matches.append(f"本次结果中的{product.get('category') or '商品'}，可结合品牌和规格进一步比较。")
    preferences = product.get('preference_reasons') or []
    if preferences:
        matches = matches[:2] + [f"本次偏好匹配：{reason}" for reason in preferences if isinstance(reason, str) and reason.strip()][:1]
    return list(dict.fromkeys(matches))[:3]


def enrich_response(response):
    result = deepcopy(response)
    for product in result.get('results', []):
        if not product.get('recommendation_reasons'):
            product['recommendation_reasons'] = reasons(product, result.get('intent'))
    return result


def document_content(response, query):
    result = enrich_response(response)
    # Never send execution state, personal profiles, scores or raw answer to the document.
    products = []
    for p in result.get('results', [])[:10]:
        products.append({k: p.get(k) for k in ('product_id', 'title', 'category', 'brand', 'price', 'currency',
                                              'attributes', 'specs', 'is_synthetic', 'synthetic', 'recommendation_reasons')})
    return {'query': query, 'products': products}

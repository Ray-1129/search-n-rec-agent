"""Week 2 hard constraints, fail closed on missing required metadata."""
import math
from agent.query_enhancement import Intent


def material_matches(actual, expected):
    if not isinstance(actual, str):
        return False
    a, b = actual.strip().casefold(), expected.strip().casefold()
    return a == b or (b == '不锈钢' and a in {'304不锈钢', '316不锈钢', '316l不锈钢'})


def rejection_reasons(product, intent):
    reasons = []
    if product.get('category') != intent.category:
        reasons.append('category')
    brand = product.get('brand')
    if intent.brands and brand not in intent.brands:
        reasons.append('brand')
    if intent.excluded_brands and (not brand or brand in intent.excluded_brands):
        reasons.append('excluded_brand')
    if intent.price_min is not None or intent.price_max is not None:
        price = product.get('price')
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price < 0:
            reasons.append('price_unknown')
        elif (intent.price_min is not None and price < intent.price_min) or (intent.price_max is not None and price > intent.price_max):
            reasons.append('price')
    attrs = product.get('attributes')
    attrs = attrs if isinstance(attrs, dict) else {}
    material = attrs.get('material')
    if intent.material is not None and not material_matches(material, intent.material):
        reasons.append('material')
    if intent.excluded_materials and (not isinstance(material, str) or not material.strip() or any(material_matches(material, m) for m in intent.excluded_materials)):
        reasons.append('excluded_material')
    if intent.coating is not None and (type(attrs.get('coating')) is not bool or attrs['coating'] != intent.coating):
        reasons.append('coating')
    return reasons


def filter_products(products, intent):
    """Preserve ranking; inclusive price bounds; never mutate input or pad results."""
    intent = Intent.model_validate(intent)
    if intent.status != 'ready':
        return []
    return [p for p in products if not rejection_reasons(p, intent)]

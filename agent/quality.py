"""Conservative lexical evidence check, not a calibrated relevance metric."""
import json
import re

FEATURES = ('防漏', '防胀气', '易清洗', '便携', '保温', '防滑', '耐摔')

def requested_features(query):
    return [term for term in FEATURES if term in query and not re.search(
        r'(?:不要|不需要|无需|不用|不要求|非|不)[，,\s的]*'+re.escape(term), query)]

def assess_quality(query, results):
    features = requested_features(query)
    unsupported = []
    for p in results:
        data = p.model_dump() if hasattr(p, 'model_dump') else p
        # Scores, query provenance and rankings are not product evidence.
        evidence = ' '.join(str(data.get(k, '')) for k in ('title', 'description'))
        attributes=data.get('attributes', {})
        evidence += json.dumps({k:v for k,v in attributes.items() if v not in (False,None,'false')}, ensure_ascii=False)
        missing = [f for f in features if f not in evidence or re.search(
            r'(?:不|非|无|未)(?:具备|支持|具有)?'+re.escape(f), evidence)]
        if missing:
            unsupported.append({'product_id': data['product_id'], 'missing_evidence': missing})
    return {'passed': not unsupported, 'features': features, 'checked_count': len(results),
            'unsupported': unsupported, 'method': 'explicit-feature-evidence-v1',
            'limitation': '仅检查已支持功能词的文字证据，不证明使用效果、安全性或整体语义相关性。'}

def generate_answer(state):
    if not state.results:
        return '本次检索未找到可确认满足需求的商品。已按原条件检查，未放宽预算；这不代表全库没有合适商品。'
    lines = ['找到以下商品，已核对当前目录中的硬条件和支持的功能词证据：']
    for i, p in enumerate(state.results, 1):
        lines.append(f'{i}. {p.title}，¥{p.price:.2f}（商品 ID：{p.product_id}）')
        reasons=p.model_dump().get('preference_reasons',[])
        if reasons:
            lines.append('   画像匹配：'+'；'.join(reasons))
    lines.append('排序供参考；资料中的功能描述不等于实际效果验证。')
    if state.warnings:
        lines.extend(dict.fromkeys(state.warnings))
    return '\n'.join(lines)

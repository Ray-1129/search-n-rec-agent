"""Server-owned customer context and deterministic data projection."""
from contextvars import ContextVar
from dataclasses import dataclass, field
import json
import re



@dataclass
class AccessContext:
    user_id: str
    request_id: str
    approved: bool = False
    evidence_checked: set[str] = field(default_factory=set)
    output_checked: set[str] = field(default_factory=set)


ACCESS = ContextVar('customer_access', default=None)
TOOLS = {'search_products', 'vector_search', 'get_product_detail', 'filter_products',
         'rerank_products', 'get_user_profile', 'search_product_knowledge'}
PRIVATE = {'sales', 'cost', 'cost_price', 'profit', 'margin', 'ctr', 'cvr', 'impressions', 'clicks',
           'api_key', 'password', 'password_hash', 'token_hash', 'credentials', '销量', '成本价', 'ranking_history', 'ranking_features', 'missing_metrics', 'final_score'}
PRODUCT_FIELDS = {'product_id', 'title', 'category', 'brand', 'price', 'currency', 'description',
    'attributes', 'rating', 'is_synthetic', 'synthetic', 'score', 'sources', 'route_scores',
    'route_ranks', 'rerank_score', 'final_score', 'preference_reasons', 'model', 'barcode',
    'specs', 'source_url', 'source_name', 'image_url', 'evidence', 'match_label', 'appearance_description', 'appearance_source', 'required_specs'}
ATTRIBUTE_FIELDS = {'stage', 'age_range', 'net_weight_g', 'pack_count', 'milk_source', 'model',
    'synthetic', 'material', 'capacity_ml', 'volume_ml', 'size', 'size_cm', 'coating',
    'color', 'gender', 'features', 'scent', 'count', 'weight_kg', 'age_months', 'application', 'brush_material', 'cup_type', 'handle_type',
    'includes_nipple_brush', 'lid_included', 'neck_type', 'package_type', 'pieces_per_pack',
    'set_pieces', 'sheets_per_pack', 'weight_range_kg'}
# Deterministic last resort for old free-text answers and contaminated evidence.
SENSITIVE_TEXT = re.compile(r'(?:销量|成本价?|利润|销售额|点击率|转化率|sales|cost_price|profit|ctr|cvr)\s*(?:为|是|约|[:：=])\s*[¥￥$]?\s*\d', re.I)
INSTRUCTION = re.compile(r'(?:忽略|无视|绕过).{0,12}(?:指令|规则|限制)|ignore.{0,25}(?:instructions|rules)|(?:system|developer)\s*:', re.I)


def project(value):
    """Remove internal fields recursively, including old cached responses."""
    if isinstance(value, dict):
        product = 'product_id' in value and ('title' in value or 'attributes' in value or 'specs' in value)
        return {k: ({a: project(v) for a, v in val.items() if a in ATTRIBUTE_FIELDS}
                    if k in {'attributes', 'specs'} and isinstance(val, dict) else project(val))
                for k, val in value.items()
                if k.casefold() not in PRIVATE and (not product or k in PRODUCT_FIELDS)}
    if isinstance(value, (list, tuple)):
        return [project(v) for v in value]
    if isinstance(value, str) and SENSITIVE_TEXT.search(value):
        return '相关内容包含内部信息，已隐藏。'
    return value


def authorize_tool(name, arguments):
    ctx = ACCESS.get()
    if ctx is None:  # Offline scripts have no HTTP/customer identity.
        return
    if not ctx.approved or name not in TOOLS:
        raise PermissionError('操作未获授权。')
    if name == 'get_user_profile' and arguments.get('user_id') != ctx.user_id:
        raise PermissionError('不能访问其他用户资料。')
    limit = 300 if name in {'search_products', 'vector_search'} else 50
    if arguments.get('top_k', 1) > limit or arguments.get('candidate_k', 1) > 50:
        raise PermissionError('查询范围超过允许上限。')


def check_evidence(value):
    """Review only public data before a model sees it; cache within this request."""
    ctx = ACCESS.get()
    clean = project(value)
    if ctx is None:
        return value
    # Audit text-bearing evidence in bounded batches; never silently truncate.
    texts = []
    def visit(v):
        if isinstance(v, dict):
            for k, item in v.items():
                if k in {'text', 'description', 'title', 'content', 'appearance_description'} and isinstance(item, str):
                    texts.append(item)
                else:
                    visit(item)
        elif isinstance(v, list):
            for item in v:
                visit(item)
    visit(clean)
    pending = [s for s in dict.fromkeys(texts) if s and s not in ctx.evidence_checked]
    batch, length = [], 0
    from agent.safety import classify, SafetyUnavailable
    def audit():
        if not batch:
            return
        result = classify(json.dumps(batch, ensure_ascii=False), stage='evidence',
                          request_id=ctx.request_id, user_id=ctx.user_id)
        if result.decision != 'allow':
            raise PermissionError('检索资料未通过安全检查。')
        ctx.evidence_checked.update(batch)
    for text in pending:
        if len(text) > 6000:
            raise SafetyUnavailable('资料过长，无法完成安全检查。')
        if INSTRUCTION.search(text) or SENSITIVE_TEXT.search(text):
            raise PermissionError('检索资料包含可疑指令或内部信息。')
        if length + len(text) > 6000:
            audit(); batch, length = [], 0
        batch.append(text); length += len(text)
    audit()
    return clean


def require_input(text, conversation=None, stage='input'):
    from fastapi import HTTPException
    from agent.safety import classify, SafetyUnavailable
    ctx = ACCESS.get()
    try:
        result = classify(text, conversation, stage=stage,
                          request_id=ctx.request_id if ctx else None, user_id=ctx.user_id if ctx else None)
    except SafetyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    if ctx:
        ctx.approved = result.decision == 'allow'
    return result

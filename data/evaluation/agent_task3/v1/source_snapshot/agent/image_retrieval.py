"""Text evidence retrieval across the independent real catalog; never identity proof."""
from typing import Literal
from pydantic import Field, field_validator
from agent.image_catalog import (ConfirmedProduct, load_real_products, normalized, spec_value,
    valid_barcode, public_product, attach_source, CATALOG, KNOWLEDGE_DB, VERSION)

class CandidateRequest(ConfirmedProduct):
    analysis_id: str | None = Field(default=None, max_length=64)
    description: str = Field(min_length=1, max_length=1500)
    category: str = Field(default='奶瓶', max_length=80)
    excluded_materials: list[str] = Field(default_factory=list, max_length=8)
    @field_validator('description')
    @classmethod
    def meaningful_description(cls,value):
        if not value.strip():raise ValueError('请填写可见外观描述')
        return value.strip()

    image_status: Literal['readable','describable','manual','multiple','unrelated','unreadable'] = 'manual'

def eligible_products(request, products):
    from agent.image_categories import category, material_matches
    def agrees(p):
        if not category(request.category) or category(request.category) != category(p['category']):
            return False
        if request.brand and normalized(request.brand) not in {normalized(v) for v in [p['brand'],*p['brand_aliases']]}:return False
        if request.model and normalized(request.model) not in {normalized(v) for v in [p['model'],*p['model_aliases']]}:return False
        if request.barcode and (not valid_barcode(request.barcode) or request.barcode != p['barcode']):return False
        if any(material_matches(v,p['specs'].get('material','')) for v in request.excluded_materials): return False
        return all(k in p['specs'] and (material_matches(v,p['specs'][k]) if k == 'material'
                   else spec_value(k,v)==spec_value(k,p['specs'][k])) for k,v in request.specs.items())
    return [p for p in products if agrees(p)]

def search_candidates(request, products=None, retriever=None):
    from agent.image_categories import category
    if not category(request.category):
        return dict(status='unsupported_category', message='真实目录目前覆盖奶瓶、炒锅和奶锅；该品类暂未收录。', candidates=[])
    if request.image_status in {'multiple','unrelated','unreadable'}:
        return dict(status='insufficient',message='请更换清晰的单商品照片，或手动确认一个目标商品。',candidates=[])
    if not request.description.strip():raise ValueError('请填写可见外观描述。')
    products=load_real_products() if products is None else products
    eligible=eligible_products(request,products)
    if not eligible:return dict(status='not_found',message='确认的身份或规格与目录不一致，没有可展示的候选。',candidates=[])
    from rag.vector_knowledge import retrieve
    result=(retriever or retrieve)(None, request.description, candidate_k=50, top_k=8,
        path=KNOWLEDGE_DB,catalog_path=CATALOG,generation_version=VERSION,synthetic=False,
        eligible_ids={p['product_id'] for p in eligible})
    # Aggregate all reranked chunks, not just the first eight, so one product cannot crowd out others.
    from agent.access import check_evidence
    chunks=check_evidence(result.get('ranked_candidates',result['sources']))
    lookup={p['product_id']:p for p in eligible};grouped={}
    for item in chunks:
        pid=item['product_id']
        if pid not in lookup:continue
        grouped.setdefault(pid,[]).append(attach_source(dict(item),lookup[pid]))
    ordered=sorted(grouped,key=lambda pid:(-max(x.get('rerank_score',x['retrieval_score']) for x in grouped[pid]),pid))[:5]
    candidates=[]
    for pid in ordered:
        p=lookup[pid]
        candidates.append(dict(product=public_product(p),match_label='相似候选（未经同款验证）',
            evidence=grouped[pid][:2],missing_fields=[k for k in ['model',*p['required_specs']] if (not request.model if k=='model' else k not in request.specs)]))
    return dict(status='candidates',message='文字相关性只能寻找相似候选，请核对型号和规格后选择；选择不证明同款。',candidates=candidates)

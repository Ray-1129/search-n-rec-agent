"""Explainable demo scoring, not calibrated click or relevance probabilities."""
import math
import re
from retrieval.performance import measured

WEIGHTS = {'relevance':0.50, 'preference':0.20, 'ctr':0.15, 'cvr':0.15}

def material_matches(preferred, actual):
    def grade(text):
        m=re.search(r'(?<!\d)(304|316L|316)(?!\d)',str(text).upper())
        return m.group(1) if m else None
    a,b=grade(preferred),grade(actual)
    if a or b:
        return a is not None and a==b
    return str(preferred).strip().casefold()==str(actual).strip().casefold()

def preference_features(product, profile):
    if profile.get('dynamic_memory_enabled'):
        return dynamic_features(product, profile)
    values={};reasons=[]
    interval=profile.get('preferred_price')
    if interval:
        lo,hi=interval;price=float(product['price'])
        distance=max(lo-price,price-hi,0)
        values['price']=max(0.,1-distance/max(hi-lo,1.))
        if distance==0:reasons.append('价格位于偏好区间')
    materials=profile.get('preferred_material',[])
    if materials:
        matched=any(material_matches(m,product.get('attributes',{}).get('material','')) for m in materials)
        values['material']=float(matched)
        if matched:reasons.append('材质符合历史偏好')
    categories=profile.get('recent_categories') or profile.get('preferred_categories',[])
    if categories:
        values['category']=float(product['category'] in categories)
        if values['category']:reasons.append('品类符合历史偏好')
    return (sum(values.values())/len(values) if values else 0.),values,reasons

def dimension_match(product, dimension, value):
    if dimension == 'price':
        lo, hi = value; price = float(product['price'])
        return max(0.,1-max(lo-price,price-hi,0)/max(hi-lo,1.))
    if dimension == 'material':
        return float(material_matches(value,product.get('attributes',{}).get('material','')))
    if dimension == 'brand':
        return float(str(value).casefold() == str(product.get('brand','')).casefold())
    return float(value == product['category'])


def dynamic_features(product, profile):
    """Fixed four-dimensional neutral baseline; decay never divides itself out."""
    fields = {'price':'preferred_price','material':'preferred_material','brand':'preferred_brands','category':'recent_categories'}
    names = {'price':'价格','material':'材质','brand':'品牌','category':'品类'}
    applicable = [p for p in profile.get('dynamic_preferences',[]) if p['category'] == product['category']]
    values = {}; reasons = []
    for dimension, field in fields.items():
        records = [p for p in applicable if p['dimension'] == dimension]
        confirmed = [p for p in records if p['kind'] == 'manual']
        manual = profile.get(field)
        if confirmed:
            contributions = [p['polarity'] * dimension_match(product,dimension,p['value']) for p in confirmed]
            values[dimension] = sum(contributions)/max(1,len(contributions))
            if any(contributions): reasons.append(names[dimension]+'匹配已确认的偏好')
        elif manual:
            options = [manual] if dimension == 'price' else manual
            matched = max(dimension_match(product,dimension,v) for v in options)
            values[dimension] = 2 * matched - 1
            if matched: reasons.append(names[dimension]+'符合手动偏好')
        else:
            total = sum(p['polarity']*dimension_match(product,dimension,p['value'])*p['reliability']*p['time_weight'] for p in records)
            denominator = max(1.,sum(p['reliability'] for p in records))
            values[dimension] = max(-1.,min(1.,total/denominator))
            for p in records:
                if dimension_match(product,dimension,p['value']):
                    reasons.append(names[dimension]+('匹配偏好' if p['polarity'] > 0 else '匹配不喜欢的偏好，降低排序')+
                                   f"（{p['kind']}，时间权重{p['time_weight']:.2f}）")
    contribution = max(-1.,min(1.,sum(values.values())/4))
    return .5 + .5 * contribution, values, reasons


def rate(value):
    try:
        number=float(value)
        if math.isfinite(number) and 0<=number<=1:return number,False
    except (TypeError,ValueError):pass
    return 0.,True

@measured('ranking.personalize')
def personalize(products,profile,top_k,weights=None):
    weights=dict(WEIGHTS if weights is None else weights)
    if set(weights)!=set(WEIGHTS) or any(not math.isfinite(v) or v<0 for v in weights.values()) or not math.isclose(sum(weights.values()),1.):
        raise ValueError('Invalid ranking weights')
    scored=[]
    for p in products:
        raw=float(p['rerank_score'])
        if not math.isfinite(raw):raise ValueError('Invalid relevance score')
        relevance=1/(1+math.exp(-raw)) if raw>=0 else math.exp(raw)/(1+math.exp(raw))
        preference,features,reasons=preference_features(p,profile)
        ctr,ctr_missing=rate(p.get('ctr'));cvr,cvr_missing=rate(p.get('cvr'))
        components=dict(relevance=relevance,preference=preference,ctr=ctr,cvr=cvr)
        final=sum(weights[k]*components[k] for k in weights)
        scored.append(dict(p,score=final,final_score=final,ranking_features=components,
            preference_features=features,preference_reasons=reasons,ranking_weights=weights,
            missing_metrics=[k for k,v in [('ctr',ctr_missing),('cvr',cvr_missing)] if v]))
    scored.sort(key=lambda p:(-p['final_score'],p['rerank_rank'],p['product_id']))
    return [dict(p,final_rank=i+1) for i,p in enumerate(scored[:top_k])]

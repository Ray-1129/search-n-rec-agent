"""Product-scoped knowledge retrieval from traceable synthetic catalog facts."""
import hashlib
import json
from functools import lru_cache
from retrieval.catalog import PRODUCTS, load_products
from retrieval.strategy import Strategy

@lru_cache(maxsize=1)
def _catalog(stamp):
    return {p['product_id']:p for p in load_products()}

def product_knowledge(product_id):
    stat=PRODUCTS.stat()
    product=_catalog((stat.st_mtime_ns,stat.st_size)).get(product_id)
    if product is None:
        raise KeyError(product_id)
    fields=[('title','商品名称',product['title']),('price','价格 人民币 元',product['price']),
            ('description','商品说明',product['description'])]
    names={'material':'材质 不锈钢 玻璃 塑料','coating':'涂层 无涂层 有涂层',
           'size':'尺寸 直径','lid_included':'锅盖 配盖 是否带盖','capacity_ml':'容量 毫升',
           'volume_ml':'容量 毫升','net_weight_g':'净重 克','pack_count':'包装 数量',
           'neck_type':'瓶口 宽口径','color':'颜色','age_range':'适用年龄','stage':'奶粉段位'}
    fields += [(f'attributes.{key}',names.get(key,key),value) for key,value in product['attributes'].items() if key not in {'synthetic','model'}]
    documents=[]
    for field,label,value in fields:
        # Labels help retrieval only; never present synonym labels as product facts.
        text=f'{field}: {json.dumps(value,ensure_ascii=False)}'
        documents.append({'source_id':f'{product_id}:{field}', 'product_id':product_id,
                          'field':field,'text':text,'search_text':label+' '+text,
                          'source_path':'data/week1_task2/products.csv',
                          'content_sha256':hashlib.sha256(text.encode()).hexdigest(),
                          'synthetic':True})
    return documents

def retrieve_evidence(product_id,question,top_k=4):
    if type(top_k) is not int or not 1<=top_k<=8:
        raise ValueError('top_k must be 1..8')
    docs=product_knowledge(product_id)
    index=Strategy([{'title':d['search_text'],'category':'','brand':''} for d in docs])
    scores=index.score_text(question)
    return [dict(docs[i],retrieval_score=float(scores[i])) for i in sorted(range(len(docs)),key=lambda i:(-scores[i],i)) if scores[i]>0][:top_k]

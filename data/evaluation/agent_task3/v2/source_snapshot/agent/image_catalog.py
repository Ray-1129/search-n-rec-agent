"""Real SKU catalog kept separate from the synthetic teaching catalog."""
import json
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal
from pydantic import Field, field_validator, model_validator
from agent.image_recognition import StrictModel, SPEC_KEYS

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data/real_products/catalog.json'
KNOWLEDGE_DB = ROOT / 'data/real_products/knowledge.sqlite3'
VERSION = 'real-product-evidence-v4'

def normalized(value):
    text = unicodedata.normalize('NFKC', value).casefold()
    return re.sub(r'[\s\-_.·/]+', '', text)

def spec_value(key, value):
    text = re.sub(r'\s+', '', unicodedata.normalize('NFKC', value).casefold())
    if key in {'capacity_ml', 'size_cm', 'pack_count', 'net_weight_g'}:
        pattern = r'(\d+(?:\.\d+)?)(ml|毫升|l|升|cm|厘米|mm|毫米|g|克|kg|千克|个|件|只|包装)?'
        match = re.fullmatch(pattern, text)
        if match:
            unit = match[2] or ''
            units = {'capacity_ml': {'':1,'ml':1,'毫升':1,'l':1000,'升':1000},
                'size_cm': {'':1,'cm':1,'厘米':1,'mm':Decimal('.1'),'毫米':Decimal('.1')},
                'net_weight_g': {'':1,'g':1,'克':1,'kg':1000,'千克':1000},
                'pack_count': {'':1,'个':1,'件':1,'只':1,'包装':1}}[key]
            if unit in units:
                return str((Decimal(match[1]) * units[unit]).normalize())
    return normalized(value)

def valid_barcode(value):
    if not re.fullmatch(r'(?:\d{8}|\d{12}|\d{13}|\d{14})', value):
        return False
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(value[:-1])))
    return (10 - total % 10) % 10 == int(value[-1])

class ConfirmedProduct(StrictModel):
    brand: str = Field(default='', max_length=200)
    model: str = Field(default='', max_length=200)
    barcode: str = Field(default='', max_length=30)
    specs: dict[str, str] = Field(default_factory=dict, max_length=6)
    @field_validator('brand', 'model', 'barcode')
    @classmethod
    def stripped(cls, value, info):
        if info.field_name == 'barcode':
            return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value))
        return value.strip()
    @field_validator('specs')
    @classmethod
    def specs_valid(cls, value):
        if set(value) - SPEC_KEYS or any(not v.strip() or len(v) > 200 for v in value.values()):
            raise ValueError('Unsupported/empty specs')
        for key, text in value.items():
            if key in {'capacity_ml','size_cm','pack_count','net_weight_g'}:
                try:
                    number = Decimal(spec_value(key, text))
                    if not number.is_finite() or number <= 0 or (key == 'pack_count' and number != number.to_integral_value()):
                        raise ValueError('Positive numeric specification required')
                except InvalidOperation:
                    raise ValueError('Specification has an invalid number or unit') from None
        return {k: v.strip() for k,v in value.items()}

class SourceDocument(StrictModel):
    collected_at: str = Field(default='', max_length=10)
    source_url: str = Field(min_length=1, max_length=2000, pattern=r'^https://')
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=12000)

class RealProduct(ConfirmedProduct):
    image_source_url: str = Field(default='', max_length=2000)
    product_id: str = Field(pattern=r'^REAL_[A-Za-z0-9_-]{1,70}$')
    title: str = Field(min_length=1, max_length=300)
    category: str = Field(min_length=1, max_length=80)
    brand: str = Field(min_length=1, max_length=200)
    model: str = Field(min_length=1, max_length=200)
    brand_aliases: list[str] = Field(default_factory=list, max_length=20)
    model_aliases: list[str] = Field(default_factory=list, max_length=20)
    required_specs: list[str] = Field(default_factory=list, max_length=6)
    # Unknown price stays null, never masquerades as zero or a live selling price.
    price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    appearance_description: str = Field(default='', max_length=2000)
    appearance_source: str = Field(default='用户提供的商品照片，人工观察；不证明型号或规格', max_length=300)
    photo_reference: str = Field(default='', max_length=300)
    documents: list[SourceDocument] = Field(min_length=1, max_length=20)
    @model_validator(mode='after')
    def identity_valid(self):
        if not self.brand or not self.model or not normalized(self.brand) or not normalized(self.model):
            raise ValueError('Brand/model required')
        if self.barcode and not valid_barcode(self.barcode):
            raise ValueError('Invalid GTIN checksum')
        if len(set(self.required_specs)) != len(self.required_specs) or set(self.required_specs) - set(self.specs):
            raise ValueError('Required specs must have catalog values')
        if any(not normalized(v) or len(v) > 200 for v in self.brand_aliases + self.model_aliases):
            raise ValueError('Invalid aliases')
        return self

def load_real_products(path=CATALOG):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data, list) or len(data) > 1000:
        raise ValueError('Catalog must be a list of at most 1000 products')
    products = [RealProduct.model_validate(row).model_dump() for row in data]
    if len({p['product_id'] for p in products}) != len(products):
        raise ValueError('Duplicate real IDs')
    return products

def public_product(product):
    return {k: v for k,v in product.items() if k not in {'documents', 'brand_aliases', 'model_aliases', 'photo_reference'}}

def match_product(info, products=None):
    products = load_real_products() if products is None else products
    def result(status, message, candidates=(), missing=()):
        return dict(status=status, message=message, candidates=[public_product(p) for p in candidates],
                    missing_fields=sorted(set(missing)), product=None)
    if not products:
        return result('catalog_empty', '真实商品小库尚未导入，暂时无法查找同款。')
    if info.barcode and not valid_barcode(info.barcode):
        return result('insufficient', '条码格式或校验位不正确，请核对包装上的完整数字。', missing=['barcode'])
    if info.barcode:
        candidates = [p for p in products if p['barcode'] == info.barcode]
        if not candidates:
            return result('not_found', '库内没有此条码对应的商品，未找到同款。')
        identity = 'barcode'
    elif normalized(info.brand) and normalized(info.model):
        candidates = [p for p in products if normalized(info.brand) in {normalized(v) for v in [p['brand'], *p['brand_aliases']]}
            and normalized(info.model) in {normalized(v) for v in [p['model'], *p['model_aliases']]}]
        if not candidates:
            return result('not_found', '库内没有匹配的品牌和型号，未找到同款。')
        identity = 'brand_model'
    else:
        return result('insufficient', '请补充品牌和型号，或完整条码；仅凭外观不能确认同款。',
                      missing=[k for k in ('brand', 'model') if not normalized(getattr(info,k))])
    def agrees(p):
        if info.brand and normalized(info.brand) not in {normalized(v) for v in [p['brand'], *p['brand_aliases']]}:
            return False
        if info.model and normalized(info.model) not in {normalized(v) for v in [p['model'], *p['model_aliases']]}:
            return False
        return all(k in p['specs'] and spec_value(k,v) == spec_value(k,p['specs'][k]) for k,v in info.specs.items())
    compatible = [p for p in candidates if agrees(p)]
    if not compatible:
        return result('not_found', '识别信息与库内型号或规格不一致，未确认同款。')
    missing = [k for p in compatible for k in p['required_specs'] if k not in info.specs]
    if len(compatible) > 1:
        return result('ambiguous', '存在多个规格，请补充容量、颜色或包装数量后再次匹配。', compatible, missing)
    if missing and identity != 'barcode':
        return result('insufficient', '型号已找到，请补充必要规格以确认同款。', compatible, missing)
    return dict(status='exact', message='已按身份标识及规格确认库内同款。',
                matched_by=identity, product=public_product(compatible[0]), candidates=[], missing_fields=[])

def knowledge_documents(product):
    for i, source in enumerate(product['documents']):
        yield dict(product_id=product['product_id'], field='document_'+str(i),
                   title=source['title'], text=source['text'])

    if product.get('appearance_description'):
        yield dict(product_id=product['product_id'], field='appearance',
                   title='商品参考照片的外观观察', text=product['brand']+' '+product['category']+' '+product['appearance_description'])

def attach_source(item, product):
    if item['field'] == 'appearance':
        item.update(title='商品参考照片的外观观察', source_type='provided_photo_observation',
                    source_label=product['appearance_source'], source_url=None)
    else:
        source=product['documents'][int(item['field'].split('_')[1])]
        item.update(source_url=source['source_url'], title=source['title'], source_type='official_product_document')
    return item

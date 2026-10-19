"""Validated business tools for the Week 3 agent; no HTTP dependency."""
from copy import deepcopy
import csv
import json
from time import perf_counter
from typing import Any, Literal
from dataclasses import dataclass
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from agent.query_enhancement import Intent
from retrieval.catalog import PRODUCTS, DATA, load_products

class ToolInput(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)

class SearchInput(ToolInput):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=50, ge=1, le=1000)
    @field_validator('query')
    @classmethod
    def text(cls, value):
        if not value.strip():
            raise ValueError('Blank query')
        return value.strip()

class ProductSearchInput(SearchInput):
    method: Literal['bm25', 'hybrid'] = 'hybrid'

class ProductRecord(BaseModel):
    """Preserve existing retrieval fields while validating the common product shape."""
    model_config = ConfigDict(extra='allow', strict=True, allow_inf_nan=False)
    product_id: str = Field(min_length=1, max_length=80)
    title: str
    category: str
    brand: str
    price: float = Field(ge=0)
    attributes: dict[str, Any]
    score: float = 0.0

class FilterInput(ToolInput):
    products: list[ProductRecord] = Field(max_length=20000)
    intent: Intent
    @model_validator(mode='after')
    def ready(self):
        if self.intent.status != 'ready':
            raise ValueError('Filtering requires a ready intent')
        return self

class RerankInput(SearchInput):
    top_k: int = Field(default=10, ge=1, le=50)
    products: list[ProductRecord] = Field(max_length=50)
    user_profile: dict[str, Any] | None = None
    @field_validator('user_profile')
    @classmethod
    def valid_profile(cls,value):
        if value:
            from agent.user_memory import UserMemory
            UserMemory.model_validate({k:v for k,v in value.items() if k in UserMemory.model_fields})
        return value
    @model_validator(mode='after')
    def unique(self):
        if len({p.product_id for p in self.products}) != len(self.products):
            raise ValueError('Duplicate product IDs')
        return self

class ProductIdInput(ToolInput):
    product_id: str = Field(min_length=1, max_length=80)
    @field_validator('product_id')
    @classmethod
    def text(cls, value):
        if not value.strip():
            raise ValueError('Blank product ID')
        return value.strip()

class UserInput(ToolInput):
    user_id: str = Field(min_length=1, max_length=64)
    @field_validator('user_id')
    @classmethod
    def text(cls, value):
        if not value.strip():
            raise ValueError('Blank user ID')
        return value.strip()

class KnowledgeInput(ProductIdInput):
    question: str = Field(min_length=1, max_length=2000)
    candidate_k: int = Field(default=20, ge=1, le=50)
    top_k: int = Field(default=4, ge=1, le=8)
    rerank: bool = True
    @field_validator('question')
    @classmethod
    def text_question(cls, value):
        if not value.strip():
            raise ValueError('Blank question')
        return value.strip()
    @model_validator(mode='after')
    def bounds(self):
        if self.top_k > self.candidate_k:
            raise ValueError('candidate_k must be >= top_k')
        return self

class ToolError(BaseModel):
    code: str
    message: str

class ToolResult(BaseModel):
    status: Literal['success', 'failed']
    data: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    error: ToolError | None = None
    @model_validator(mode='after')
    def consistent(self):
        if (self.status == 'failed') != (self.error is not None):
            raise ValueError('Tool result and error disagree')
        return self

# Cache data by file stamp, independent of model initialization.
_catalog_stamp = None
_catalog = {}
_user_stamp = None
_users = {}

def catalog():
    global _catalog_stamp, _catalog
    stamp = (PRODUCTS.stat().st_mtime_ns, PRODUCTS.stat().st_size)
    if stamp != _catalog_stamp:
        _catalog = {p['product_id']: p for p in load_products()}
        _catalog_stamp = stamp
    return _catalog

def user_profiles():
    global _user_stamp, _users
    path = DATA / 'users.csv'
    stamp = (path.stat().st_mtime_ns, path.stat().st_size)
    if stamp != _user_stamp:
        rows = {}
        with path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                row['preferred_categories'] = json.loads(row['preferred_categories'])
                row['preferred_brands'] = json.loads(row['preferred_brands'])
                row['budget_target'] = float(row['budget_target'])
                row['baby_age_months'] = int(row['baby_age_months'])
                row['is_synthetic'] = row['is_synthetic'].lower() == 'true'
                rows[row['user_id']] = row
        _users, _user_stamp = rows, stamp
    return _users

def search_products(args):
    from retrieval.keyword_search import search_by_keyword
    from retrieval.hybrid_search import hybrid_search
    results = (hybrid_search if args.method == 'hybrid' else search_by_keyword)(args.query, args.top_k)
    return {'results': results, 'returned_count': len(results), 'method': args.method}

def vector_search(args):
    from retrieval.vector_search import vector_search as search
    results = search(args.query, args.top_k)
    return {'results': results, 'returned_count': len(results), 'method': 'vector'}

def get_product_detail(args):
    return {'product': deepcopy(catalog()[args.product_id])}

def filter_products(args):
    from retrieval.attribute_filter import filter_products as apply
    products = [p.model_dump() for p in args.products]
    results = apply(products, args.intent)
    return {'results': results, 'before': len(products), 'after': len(results), 'returned_count': len(results)}

def rerank_products(args):
    from ranking.reranker import rerank_products as rank
    products = [p.model_dump() for p in args.products]
    from agent.access import ACCESS
    if ACCESS.get():
        for product in products:
            original = catalog().get(product['product_id'], {})
            product.update({k: original[k] for k in ('ctr', 'cvr') if k in original})
    results = rank(args.query, products,
                   len(args.products) if args.user_profile and args.products else args.top_k)
    if args.user_profile:
        from ranking.personalization import personalize
        results = personalize(results,args.user_profile,args.top_k)
    return {'results': results, 'input_count': len(args.products), 'returned_count': len(results)}

def get_user_profile(args):
    from agent.accounts import CURRENT_USER, get_store
    account_id = CURRENT_USER.get()
    if account_id:
        if args.user_id != account_id:
            raise KeyError(args.user_id)
        from agent.dynamic_memory import PROFILE_SNAPSHOT
        if PROFILE_SNAPSHOT.get() is not None:
            return {'user_profile': deepcopy(PROFILE_SNAPSHOT.get())}
        from agent.user_memory import account_memory
        return {'user_profile': account_memory(account_id)}
    from agent.user_memory import load_memories
    memories=load_memories()
    if args.user_id in memories:
        return {'user_profile': deepcopy(memories[args.user_id])}
    profile=deepcopy(user_profiles()[args.user_id])
    profile.update(preferred_price=None,preferred_material=[],
        recent_categories=list(profile['preferred_categories']),source='synthetic-csv')
    return {'user_profile': profile}

def search_product_knowledge(args):
    from rag.vector_knowledge import retrieve
    if args.product_id.startswith('REAL_'):
        from agent.image_catalog import load_real_products, CATALOG, KNOWLEDGE_DB, VERSION, attach_source
        product = next((p for p in load_real_products() if p['product_id'] == args.product_id), None)
        if product is None:
            raise KeyError(args.product_id)
        result = retrieve(args.product_id, args.question, args.candidate_k, args.top_k, args.rerank,
                          path=KNOWLEDGE_DB, catalog_path=CATALOG, generation_version=VERSION, synthetic=False)
        # document_N is a stable source locator inside this catalog generation.
        for item in result['sources'] + result['candidates']:
            attach_source(item, product)
        return result
    # Resolve ID before index availability, giving unknown IDs a deterministic error.
    if args.product_id not in catalog():
        raise KeyError(args.product_id)
    return retrieve(args.product_id, args.question, args.candidate_k, args.top_k, args.rerank)

class ToolData(BaseModel):
    model_config = ConfigDict(extra='allow', allow_inf_nan=False)

class SearchData(ToolData):
    results: list[ProductRecord]
    returned_count: int = Field(ge=0)
    @model_validator(mode='after')
    def counts(self):
        if self.returned_count != len(self.results):
            raise ValueError('Result count mismatch')
        return self

class FilterData(SearchData):
    before: int = Field(ge=0)
    after: int = Field(ge=0)
    @model_validator(mode='after')
    def bounds(self):
        if self.after != self.returned_count or self.before < self.after:
            raise ValueError('Filter count mismatch')
        return self

class RerankData(SearchData):
    input_count: int = Field(ge=0, le=50)
    @model_validator(mode='after')
    def bounds(self):
        if self.returned_count > self.input_count:
            raise ValueError('Rerank count mismatch')
        return self

class DetailData(ToolData):
    product: ProductRecord

class ProfileData(ToolData):
    user_profile: dict[str, Any]

class KnowledgeData(ToolData):
    sources: list[dict[str, Any]]
    candidates: list[dict[str, Any]]
    pipeline: list[dict[str, Any]]
    index: dict[str, Any]

@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[ToolInput]
    handler: Any
    output_model: type[ToolData] = ToolData

class ToolRegistry:
    def __init__(self, specs):
        specs = list(specs)
        self.specs = {spec.name: spec for spec in specs}
        if len(self.specs) != len(specs):
            raise ValueError('Duplicate tool name')

    def describe(self):
        return [{'name': s.name, 'description': s.description,
                 'input_schema': s.input_model.model_json_schema(),
                 'output_schema': ToolResult.model_json_schema(),
                 'data_schema': s.output_model.model_json_schema()} for s in self.specs.values()]

    def invoke(self, name, arguments, state=None, target=None):
        from retrieval.vector_search import VectorUnavailable
        from ranking.reranker import RerankerUnavailable
        from agent.state import ToolCall
        targets = {'candidates', 'filtered_candidates', 'results', 'user_profile'}
        if target is not None and (state is None or target not in targets):
            raise ValueError('Unsupported state target')
        if state is not None and state.status in {'completed', 'clarify', 'out_of_scope', 'failed', 'blocked'}:
            raise ValueError('Cannot execute a tool on a terminal state')
        started = perf_counter()
        args = None
        def fail(code, message):
            return ToolResult(status='failed', error=ToolError(code=code, message=message))
        spec = self.specs.get(name)
        try:
            if spec is None:
                result = fail('unknown_tool', '工具未注册。')
            else:
                from agent.access import authorize_tool, ACCESS, project, check_evidence
                authorize_tool(name, arguments)
                args = spec.input_model.model_validate(arguments)
                # Isolate state and caller-owned inputs from tool handlers.
                raw = deepcopy(spec.handler(args.model_copy(deep=True)))
                if ACCESS.get():
                    raw = check_evidence(raw) if name in {'search_product_knowledge', 'get_user_profile'} else project(raw)
                try:
                    data = spec.output_model.model_validate(raw).model_dump()
                except ValidationError as exc:
                    raise RuntimeError('Invalid tool output') from exc
                if target:
                    key = 'user_profile' if target == 'user_profile' else 'results'
                    if key not in data:
                        raise RuntimeError('Missing tool output')
                    if target == 'user_profile':
                        if not isinstance(data[key], dict):
                            raise RuntimeError('Invalid profile output')
                    else:
                        data[key] = [ProductRecord.model_validate(p).model_dump() for p in data[key]]
                warnings = list(data.pop('warnings', []))
                if name in {'get_product_detail', 'get_user_profile', 'search_product_knowledge'} and not (name=='search_product_knowledge' and args.product_id.startswith('REAL_')) and not (name=='get_user_profile' and not data['user_profile'].get('is_synthetic', True)):
                    warnings.append('数据为模拟学习资料，不代表真实商品或用户。')
                result = ToolResult(status='success', data=data, warnings=warnings)
        except PermissionError:
            result = fail('access_denied', '操作或资料未通过权限与安全检查。')
        except ValidationError:
            result = fail('invalid_arguments', '工具参数不符合输入 Schema。')
        except KeyError:
            result = fail('not_found', '商品或用户 ID 不存在。')
        except (VectorUnavailable, RerankerUnavailable, ImportError):
            result = fail('model_unavailable', '本地模型或索引未就绪、已过期或输入超限，请检查资源。')
        except OSError:
            result = fail('data_unavailable', '本地数据无法读取。')
        except ValueError:
            result = fail('invalid_data', '工具数据或参数不满足执行要求。')
        except Exception as exc:
            from agent.safety import SafetyUnavailable
            if isinstance(exc, SafetyUnavailable):
                result = fail('safety_unavailable', '安全检查暂不可用，请稍后重试。')
            else:
                result = fail('execution_failed', '工具执行失败，请检查本地服务。')
        if state is not None:
            # Record only validated, allowlisted fields; never raw invalid input.
            summary = {}
            if args is not None:
                for key in ('query', 'question', 'product_id', 'user_id', 'top_k', 'candidate_k', 'method', 'rerank'):
                    if hasattr(args, key):
                        summary[key] = getattr(args, key)
                if hasattr(args, 'products'):
                    summary['product_count'] = len(args.products)
                    summary['product_ids'] = [p.product_id for p in args.products[:20]]
                if hasattr(args, 'intent'):
                    summary['intent'] = args.intent.model_dump()
            count = result.data.get('returned_count')
            if count is None:
                if 'sources' in result.data:
                    count = len(result.data['sources'])
                elif 'product' in result.data or 'user_profile' in result.data:
                    count = 1
            state.tool_history.append(ToolCall(tool=name if spec else 'unregistered', arguments=summary,
                status=result.status, latency_ms=round((perf_counter()-started)*1000, 2),
                result_count=count, error_code=result.error.code if result.error else None))
            state.warnings.extend(result.warnings)
            if result.status == 'failed':
                state.status, state.error = 'failed', result.error
            elif target:
                setattr(state, target, deepcopy(result.data['user_profile' if target == 'user_profile' else 'results']))
        return result

REGISTRY = ToolRegistry([
    ToolSpec('search_products', '商品关键词或混合召回，不执行意图解析与硬过滤。', ProductSearchInput, search_products, SearchData),
    ToolSpec('vector_search', '本地 BGE/FAISS 商品语义召回。', SearchInput, vector_search, SearchData),
    ToolSpec('get_product_detail', '按商品 ID 获取当前目录详情。', ProductIdInput, get_product_detail, DetailData),
    ToolSpec('filter_products', '按 ready 意图执行属性硬过滤，保留顺序。', FilterInput, filter_products, FilterData),
    ToolSpec('rerank_products', '对最多50个唯一候选使用BGE重排。', RerankInput, rerank_products, RerankData),
    ToolSpec('get_user_profile', '读取文件中的模拟画像，作为可选排序特征，不加载双塔。', UserInput, get_user_profile, ProfileData),
    ToolSpec('search_product_knowledge', '限定商品检索增强知识与来源，不生成答案。', KnowledgeInput, search_product_knowledge, KnowledgeData),
])

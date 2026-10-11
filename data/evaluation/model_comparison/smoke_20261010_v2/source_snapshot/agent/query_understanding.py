"""Offline, conservative query understanding for the maternal/baby catalog."""
import re
import unicodedata
from typing import Literal
from pydantic import BaseModel, Field

class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000, strict=True)

class QueryResult(BaseModel):
    status: Literal["ready", "clarify", "out_of_scope"] = "clarify"
    original_query: str
    normalized_query: str
    rewritten_query: str = ""
    categories: list[str] = Field(default_factory=list)
    brands: list[str] = Field(default_factory=list)
    excluded_categories: list[str] = Field(default_factory=list)
    excluded_brands: list[str] = Field(default_factory=list)
    price_min: float | None = None
    price_max: float | None = None
    attributes: dict[str, str | bool | float] = Field(default_factory=dict)
    excluded_attributes: dict[str, list[str]] = Field(default_factory=dict)
    keywords: list[str] = Field(default_factory=list)
    corrections: list[dict[str, str]] = Field(default_factory=list)
    needs_clarification: bool = True
    message: str = ""
    parser: str = "rules-v1"

CATEGORIES = {
    "奶瓶清洗剂": ["奶瓶清洗剂", "奶瓶清洁剂", "洗奶瓶液", "奶瓶洗涤剂", "洗奶瓶的", "清洗奶瓶的", "洗奶瓶"],
    "奶瓶刷": ["奶瓶刷", "奶嘴刷", "刷奶瓶的"],
    "奶粉": ["奶粉", "配方奶", "配方乳粉"],
    "奶瓶": ["奶瓶", "喂奶瓶"],
    "纸尿裤": ["纸尿裤", "尿不湿", "尿布"],
    "拉拉裤": ["拉拉裤", "成长裤", "学步裤"],
    "婴儿湿巾": ["婴儿湿巾", "宝宝湿巾", "湿纸巾", "湿巾"],
    "儿童餐具": ["儿童餐具", "宝宝餐具", "辅食碗", "辅食勺", "宝宝碗", "餐具"],
    "辅食奶锅": ["辅食奶锅", "辅食锅", "奶锅"],
    "儿童水杯": ["儿童水杯", "宝宝水杯", "吸管杯", "学饮杯", "保温杯", "水杯"],
}
BRANDS = {
    "爱他美": ["爱他美", "aptamil"], "诺优能": ["诺优能", "nutrilon"],
    "美素佳儿": ["美素佳儿", "friso"], "飞鹤": ["飞鹤"], "伊利": ["伊利"],
    "贝亲": ["贝亲", "pigeon"], "飞利浦新安怡": ["飞利浦新安怡", "新安怡", "avent"],
    "布朗博士": ["布朗博士", "dr brown", "dr. brown"], "NUK": ["nuk"],
    "babycare": ["babycare", "baby care"], "帮宝适": ["帮宝适", "pampers"],
    "花王": ["花王", "merries"], "大王": ["大王", "goon"],
    "尤妮佳": ["尤妮佳", "moony"], "好奇": ["好奇", "huggies"],
    "全棉时代": ["全棉时代", "purcotton"], "爱仕达": ["爱仕达"],
    "九阳": ["九阳", "joyoung"], "苏泊尔": ["苏泊尔", "supor"],
    "膳魔师": ["膳魔师", "thermos"],
}
MATERIALS = {"316L不锈钢": ["316l不锈钢", "316l"], "304不锈钢": ["304不锈钢"],
             "不锈钢": ["不锈钢"], "PPSU": ["ppsu"], "PP": ["pp"],
             "玻璃": ["玻璃"], "硅胶": ["硅胶"], "Tritan": ["tritan"]}
TYPOS = {"奶平": "奶瓶", "奶甁": "奶瓶", "奶份": "奶粉", "贝清": "贝亲",
         "爱它美": "爱他美", "纸尿酷": "纸尿裤", "拉拉酷": "拉拉裤", "清冼剂": "清洗剂"}
OFF_TOPIC = "请问你想查找什么母婴商品？我是电商商品推荐小助手，暂时无法回答不相关的问题，可以帮你查找奶粉、奶瓶、清洗剂、纸尿裤等商品。"

def normalize(query):
    text = unicodedata.normalize("NFKC", query).lower()
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = re.sub(r"[^\w\s\u4e00-\u9fff.,，。!?！？:：;；、/￥¥~～—–%+\-]", " ", text)
    corrections = []
    for wrong, right in TYPOS.items():
        if wrong in text:
            text = text.replace(wrong, right)
            corrections.append({"from": wrong, "to": right})
    return re.sub(r"\s+", " ", text).strip(), corrections

def negated(text, start):
    prefix = re.split(r"[,，。;；!?！？]|但是|但|不过", text[:start])[-1]
    markers = list(re.finditer(r"不要|不想要|不考虑|不买|排除|不能用|不含|只要|想要|需要|换成|改成|而是|要|非", prefix))
    return bool(markers and markers[-1][0] in {"不要", "不想要", "不考虑", "不买", "排除", "不能用", "不含", "非"})

def category_negated(text, start):
    if not negated(text, start):
        return False
    prefix = re.split(r"[,，。;；!?！？]", text[:start])[-1]
    tail = re.split(r"不要|不想要|不考虑|不买|排除|不能用|不含|非", prefix)[-1]
    # In 不要玻璃的奶瓶 / 不要贝亲的奶瓶, exclusion modifies the material/brand.
    return not (mentions(tail, MATERIALS) or mentions(tail, BRANDS))

def mentions(text, aliases):
    candidates = []
    for canonical, values in aliases.items():
        for alias in values:
            pattern = re.escape(alias)
            if alias.isascii():
                pattern = r"(?<![a-z0-9])" + pattern + r"(?![a-z0-9])"
            candidates += [(m.start(), m.end(), canonical) for m in re.finditer(pattern, text)]
    accepted = []
    for item in sorted(candidates, key=lambda x: (-(x[1] - x[0]), x[0])):
        if not any(item[0] < b and item[1] > a for a, b, _ in accepted):
            accepted.append(item)
    return sorted(accepted)

def understand_query(query: str) -> QueryResult:
    text, corrections = normalize(query)
    result = QueryResult(original_query=query, normalized_query=text, corrections=corrections)
    for aliases, positive, negative in [
        (CATEGORIES, result.categories, result.excluded_categories),
        (BRANDS, result.brands, result.excluded_brands),
    ]:
        for start, _, canonical in mentions(text, aliases):
            excluded = category_negated(text, start) if aliases is CATEGORIES else negated(text, start)
            target = negative if excluded else positive
            if canonical not in target:
                target.append(canonical)
    shopping = bool(re.search(r"买|推荐|找|挑|选|预算|想要|需要|有没有|多少钱", text))
    if not result.categories and not shopping:
        result.brands = [b for b in result.brands if b != "好奇"]
    issues = []
    def attribute(key, value, start):
        if negated(text, start):
            result.excluded_attributes.setdefault(key, []).append(str(value))
        elif key in result.attributes and result.attributes[key] != value:
            issues.append("存在多个规格或材质，请确认目标商品要求。")
        else:
            result.attributes[key] = value
    for start, _, material in mentions(text, MATERIALS):
        attribute("material", material, start)
    number = r"(\d+(?:\.\d+)?)"
    lows, highs = [], []
    ranges = [
        number + r"\s*(?:元|块)?\s*(?:到|至|[-~～—–])\s*" + number + r"\s*(?:元|块)",
        r"(?:预算|价格|价位)\s*(?:是|在|为|:|：)?\s*" + number + r"\s*(?:到|至|[-~～—–])\s*" + number,
    ]
    range_spans = []
    for pattern in ranges:
        for m in re.finditer(pattern, text):
            lows.append(float(m[1])); highs.append(float(m[2]))
            range_spans.append(m.span())
    for patterns, target in [
        ([r"(?:不超过|不高于|最多|低于|小于|上限)\s*[￥¥]?\s*" + number + r"\s*(?:元|块)",
          number + r"\s*(?:元|块)\s*(?:以下|以内|之内)",
          r"预算\s*(?:是|为|:|：)?\s*[￥¥]?\s*" + number + r"(?![\d.])"], highs),
        ([r"(?:至少|不低于|高于|大于|最低)\s*[￥¥]?\s*" + number + r"\s*(?:元|块)",
          number + r"\s*(?:元|块)\s*(?:以上|起)"], lows),
    ]:
        for pattern in patterns:
            for m in re.finditer(pattern, text):
                if pattern.startswith("预算") and re.match(r"\s*(?:元|块)?\s*(?:以上|起)", text[m.end():]):
                    continue
                if not any(m.start() < end and m.end() > start for start, end in range_spans):
                    target.append(float(m[1]))
    result.price_min = max(lows) if lows else None
    result.price_max = min(highs) if highs else None
    if lows and highs and result.price_min > result.price_max:
        issues.append("预算上下限冲突，请确认价格范围。")
    for pattern, key, unit in [
        (r"(\d+(?:\.\d+)?)\s*(?:ml|毫升)", "capacity_ml", 1),
        (r"(\d+(?:\.\d+)?)\s*(?:g|克)", "net_weight_g", 1),
        (r"(\d+(?:\.\d+)?)\s*(?:cm|厘米)", "size_cm", 1),
        (r"(\d+)\s*(?:个月|月龄)", "age_months", 1),
        (r"(\d+(?:\.\d+)?)\s*岁", "age_months", 12),
        (r"([1-4])\s*段", "stage", 1),
    ]:
        for m in re.finditer(pattern, text):
            attribute(key, float(m[1]) * unit, m.start())
    if "奶瓶清洗剂" in result.categories:
        if "capacity_ml" in result.attributes:
            result.attributes["volume_ml"] = result.attributes.pop("capacity_ml")
        if "capacity_ml" in result.excluded_attributes:
            result.excluded_attributes["volume_ml"] = result.excluded_attributes.pop("capacity_ml")
    if any(c in result.categories for c in ["纸尿裤", "拉拉裤"]):
        for m in re.finditer(r"(?<![a-z0-9])(xxl|xl|nb|s|m|l)(?![a-z0-9])(?:码)?", text):
            attribute("size", m[1].upper(), m.start())
    if "辅食奶锅" in result.categories:
        if re.search(r"无涂层|没有涂层|不带涂层|不要涂层|不要有涂层", text):
            result.attributes["coating"] = False
        elif re.search(r"有涂层|带涂层", text):
            result.attributes["coating"] = True
    if re.search(r"或者|还是|二选一", text):
        issues.append("需求中包含备选条件，请确认优先选项。")
    if re.search(r"(?:元|块)左右|预算\s*\d+(?:\.\d+)?左右", text):
        issues.append("预算为近似值，请确认可接受的价格上下限。")
    for key, value in result.attributes.items():
        if str(value) in result.excluded_attributes.get(key, []):
            issues.append("商品属性同时被要求和排除，请确认。")
    if set(result.categories) & set(result.excluded_categories) or set(result.brands) & set(result.excluded_brands):
        issues.append("商品或品牌同时被要求和排除，请确认。")
    if len(result.categories) > 1:
        issues.append("你提到了多个品类，请先选择一个品类，或分别查询。")
    # Do not turn comparison/range qualifiers into exact attribute filters.
    if re.search(r"(?:至少|最多|超过|低于|大于|小于|以上|以下|左右|到|至|[-~～])\s*\d*\s*(?:ml|毫升|克|cm|厘米|岁|个月)|\d+\s*(?:ml|毫升|克|cm|厘米|岁|个月)\s*(?:以上|以下|左右)", text):
        issues.append("年龄或规格包含范围描述，请确认具体要求；当前提取值不能直接作为精确过滤条件。")
    if not result.categories:
        if result.brands or result.excluded_categories or shopping or re.search(r"宝宝|婴儿|母婴|孩子", text):
            result.message = "请补充要找的商品品类，例如奶粉、奶瓶、奶瓶清洗剂或纸尿裤。"
        else:
            result.status = "out_of_scope"
            result.message = OFF_TOPIC
        return result
    result.keywords = list(dict.fromkeys(result.categories + result.brands + [str(v) for v in result.attributes.values()]))
    parts = result.categories + result.brands + [f"{k}={v}" for k, v in result.attributes.items()]
    if result.price_min is not None:
        parts.append(f"最低{result.price_min:g}元")
    if result.price_max is not None:
        parts.append(f"最高{result.price_max:g}元")
    parts += [f"排除品牌:{b}" for b in result.excluded_brands]
    parts += [f"排除品类:{c}" for c in result.excluded_categories]
    parts += [f"排除{k}:{','.join(v)}" for k, v in result.excluded_attributes.items()]
    result.rewritten_query = " ".join(parts)
    if issues:
        result.message = " ".join(dict.fromkeys(issues))
    else:
        result.status = "ready"
        result.needs_clarification = False
        result.message = "已提取商品需求，可交给后续召回模块。"
    return result

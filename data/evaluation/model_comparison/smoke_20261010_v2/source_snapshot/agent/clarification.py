"""Actionable questions restricted to the supported catalog."""
from agent.query_understanding import CATEGORIES

def clarification(intent):
    if intent.category is None:
        return {'reason':'category','question':'你想买哪类母婴商品？例如奶瓶、纸尿裤、辅食奶锅或儿童水杯。',
                'options':list(CATEGORIES)}
    message=intent.message
    if '预算' in message or '价格' in message:
        return {'reason':'budget','question':message+' 请明确可接受的价格范围，例如“50到100元”。','options':[]}
    if '规格' in message or '年龄' in message:
        return {'reason':'unsupported','question':'当前无法可靠筛选精确容量、尺寸或适龄要求。请说明要调整哪些要求；如愿意不按这些要求筛选，可回答“本次不限制容量、尺寸和年龄”。','options':['本次不限制容量、尺寸和年龄']}
    return {'reason':'conflict','question':message or '请明确你希望保留的条件。','options':[]}

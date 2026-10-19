"""Canonical categories and material constraints for the real image catalog."""
from agent.image_catalog import normalized

CATEGORIES = {
    '奶瓶': {'奶瓶', '婴儿奶瓶', 'baby bottle', 'bottle'},
    '炒锅': {'炒锅', '中式炒锅', 'wok'},
    '奶锅': {'奶锅', '小奶锅', '单柄锅', '酱汁锅', '单柄汤锅', '单柄奶锅', '单柄锅/奶锅', '奶锅/单柄锅', 'saucepan'},
}

def category(value):
    key = normalized(value)
    return next((name for name, aliases in CATEGORIES.items()
                 if key in {normalized(a) for a in aliases}), '')

def material_matches(wanted, actual):
    if normalized(wanted) in {'不锈钢', 'stainlesssteel'}:
        return any(s in actual.lower() for s in ('不锈钢', 'stainless steel', '18/10', '18/8'))
    return normalized(wanted) == normalized(actual)

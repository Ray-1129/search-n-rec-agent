"""File-backed synthetic preferences; never inferred from one search."""
import json
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, model_validator

PROFILE_PATH = Path(__file__).resolve().parents[1] / 'data/user_memory/profiles.json'

class UserMemory(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    user_id: str = Field(min_length=1, max_length=64)
    preferred_price: tuple[float, float] | None = None
    preferred_material: list[str] = Field(default_factory=list)
    recent_categories: list[str] = Field(default_factory=list)
    source: str = 'synthetic-file'
    is_synthetic: bool = True

    @model_validator(mode='after')
    def valid(self):
        if self.preferred_price and not (0 <= self.preferred_price[0] <= self.preferred_price[1]):
            raise ValueError('Invalid preferred price interval')
        if any(not x.strip() for x in self.preferred_material+self.recent_categories):
            raise ValueError('Blank preference')
        return self

def load_memories(path=None):
    values = json.loads(Path(path or PROFILE_PATH).read_text(encoding='utf-8'))
    profiles = [UserMemory.model_validate(v) for v in values]
    if len({p.user_id for p in profiles}) != len(profiles):
        raise ValueError('Duplicate user profile')
    return {p.user_id:p.model_dump(mode='json') for p in profiles}


def account_memory(user_id, store=None):
    """Explicit profile wins; user-authored memories supply optional soft preferences.

    Text memories never become instructions or hard constraints on today's query.
    No automatic memory is inferred from a one-off search.
    """
    from agent.accounts import get_store
    from agent.query_understanding import understand_query
    store = store or get_store()
    profile = store.profile(user_id)
    memories = store.memories(user_id)
    profile['long_term_memory'] = memories
    for item in memories:
        parsed = understand_query(item['content'])
        if not profile['preferred_price'] and parsed.price_max is not None:
            lo, hi = parsed.price_min or 0, parsed.price_max
            if 0 <= lo <= hi:
                profile['preferred_price'] = [lo, hi]
        if not profile['preferred_material'] and parsed.attributes.get('material'):
            profile['preferred_material'] = [parsed.attributes['material']]
        if not profile['recent_categories'] and parsed.categories:
            profile['recent_categories'] = list(parsed.categories)
    return profile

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

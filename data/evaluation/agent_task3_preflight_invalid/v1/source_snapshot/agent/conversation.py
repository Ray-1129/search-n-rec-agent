"""Bounded request-local clarification sessions, separate from user profiles."""
from dataclasses import dataclass,field
import re
from time import monotonic
from uuid import uuid4
from agent.query_understanding import CATEGORIES, MATERIALS, understand_query

TTL_SECONDS=1800
MAX_ROUNDS=5
MAX_SESSIONS=512

@dataclass
class Conversation:
    query: str
    mode: str
    user_id: str | None
    top_k: int
    llm_model: str='default'
    model_signature: tuple=()
    conversation_id: str=field(default_factory=lambda:uuid4().hex)
    history: list=field(default_factory=list)
    reason: str=''
    rounds: int=0
    updated: float=field(default_factory=monotonic)
    session_id: str | None = None
    support: bool = False
    transient_only: bool = False

class ConversationStore:
    def __init__(self):self.sessions={}
    def prune(self):
        now=monotonic()
        self.sessions={k:v for k,v in self.sessions.items() if now-v.updated<TTL_SECONDS}
    def add(self,session):
        self.prune()
        if len(self.sessions)>=MAX_SESSIONS:raise OverflowError('Too many sessions')
        self.sessions[session.conversation_id]=session
    def get(self,key):
        self.prune()
        if key not in self.sessions:raise KeyError(key)
        return self.sessions[key]

def merge_reply(session,reply):
    """Rules only replace explicit fields; unrelated replies remain unrelated."""
    old=session.query
    parsed=understand_query(reply)
    # A standalone unrelated question or explicit unsupported shopping category
    # must not inherit the old category and accidentally become searchable.
    if re.search(r'电脑|笔记本|手机|数码|服装|口红|天气|股票|写诗|新闻|今天是什么',reply):
        return reply
    if parsed.categories and (session.reason=='category' or re.search(r'改成|换成|只要|选择|选',reply)):
        for alias in sorted({a for v in CATEGORIES.values() for a in v},key=len,reverse=True):
            old=old.replace(alias,'')
        old=re.sub(r'或者|还是|二选一','',old)
    correcting=bool(re.search(r'改为|改成|换成|改到',reply))
    if (session.reason=='budget' or re.search(r'(?:预算|价格|价位).*(?:改|换)|(?:改|换).*(?:预算|价格|价位)',reply)) and (parsed.price_min is not None or parsed.price_max is not None):
        old=re.sub(r'(?:预算|价格|价位|不超过|不高于|最多|低于|小于|至少|不低于|高于|大于|最低|上限)?\s*[￥¥]?\d+(?:\.\d+)?\s*(?:元|块)?(?:到|至|[-~～])\s*\d+(?:\.\d+)?\s*(?:元|块)?|(?:预算|价格|价位|不超过|不高于|最多|低于|小于|至少|不低于|高于|大于|最低|上限)?\s*[￥¥]?\d+(?:\.\d+)?\s*(?:元|块)(?:以内|以下|以上|之内|左右|起)?','',old)
    if correcting and re.search(r'涂层',reply):
        old=re.sub(r'(?:无|没有|不带|不要有|不要|有|带)涂层','',old)
    if correcting and any(a.casefold() in reply.casefold() for v in MATERIALS.values() for a in v):
        terms='|'.join(re.escape(a) for a in sorted({a for v in MATERIALS.values() for a in v},key=len,reverse=True))
        old=re.sub(r'(?:不要|不想要|不考虑|排除|非)?(?:'+terms+')','',old,flags=re.I)
    if reply.strip()=='本次不限制容量、尺寸和年龄':
        old=re.sub(r'\d+(?:\.\d+)?\s*(?:ml|毫升|cm|厘米|岁|个月|克)(?:以上|以下|左右)?','',old,flags=re.I)
        # Keep the explicit consent in history; not a new retrieval constraint.
        reply=''
    merged=(old+' '+reply).strip()
    if len(merged)>2000:raise ValueError('Conversation query too long')
    return merged

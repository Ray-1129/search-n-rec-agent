"""Deterministic candidate routing and bounded retrieval expansion."""
from agent.query_enhancement import ALIASES
MIN_CANDIDATES=5
MAX_RETRIES=2

def decide_route(intent_status,qualified,retries,has_strategy=True):
    if intent_status!='ready':return 'stop','intent_not_ready'
    if qualified>=MIN_CANDIDATES:return 'rerank','enough_candidates'
    if retries<MAX_RETRIES and has_strategy:return 'retry_search','insufficient_candidates'
    return ('rerank' if qualified else 'finish_empty'),('retry_limit' if retries>=MAX_RETRIES else 'strategies_exhausted')

def retry_tasks(intent,original,existing,method,attempted,stage):
    if stage==1:
        aliases=ALIASES[intent.category]
        texts=list(aliases)
        prefixes=list(intent.brands)+([intent.material] if intent.material else [])
        texts += [prefix+' '+alias for prefix in prefixes for alias in aliases]
        depth=150
    elif stage==2:
        texts=[original]+list(existing)
        depth=300
    else:return []
    unique=list(dict.fromkeys(t.strip() for t in texts if t.strip()))
    return [{'query':t,'method':method,'depth':depth} for t in unique if (t,method,depth) not in attempted][:5]

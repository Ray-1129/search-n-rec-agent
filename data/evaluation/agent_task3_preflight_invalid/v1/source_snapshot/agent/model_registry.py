"""Allowlisted agent model configurations; credentials stay server-side."""
from retrieval.config import load_config, ConfigError
from retrieval.llm import LLMRecall, LLMUnavailable
from agent.qwen import QwenPlusClient

QWEN_URL='https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'

def model_client(selection='default'):
    if selection=='default':return LLMRecall()
    if selection!='qwen_plus':raise ValueError('Unknown agent model')
    try:config=load_config()
    except ConfigError:raise LLMUnavailable('千问配置文件无效，请检查本地配置。') from None
    client=QwenPlusClient(endpoint=config.get('QWEN_LLM_URL',QWEN_URL),
        model=config.get('QWEN_LLM_MODEL','qwen-plus'),api_key=config.get('QWEN_LLM_API_KEY',''))
    return client

def model_info(selection,client):
    configured=True
    try:client.check_configuration()
    except LLMUnavailable:configured=False
    # Require credentials for the Qwen service, unlike optional local compatible servers.
    if selection=='qwen_plus' and not client.api_key.strip():configured=False
    return {'id':selection,'label':'千问 Plus' if selection=='qwen_plus' else '当前默认模型',
        'provider':'aliyun-bailian' if selection=='qwen_plus' else client.provider,
        'model_id':client.model,'configured':configured,'live_verified':False,
        'message':'本地配置齐全，实际API访问尚未验证。' if configured else '未配置或配置无效，请在服务器本地补充API Key与配置。'}

def available_models():
    return [model_info(s,model_client(s)) for s in ('default','qwen_plus')]

def require_model(selection,client):
    if selection=='qwen_plus' and not client.api_key.strip():
        raise LLMUnavailable('千问 Plus 尚未配置 API Key，请在 .env.local 设置 QWEN_LLM_API_KEY；不会自动切换到其他模型。')
    client.check_configuration()

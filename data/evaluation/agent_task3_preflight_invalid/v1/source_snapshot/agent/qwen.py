"""Qwen Plus through Alibaba Cloud's Chat Completions interface."""
from retrieval.llm import LLMRecall, LLMUnavailable

class QwenPlusClient(LLMRecall):
    def __init__(self,endpoint,model='qwen-plus',api_key='',transport=None):
        super().__init__(provider='compatible',endpoint=endpoint,model=model,api_key=api_key,transport=transport)
        self.request_options={'enable_thinking':False}

    def check_configuration(self):
        super().check_configuration()
        if not self.api_key.strip():
            raise LLMUnavailable('QWEN_LLM_API_KEY is not configured.')

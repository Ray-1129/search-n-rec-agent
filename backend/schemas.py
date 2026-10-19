"""Shared public response contract; preserve legacy execution metadata."""
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class AgentResponse(BaseModel):
    model_config = ConfigDict(extra='allow')
    status: str
    results: list[dict[str, Any]] = Field(default_factory=list)
    answer: str = ''
    message: str = ''


ERROR_RESPONSES = {
    401: {'description': '未登录或登录已过期'},
    403: {'description': 'CSRF、权限或安全检查未通过'},
    404: {'description': '商品、任务或当前用户的会话不存在'},
    409: {'description': '并发处理、配置冲突或对话轮数已达上限'},
    410: {'description': '会话已过期'},
    413: {'description': 'JSON请求体超过64 KiB'},
    415: {'description': '写入请求必须使用application/json'},
    502: {'description': '模型输出或引用校验失败'},
    503: {'description': '模型、安全检查、存储或索引暂不可用'},
}

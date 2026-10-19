"""Request-local agent state; no persistent memory or autonomous planning."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from agent.query_enhancement import Intent
from tools.agent_tools import ToolError, ProductRecord
from agent.planner import TaskPlan, StepRecord, ValidationReport

class ToolCall(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: Literal['success', 'failed']
    latency_ms: float = Field(ge=0)
    result_count: int | None = Field(default=None, ge=0)
    error_code: str | None = None

class AgentState(BaseModel):
    model_config = ConfigDict(extra='forbid', validate_assignment=True, allow_inf_nan=False)
    query: str = Field(min_length=1, max_length=2000, strict=True)
    user_id: str | None = Field(default=None, min_length=1, max_length=64, strict=True)
    intent: Intent | None = None
    rewritten_queries: list[str] = Field(default_factory=list)
    user_profile: dict[str, Any] = Field(default_factory=dict)
    candidates: list[ProductRecord] = Field(default_factory=list)
    filtered_candidates: list[ProductRecord] = Field(default_factory=list)
    results: list[ProductRecord] = Field(default_factory=list)
    tool_history: list[ToolCall] = Field(default_factory=list)
    retry_count: int = Field(default=0, ge=0, le=2, strict=True)
    status: Literal['initialized', 'running', 'completed', 'clarify', 'out_of_scope', 'failed', 'blocked'] = 'initialized'
    warnings: list[str] = Field(default_factory=list)
    error: ToolError | None = None
    plan: TaskPlan | None = None
    step_history: list[StepRecord] = Field(default_factory=list)
    validation_report: ValidationReport | None = None
    routing_history: list[dict[str, Any]] = Field(default_factory=list)
    search_rounds: list[dict[str, Any]] = Field(default_factory=list)
    quality_history: list[dict[str, Any]] = Field(default_factory=list)
    safety: dict[str, Any] = Field(default_factory=dict)
    answer: str = ''
    ranking_history: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator('query', 'user_id')
    @classmethod
    def nonblank(cls, value):
        if value is not None and not value.strip():
            raise ValueError('Blank text')
        return value.strip() if value is not None else None

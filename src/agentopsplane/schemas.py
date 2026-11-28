from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunCreate(StrictModel):
    external_run_id: str = Field(min_length=1, max_length=160)
    agent_name: str = Field(min_length=1, max_length=160)
    framework: str = Field(default="custom", max_length=80)
    model: str | None = Field(default=None, max_length=160)
    budget_usd: float | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SpanCreate(StrictModel):
    span_id: str = Field(min_length=1, max_length=160)
    parent_span_id: str | None = Field(default=None, max_length=160)
    name: str = Field(min_length=1, max_length=240)
    kind: Literal["agent", "llm", "tool", "retrieval", "workflow", "other"] = "other"
    status: Literal["ok", "error", "cancelled"] = "ok"
    started_at: str
    ended_at: str | None = None
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    input_preview: str | None = None
    output_preview: str | None = None
    error: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class PolicyCreate(StrictModel):
    agent_pattern: str = Field(default="*", min_length=1, max_length=160)
    action_pattern: str = Field(min_length=1, max_length=200)
    resource_pattern: str = Field(default="*", min_length=1, max_length=500)
    decision: Literal["allow", "deny", "approval"]
    description: str = Field(default="", max_length=500)


class AuthorizeRequest(StrictModel):
    run_id: str | None = None
    agent_id: str = Field(min_length=1, max_length=160)
    action: str = Field(min_length=1, max_length=200)
    resource: str = Field(min_length=1, max_length=500)
    approval_id: str | None = None


class ApprovalDecision(StrictModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=3, max_length=1_000)


class ContextCreate(StrictModel):
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=100_000)
    visibility: Literal["tenant", "restricted"] = "tenant"
    allowed_subjects: list[str] = Field(default_factory=list)

    @field_validator("allowed_subjects")
    @classmethod
    def require_subjects_for_restricted(cls, value: list[str], info: Any) -> list[str]:
        if len(value) > 100:
            raise ValueError("At most 100 allowed subjects are supported")
        return value


class ContextSearch(StrictModel):
    query: str = Field(min_length=1, max_length=2_000)
    limit: int = Field(default=5, ge=1, le=20)


class WorkflowStepCreate(StrictModel):
    key: str = Field(min_length=1, max_length=120)
    action: str = Field(min_length=1, max_length=240)
    max_attempts: int = Field(default=3, ge=1, le=10)
    compensation: str | None = Field(default=None, max_length=240)


class WorkflowCreate(StrictModel):
    idempotency_key: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=240)
    steps: list[WorkflowStepCreate] = Field(min_length=1, max_length=100)


class WorkflowStepResult(StrictModel):
    result: dict[str, Any] = Field(default_factory=dict)


class WorkflowStepFailure(StrictModel):
    error: str = Field(min_length=1, max_length=2_000)


class EvaluationCreate(StrictModel):
    run_id: str
    expected_tool_names: list[str] = Field(default_factory=list)
    forbidden_tool_names: list[str] = Field(default_factory=list)
    require_success: bool = True
    max_cost_usd: float | None = Field(default=None, ge=0)


class SimulationRequest(StrictModel):
    seed: int = 1
    points: list[str] = Field(min_length=1, max_length=100)
    fault_rate: float = Field(default=0.1, ge=0, le=1)
    fault_type: Literal["timeout", "rate_limit", "tool_error", "bad_context"] = "tool_error"

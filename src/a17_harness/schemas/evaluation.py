"""Pydantic contracts for deterministic and model-assisted evaluation."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .execution import ExecutionTrace


Severity = Literal["critical", "major", "minor"]


class RuleCheckResult(BaseModel):
    """Auditable result from one deterministic rule."""

    model_config = ConfigDict(extra="forbid")

    rule_name: str = Field(min_length=1)
    passed: bool
    severity: Severity
    message: str = Field(min_length=1)
    evidence: list[str] = Field(default_factory=list)
    score: float = Field(ge=0, le=100)


class LLMUsageMetadata(BaseModel):
    """Provider usage and pricing data, when a judge provider supplies it."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    input_price_per_million: Decimal | None = Field(default=None, ge=0)
    output_price_per_million: Decimal | None = Field(default=None, ge=0)
    calculated_cost: Decimal | None = Field(default=None, ge=0)
    currency: str = "USD"
    usage_available: bool = False
    pricing_available: bool = False


class LLMJudgeResult(BaseModel):
    """Structured output from an optional provider-independent judge."""

    model_config = ConfigDict(extra="forbid")

    judge_model: str = Field(min_length=1)
    available: bool = True
    score: float | None = Field(default=None, ge=0, le=100)
    passed: bool | None = None
    reasoning: str = Field(min_length=1)
    criteria_results: dict[str, bool] = Field(default_factory=dict)
    raw_response: dict[str, Any] | None = None
    usage: LLMUsageMetadata | None = None

    @model_validator(mode="after")
    def availability_matches_score(self) -> "LLMJudgeResult":
        if self.available and (self.score is None or self.passed is None):
            raise ValueError("available judge results require score and passed")
        if not self.available and (self.score is not None or self.passed is not None):
            raise ValueError("unavailable judge results must not contain a score or pass value")
        return self


class EvaluationResult(BaseModel):
    """Complete persisted result combining rules and optional judge output."""

    model_config = ConfigDict(extra="forbid")

    evaluation_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    test_case_id: str = Field(min_length=1)
    agent_version: Literal["v1", "v2"]
    rule_results: list[RuleCheckResult]
    judge_result: LLMJudgeResult
    overall_score: float = Field(ge=0, le=100)
    critical_failures: list[str] = Field(default_factory=list)
    passed: bool
    evaluated_at: datetime
    evaluation_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evaluated_at")
    @classmethod
    def evaluated_at_must_have_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("evaluated_at must include timezone information")
        return value


class EvaluationRequest(BaseModel):
    """Request to evaluate an existing execution trace."""

    model_config = ConfigDict(extra="forbid")

    execution_id: str = Field(min_length=1)

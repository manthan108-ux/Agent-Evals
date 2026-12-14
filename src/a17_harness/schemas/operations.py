"""Contracts for batch evaluation and repeatability analysis."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .execution import AgentVersion


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_version: AgentVersion
    test_case_ids: list[str] = Field(default_factory=list)

    @field_validator("test_case_ids")
    @classmethod
    def ids_must_be_unique(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("test_case_ids must be unique")
        return value


class BatchScenarioResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: str
    execution_id: str | None = None
    evaluation_id: str | None = None
    outcome: Literal["passed", "failed", "execution_error", "evaluation_error"]
    passed: bool | None = None
    score: float | None = Field(default=None, ge=0, le=100)
    execution_duration_ms: float | None = Field(default=None, ge=0)
    evaluation_duration_ms: float | None = Field(default=None, ge=0)
    total_scenario_duration_ms: float = Field(ge=0)
    error: str | None = None
    cost: float | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class BatchReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: str
    agent_version: AgentVersion
    started_at: datetime
    finished_at: datetime
    duration_ms: float = Field(ge=0)
    total_scenarios: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    execution_errors: int = Field(ge=0)
    evaluation_errors: int = Field(ge=0)
    pass_rate: float = Field(ge=0, le=100)
    average_score: float | None = Field(default=None, ge=0, le=100)
    average_scenario_duration_ms: float | None = Field(default=None, ge=0)
    total_known_cost: float | None = Field(default=None, ge=0)
    evaluations_with_known_cost: int = Field(ge=0)
    evaluations_with_unavailable_cost: int = Field(ge=0)
    total_input_tokens: int | None = Field(default=None, ge=0)
    total_output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    ci_exit_code: Literal[0, 1, 2, 3]
    results: list[BatchScenarioResult] = Field(default_factory=list)


class FlakyTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: str
    agent_version: AgentVersion
    repeat_count: int = Field(default=3, ge=2, le=20)


class RepeatAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_number: int = Field(ge=1)
    execution_id: str | None = None
    evaluation_id: str | None = None
    outcome: Literal["passed", "failed", "execution_error"]
    passed: bool | None = None
    score: float | None = Field(default=None, ge=0, le=100)
    error: str | None = None
    duration_ms: float = Field(ge=0)


class FlakyTestReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_id: str
    test_case_id: str
    agent_version: AgentVersion
    repeat_count: int = Field(ge=2)
    passed_attempts: int = Field(ge=0)
    failed_attempts: int = Field(ge=0)
    execution_errors: int = Field(ge=0)
    pass_rate: float = Field(ge=0, le=100)
    score_variation: float | None = Field(default=None, ge=0)
    status: Literal["FLAKY", "CONSISTENT_PASS", "CONSISTENT_FAIL", "INCONCLUSIVE_ERROR"]
    attempts: list[RepeatAttempt] = Field(default_factory=list)
    started_at: datetime
    finished_at: datetime

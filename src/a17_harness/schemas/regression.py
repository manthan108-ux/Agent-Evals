"""Contracts for persisted agent-version regression comparisons."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .execution import AgentVersion


RegressionClassification = Literal[
    "REGRESSION",
    "IMPROVEMENT",
    "UNCHANGED_PASS",
    "UNCHANGED_FAIL",
    "SCORE_DECREASE",
    "SCORE_INCREASE",
    "NO_MATERIAL_CHANGE",
]
RegressionStatus = Literal["REGRESSION", "IMPROVEMENT", "NO_REGRESSION", "NO_COMPARISONS"]


class RegressionRequest(BaseModel):
    """Create a comparison between two persisted agent versions."""

    model_config = ConfigDict(extra="forbid")

    baseline_version: AgentVersion
    candidate_version: AgentVersion
    score_change_threshold: float = Field(default=5.0, ge=0, le=100)
    test_case_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def versions_must_differ(self) -> "RegressionRequest":
        if self.baseline_version == self.candidate_version:
            raise ValueError("baseline_version and candidate_version must be different")
        return self


class RegressionComparison(BaseModel):
    """One matched test-case comparison."""

    model_config = ConfigDict(extra="forbid")

    test_case_id: str = Field(min_length=1)
    baseline_execution_id: str = Field(min_length=1)
    candidate_execution_id: str = Field(min_length=1)
    baseline_evaluation_id: str = Field(min_length=1)
    candidate_evaluation_id: str = Field(min_length=1)
    baseline_version: AgentVersion
    candidate_version: AgentVersion
    baseline_score: float = Field(ge=0, le=100)
    candidate_score: float = Field(ge=0, le=100)
    score_delta: float
    baseline_passed: bool
    candidate_passed: bool
    classification: RegressionClassification


class RegressionResult(BaseModel):
    """A missing-data record kept separate from matched comparisons."""

    model_config = ConfigDict(extra="forbid")

    test_case_id: str = Field(min_length=1)
    classification: Literal[
        "MISSING_CANDIDATE_EVALUATION",
        "MISSING_BASELINE_EVALUATION",
        "NO_EVALUATION",
    ]
    baseline_evaluation_id: str | None = None
    candidate_evaluation_id: str | None = None


class RegressionReport(BaseModel):
    """Persisted aggregate report and its per-test-case evidence."""

    model_config = ConfigDict(extra="forbid")

    report_id: str = Field(min_length=1)
    baseline_version: AgentVersion
    candidate_version: AgentVersion
    created_at: datetime
    score_change_threshold: float = Field(ge=0, le=100)
    total_matched_comparisons: int = Field(ge=0)
    total_regressions: int = Field(ge=0)
    total_improvements: int = Field(ge=0)
    unchanged_passes: int = Field(ge=0)
    unchanged_failures: int = Field(ge=0)
    score_decreases: int = Field(ge=0)
    score_increases: int = Field(ge=0)
    no_material_changes: int = Field(ge=0)
    missing_comparisons: int = Field(ge=0)
    missing_candidate_evaluations: int = Field(ge=0)
    missing_baseline_evaluations: int = Field(ge=0)
    unmatched_test_cases: int = Field(ge=0)
    missing_execution_evaluations: int = Field(ge=0)
    excluded_records: int = Field(ge=0)
    baseline_average_score: float | None = Field(default=None, ge=0, le=100)
    candidate_average_score: float | None = Field(default=None, ge=0, le=100)
    baseline_pass_rate: float | None = Field(default=None, ge=0, le=100)
    candidate_pass_rate: float | None = Field(default=None, ge=0, le=100)
    overall_score_delta: float | None = None
    regression_status: RegressionStatus
    comparisons: list[RegressionComparison] = Field(default_factory=list)
    missing_results: list[RegressionResult] = Field(default_factory=list)
    report_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("created_at")
    @classmethod
    def created_at_must_have_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include timezone information")
        return value

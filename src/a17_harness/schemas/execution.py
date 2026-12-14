"""Pydantic contracts for running agents and recording execution traces."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .traces import TraceMessage


AgentVersion = Literal["v1", "v2"]
ExecutionStatus = Literal["succeeded", "failed"]


class AgentAction(BaseModel):
    """A structured decision made by an agent without performing a real action."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentResponse(BaseModel):
    """The stable output contract shared by both sample agents."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    actions: list[AgentAction] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty or whitespace")
        return value


class ExecutionTrace(BaseModel):
    """A durable record of one agent execution."""

    model_config = ConfigDict(extra="forbid")

    execution_id: str = Field(min_length=1)
    test_case_id: str = Field(min_length=1)
    agent_version: AgentVersion
    started_at: datetime
    finished_at: datetime
    input_messages: list[TraceMessage] = Field(min_length=1)
    agent_output: AgentResponse | None = None
    status: ExecutionStatus
    error: str | None = None
    execution_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("started_at", "finished_at")
    @classmethod
    def timestamps_must_have_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include timezone information")
        return value

    @model_validator(mode="after")
    def status_must_match_output(self) -> "ExecutionTrace":
        if self.status == "succeeded" and self.agent_output is None:
            raise ValueError("successful execution must contain agent_output")
        if self.status == "failed" and not self.error:
            raise ValueError("failed execution must contain error information")
        return self


class ScenarioRunRequest(BaseModel):
    """Request to execute one golden test case against one agent version."""

    model_config = ConfigDict(extra="forbid")

    test_case_id: str = Field(min_length=1)
    agent_version: AgentVersion


class ScenarioRunResult(BaseModel):
    """Small response returned by the run endpoint."""

    execution_id: str
    test_case_id: str
    agent_version: AgentVersion
    agent_output: AgentResponse | None
    status: ExecutionStatus
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    error: str | None = None

    @classmethod
    def from_execution(cls, execution: ExecutionTrace) -> "ScenarioRunResult":
        duration_ms = float(
            execution.execution_metadata.get(
                "duration_ms",
                (execution.finished_at - execution.started_at).total_seconds() * 1000,
            )
        )
        return cls(
            execution_id=execution.execution_id,
            test_case_id=execution.test_case_id,
            agent_version=execution.agent_version,
            agent_output=execution.agent_output,
            status=execution.status,
            started_at=execution.started_at,
            finished_at=execution.finished_at,
            duration_ms=duration_ms,
            error=execution.error,
        )

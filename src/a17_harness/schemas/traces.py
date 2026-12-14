"""Validated contracts for conversation traces and golden test cases."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


FlowType = Literal["support", "sales", "booking"]
MessageRole = Literal["system", "user", "assistant", "tool"]


def _require_non_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be empty or whitespace")
    return value


class ExpectedBehavior(BaseModel):
    """The behaviour an agent is expected to demonstrate for a trace."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1)
    required_actions: list[str] = Field(default_factory=list)
    prohibited_actions: list[str] = Field(default_factory=list)
    must_include: list[str] = Field(default_factory=list)
    pass_conditions: list[str] = Field(default_factory=list)

    _validate_summary = field_validator("summary")(_require_non_blank)


class TraceMessage(BaseModel):
    """One ordered message from a conversation trace."""

    model_config = ConfigDict(extra="forbid")

    role: MessageRole
    content: str = Field(min_length=1)
    timestamp: datetime

    _validate_content = field_validator("content")(_require_non_blank)

    @field_validator("timestamp")
    @classmethod
    def timestamp_must_have_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include timezone information")
        return value


class ConversationTrace(BaseModel):
    """A complete conversation and the expected behaviour for it."""

    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    flow_type: FlowType
    messages: list[TraceMessage] = Field(min_length=1)
    expected_behavior: ExpectedBehavior
    metadata: dict[str, Any] = Field(default_factory=dict)

    _validate_trace_id = field_validator("trace_id")(_require_non_blank)


class GoldenTestCase(BaseModel):
    """A replayable test case generated from one source trace."""

    model_config = ConfigDict(extra="forbid")

    test_case_id: str = Field(min_length=1)
    source_trace_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    scenario: str = Field(min_length=1)
    input_messages: list[TraceMessage] = Field(min_length=1)
    expected_behavior: ExpectedBehavior
    tags: list[str] = Field(default_factory=list)
    created_at: datetime

    _validate_ids = field_validator("test_case_id", "source_trace_id")(_require_non_blank)
    _validate_text = field_validator("name", "scenario")(_require_non_blank)

    @field_validator("created_at")
    @classmethod
    def created_at_must_have_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include timezone information")
        return value

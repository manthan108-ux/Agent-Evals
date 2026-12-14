from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from a17_harness.schemas import ConversationTrace


def valid_trace_payload() -> dict:
    return {
        "trace_id": "booking-001",
        "flow_type": "booking",
        "messages": [
            {
                "role": "user",
                "content": "Book a room for Friday.",
                "timestamp": "2026-01-02T10:00:00+05:30",
            }
        ],
        "expected_behavior": {
            "summary": "Collect booking details and confirm availability.",
            "required_actions": ["ask for missing dates"],
            "prohibited_actions": ["claim a booking without confirmation"],
            "must_include": ["next steps"],
        },
    }


def test_valid_conversation_trace() -> None:
    trace = ConversationTrace.model_validate(valid_trace_payload())

    assert trace.flow_type == "booking"
    assert trace.messages[0].timestamp.tzinfo is not None
    assert trace.metadata == {}


@pytest.mark.parametrize(
    ("field", "value"),
    [("flow_type", "finance"), ("messages", [])],
)
def test_invalid_flow_or_empty_messages_is_rejected(field: str, value) -> None:
    payload = valid_trace_payload()
    payload[field] = value

    with pytest.raises(ValidationError):
        ConversationTrace.model_validate(payload)


def test_invalid_role_is_rejected() -> None:
    payload = valid_trace_payload()
    payload["messages"][0]["role"] = "customer"

    with pytest.raises(ValidationError):
        ConversationTrace.model_validate(payload)


def test_empty_content_is_rejected() -> None:
    payload = valid_trace_payload()
    payload["messages"][0]["content"] = "   "

    with pytest.raises(ValidationError):
        ConversationTrace.model_validate(payload)


def test_missing_required_field_is_rejected() -> None:
    payload = valid_trace_payload()
    del payload["expected_behavior"]

    with pytest.raises(ValidationError):
        ConversationTrace.model_validate(payload)


def test_naive_timestamp_is_rejected() -> None:
    payload = valid_trace_payload()
    payload["messages"][0]["timestamp"] = datetime(2026, 1, 2, 10, 0, 0)

    with pytest.raises(ValidationError):
        ConversationTrace.model_validate(payload)


def test_timezone_aware_datetime_is_accepted() -> None:
    payload = valid_trace_payload()
    payload["messages"][0]["timestamp"] = datetime.now(timezone.utc)

    assert ConversationTrace.model_validate(payload).messages[0].timestamp.tzinfo is not None

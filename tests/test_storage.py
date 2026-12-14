import sqlite3

import pytest

from a17_harness.schemas import ConversationTrace, GoldenTestCase
from a17_harness.storage.repositories import (
    DuplicateTraceError,
    TestCaseRepository as CaseRepository,
    TraceRepository,
)

from .test_schemas import valid_trace_payload


def test_database_initialization_creates_tables(database) -> None:
    with database.connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

    assert {"traces", "messages", "test_cases"}.issubset(tables)


def test_trace_round_trip_preserves_message_order(database) -> None:
    repository = TraceRepository(database)
    trace = ConversationTrace.model_validate(
        {
            **valid_trace_payload(),
            "messages": [
                {
                    "role": "user",
                    "content": "First",
                    "timestamp": "2026-01-02T10:00:00+05:30",
                },
                {
                    "role": "assistant",
                    "content": "Second",
                    "timestamp": "2026-01-02T10:01:00+05:30",
                },
            ],
        }
    )

    repository.save(trace)
    stored = repository.get(trace.trace_id)

    assert stored is not None
    assert [message.content for message in stored.messages] == ["First", "Second"]


def test_duplicate_trace_raises_clear_error(database) -> None:
    repository = TraceRepository(database)
    trace = ConversationTrace.model_validate(valid_trace_payload())
    repository.save(trace)

    with pytest.raises(DuplicateTraceError):
        repository.save(trace)


def test_foreign_key_integrity_is_enabled(database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        with database.connection() as connection:
            connection.execute(
                """
                INSERT INTO messages(trace_id, message_index, role, content, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("missing", 0, "user", "orphan", "2026-01-02T10:00:00+00:00"),
            )


def test_golden_test_case_round_trip(database) -> None:
    trace_repository = TraceRepository(database)
    case_repository = CaseRepository(database)
    trace = ConversationTrace.model_validate(valid_trace_payload())
    trace_repository.save(trace)
    test_case = GoldenTestCase(
        test_case_id="gtc-001",
        source_trace_id=trace.trace_id,
        name="Booking trace booking-001",
        scenario="Replay the booking conversation.",
        input_messages=trace.messages,
        expected_behavior=trace.expected_behavior,
        tags=["golden", "booking"],
        created_at="2026-01-02T10:02:00+00:00",
    )

    case_repository.save(test_case)
    stored = case_repository.get(test_case.test_case_id)

    assert stored is not None
    assert stored.source_trace_id == trace.trace_id
    assert stored.input_messages[0].content == "Book a room for Friday."

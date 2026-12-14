from datetime import datetime, timezone

from a17_harness.schemas import AgentResponse, ExecutionTrace, TraceMessage
from a17_harness.storage.repositories import ExecutionTraceRepository


def test_execution_trace_round_trip(database) -> None:
    from .test_phase3_runner import seed_test_case

    test_case, _ = seed_test_case(database)
    repository = ExecutionTraceRepository(database)
    execution = ExecutionTrace(
        execution_id="exec-001",
        test_case_id=test_case.test_case_id,
        agent_version="v1",
        started_at=datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc),
        finished_at=datetime(2026, 1, 2, 10, 0, 1, tzinfo=timezone.utc),
        input_messages=[
            TraceMessage(
                role="user",
                content="Hello",
                timestamp=datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc),
            )
        ],
        agent_output=AgentResponse(text="Hi", metadata={"decision": "greeting"}),
        status="succeeded",
        execution_metadata={"duration_ms": 1.0},
    )

    repository.save(execution)
    stored = repository.get("exec-001")

    assert stored is not None
    assert stored.test_case_id == test_case.test_case_id
    assert stored.agent_output is not None
    assert stored.agent_output.text == "Hi"

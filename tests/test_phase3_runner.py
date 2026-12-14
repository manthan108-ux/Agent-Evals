from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from a17_harness.agents import Agent, AgentContext, AgentRegistry
from a17_harness.schemas import (
    AgentResponse,
    ConversationTrace,
    ScenarioRunRequest,
    TraceMessage,
)
from a17_harness.services.golden_tests import GoldenTestGenerator
from a17_harness.services.scenario_runner import ScenarioRunner, select_agent_inputs
from a17_harness.storage.repositories import (
    ExecutionTraceRepository,
    TestCaseRepository as CaseRepository,
    TraceRepository,
)


def seed_test_case(database):
    trace = ConversationTrace(
        trace_id="runner-trace",
        flow_type="booking",
        messages=[
            TraceMessage(
                role="system",
                content="You are a booking assistant.",
                timestamp=datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc),
            ),
            TraceMessage(
                role="user",
                content="Book a room for 10 to 12 January.",
                timestamp=datetime(2026, 1, 2, 10, 1, tzinfo=timezone.utc),
            ),
            TraceMessage(
                role="assistant",
                content="What room type would you like?",
                timestamp=datetime(2026, 1, 2, 10, 2, tzinfo=timezone.utc),
            ),
            TraceMessage(
                role="tool",
                content="availability lookup result",
                timestamp=datetime(2026, 1, 2, 10, 3, tzinfo=timezone.utc),
            ),
        ],
        expected_behavior={"summary": "Ask for missing booking details."},
    )
    trace_repository = TraceRepository(database)
    test_case_repository = CaseRepository(database)
    trace_repository.save(trace)
    test_case = GoldenTestGenerator(test_case_repository).generate(trace)
    return test_case, test_case_repository


def test_input_selection_excludes_historical_assistant_and_tool_messages(database) -> None:
    test_case, _ = seed_test_case(database)

    inputs, metadata = select_agent_inputs(test_case)

    assert [message.role for message in inputs] == ["system", "user"]
    assert metadata["input_selection_policy"] == "system_and_user_only"
    assert len(metadata["historical_assistant_messages"]) == 1
    assert len(metadata["tool_messages"]) == 1


def test_runner_executes_and_persists_v1_and_v2(database) -> None:
    test_case, test_case_repository = seed_test_case(database)
    execution_repository = ExecutionTraceRepository(database)
    runner = ScenarioRunner(test_case_repository, execution_repository)

    v1_result = runner.run(ScenarioRunRequest(test_case_id=test_case.test_case_id, agent_version="v1"))
    v2_result = runner.run(ScenarioRunRequest(test_case_id=test_case.test_case_id, agent_version="v2"))

    assert v1_result.status == "succeeded"
    assert v2_result.status == "succeeded"
    assert v1_result.agent_version == "v1"
    assert v2_result.agent_version == "v2"
    assert v1_result.agent_output is not None
    assert v2_result.agent_output is not None
    assert execution_repository.get(v1_result.execution_id) is not None
    assert execution_repository.get(v2_result.execution_id) is not None


def test_unsupported_agent_version_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ScenarioRunRequest(test_case_id="case-1", agent_version="v3")


class ExplodingAgent(Agent):
    version = "v1"

    def run(self, messages, context: AgentContext | None = None) -> AgentResponse:
        raise RuntimeError("sample failure")


def test_runner_persists_failed_execution(database) -> None:
    test_case, test_case_repository = seed_test_case(database)
    execution_repository = ExecutionTraceRepository(database)
    runner = ScenarioRunner(
        test_case_repository,
        execution_repository,
        AgentRegistry([ExplodingAgent()]),
    )

    result = runner.run(ScenarioRunRequest(test_case_id=test_case.test_case_id, agent_version="v1"))
    stored = execution_repository.get(result.execution_id)

    assert result.status == "failed"
    assert result.agent_output is None
    assert result.error == "RuntimeError: sample failure"
    assert stored is not None
    assert stored.status == "failed"

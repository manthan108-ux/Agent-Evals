"""Scenario execution, input selection, and execution-trace creation."""

from datetime import datetime, timezone
import logging
from time import perf_counter

from ..agents import AgentContext, AgentRegistry
from ..schemas import (
    AgentResponse,
    ExecutionTrace,
    GoldenTestCase,
    ScenarioRunRequest,
    ScenarioRunResult,
    TraceMessage,
)
from ..storage.repositories import ExecutionTraceRepository, TestCaseRepository

logger = logging.getLogger(__name__)


class TestCaseNotFoundError(Exception):
    """Raised when a requested golden test case does not exist."""


def select_agent_inputs(test_case: GoldenTestCase) -> tuple[list[TraceMessage], dict[str, object]]:
    """Select system/user inputs and preserve historical messages as metadata."""

    input_messages = [
        message for message in test_case.input_messages if message.role in ("system", "user")
    ]
    historical_assistant_messages = [
        message for message in test_case.input_messages if message.role == "assistant"
    ]
    tool_messages = [message for message in test_case.input_messages if message.role == "tool"]
    return input_messages, {
        "input_selection_policy": "system_and_user_only",
        "historical_assistant_messages": [message.model_dump(mode="json") for message in historical_assistant_messages],
        "tool_messages": [message.model_dump(mode="json") for message in tool_messages],
    }


def flow_type_from_tags(test_case: GoldenTestCase):
    for flow_type in ("support", "sales", "booking"):
        if flow_type in test_case.tags:
            return flow_type
    return None


class ScenarioRunner:
    """Run a golden test case against a selected agent and persist the trace."""

    def __init__(
        self,
        test_case_repository: TestCaseRepository,
        execution_repository: ExecutionTraceRepository,
        agent_registry: AgentRegistry | None = None,
    ) -> None:
        self.test_case_repository = test_case_repository
        self.execution_repository = execution_repository
        self.agent_registry = agent_registry or AgentRegistry()

    def run(self, request: ScenarioRunRequest) -> ScenarioRunResult:
        test_case = self.test_case_repository.get(request.test_case_id)
        if test_case is None:
            raise TestCaseNotFoundError(request.test_case_id)

        agent = self.agent_registry.get(request.agent_version)
        input_messages, selection_metadata = select_agent_inputs(test_case)
        started_at = datetime.now(timezone.utc)
        started_clock = perf_counter()

        try:
            output = agent.run(
                input_messages,
                AgentContext(
                    flow_type=flow_type_from_tags(test_case),
                    scenario=test_case.scenario,
                    metadata=selection_metadata,
                ),
            )
            status = "succeeded"
            error = None
        except Exception as exception:  # noqa: BLE001 - failures become trace data
            logger.exception(
                "Agent execution failed for test_case=%s version=%s",
                request.test_case_id,
                request.agent_version,
            )
            output = None
            status = "failed"
            error = f"{type(exception).__name__}: {exception}"

        finished_at = datetime.now(timezone.utc)
        execution = ExecutionTrace(
            execution_id=f"exec_{__import__('uuid').uuid4().hex}",
            test_case_id=test_case.test_case_id,
            agent_version=request.agent_version,
            started_at=started_at,
            finished_at=finished_at,
            input_messages=input_messages,
            agent_output=output,
            status=status,
            error=error,
            execution_metadata={
                **selection_metadata,
                "duration_ms": round((perf_counter() - started_clock) * 1000, 3),
            },
        )
        self.execution_repository.save(execution)
        return ScenarioRunResult.from_execution(execution)

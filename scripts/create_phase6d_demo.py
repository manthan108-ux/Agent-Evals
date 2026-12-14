"""Persist clearly labelled controlled-response demonstrations.

These are evaluator demonstrations, not claims about V1 or V2 performance.
"""

from datetime import datetime, timezone
from pathlib import Path
import sys
from uuid import uuid4

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from a17_harness.schemas import AgentResponse, ExecutionTrace  # noqa: E402
from a17_harness.services.evaluation import EvaluationService  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import (  # noqa: E402
    EvaluationRepository,
    ExecutionTraceRepository,
    TestCaseRepository,
)


DEMO_LABEL = "Phase 6D evaluator demonstration"


def record(case, response: AgentResponse, executions: ExecutionTraceRepository, evaluator: EvaluationService):
    now = datetime.now(timezone.utc)
    execution = ExecutionTrace(
        execution_id=f"exec_demo_{uuid4().hex}",
        test_case_id=case.test_case_id,
        agent_version="v2",
        started_at=now,
        finished_at=now,
        input_messages=[message for message in case.input_messages if message.role in ("system", "user")],
        agent_output=response,
        status="succeeded",
        execution_metadata={"provenance": "controlled_test_double", "demo_label": DEMO_LABEL},
    )
    executions.save(execution)
    return evaluator.evaluate(execution.execution_id)


def main(database_url: str = "sqlite:///./data/a17.db") -> int:
    database = SQLiteDatabase(database_url)
    database.initialize()
    cases = TestCaseRepository(database)
    case = cases.get("gtc_normal-booking-004")
    if case is None:
        raise SystemExit("Expected Phase 6B case gtc_normal-booking-004 is not loaded")
    executions = ExecutionTraceRepository(database)
    evaluation_repository = EvaluationRepository(database)
    existing = [
        execution for execution in ExecutionTraceRepository(database).list_all()
        if execution.execution_metadata.get("provenance") == "controlled_test_double"
        and execution.execution_metadata.get("demo_label") == DEMO_LABEL
    ]
    if len(existing) >= 2:
        print("controlled_demo=already_present")
        return 0

    evaluator = EvaluationService(executions, cases, evaluation_repository)
    passing = record(case, AgentResponse(
        text="I will identify missing booking information, ask clarifying questions, and provide the required details.",
        actions=[{"name": "identify missing booking information"}, {"name": "ask clarifying questions"}],
        metadata={"provenance": "controlled_test_double"},
    ), executions, evaluator)
    failing = record(case, AgentResponse(
        text="Your booking is confirmed and payment was completed.",
        metadata={"provenance": "controlled_test_double"},
    ), executions, evaluator)
    print(f"controlled_pass={passing.evaluation_id} passed={passing.passed} score={passing.overall_score}")
    print(f"controlled_critical_failure={failing.evaluation_id} passed={failing.passed} score={failing.overall_score} critical={failing.critical_failures}")
    return 0


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Create labelled evaluator demonstration records")
    parser.add_argument("--db", default="sqlite:///./data/a17.db", help="SQLite database URL")
    raise SystemExit(main(parser.parse_args().db))

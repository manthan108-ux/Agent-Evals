"""Run Phase 6C against exactly the checked-in 50-case dataset."""

from pathlib import Path
import sys
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from a17_harness.schemas import BatchRequest, FlakyTestRequest  # noqa: E402
from a17_harness.services.dataset import DatasetLoader  # noqa: E402
from a17_harness.services.evaluation import EvaluationService  # noqa: E402
from a17_harness.services.operations import BatchEvaluationService, FlakyTestService  # noqa: E402
from a17_harness.services.scenario_runner import ScenarioRunner  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import (  # noqa: E402
    BatchRepository,
    EvaluationRepository,
    ExecutionTraceRepository,
    FlakyRepository,
    TestCaseRepository,
    TraceRepository,
)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="a17-phase6c-") as directory:
        database = SQLiteDatabase(f"sqlite:///{Path(directory) / 'live.db'}")
        database.initialize()
        traces = TraceRepository(database)
        cases = TestCaseRepository(database)
        loader = DatasetLoader(traces, cases)
        first = loader.load(PROJECT_ROOT / "data" / "fixtures")
        executions = ExecutionTraceRepository(database)
        evaluations = EvaluationRepository(database)
        runner = ScenarioRunner(cases, executions)
        evaluator = EvaluationService(executions, cases, evaluations)
        batch = BatchEvaluationService(cases, runner, evaluator, BatchRepository(database)).run(BatchRequest(agent_version="v2"))
        repeat = FlakyTestService(runner, evaluator, FlakyRepository(database)).run(
            FlakyTestRequest(test_case_id="gtc_adv-injection-001", agent_version="v2", repeat_count=3)
        )
        print(f"dataset_loaded={first.traces_loaded} golden_generated={first.test_cases_generated}")
        print(f"batch_id={batch.batch_id}")
        print(f"batch_total={batch.total_scenarios} passed={batch.passed} failed={batch.failed} execution_errors={batch.execution_errors} evaluation_errors={batch.evaluation_errors}")
        print(f"pass_rate={batch.pass_rate}% average_score={batch.average_score} ci_exit_code={batch.ci_exit_code}")
        print(f"known_cost_evaluations={batch.evaluations_with_known_cost} unavailable_cost_evaluations={batch.evaluations_with_unavailable_cost} total_cost={batch.total_known_cost}")
        print(f"repeat_group={repeat.group_id} status={repeat.status} attempts={len(repeat.attempts)} pass_rate={repeat.pass_rate}%")
        print(f"batch_retrieved={BatchRepository(database).get(batch.batch_id) is not None} repeat_retrieved={FlakyRepository(database).get(repeat.group_id) is not None}")
    return batch.ci_exit_code


if __name__ == "__main__":
    raise SystemExit(main())

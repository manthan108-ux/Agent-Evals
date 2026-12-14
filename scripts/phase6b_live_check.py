"""Exercise Phase 6B on a clean temporary SQLite database."""

from pathlib import Path
import sys
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from a17_harness.schemas import EvaluationRequest, RegressionRequest, ScenarioRunRequest  # noqa: E402
from a17_harness.services.dataset import DatasetLoader  # noqa: E402
from a17_harness.services.evaluation import EvaluationService  # noqa: E402
from a17_harness.services.regression import RegressionService  # noqa: E402
from a17_harness.services.scenario_runner import ScenarioRunner  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import (  # noqa: E402
    EvaluationRepository,
    ExecutionTraceRepository,
    RegressionRepository,
    TestCaseRepository,
    TraceRepository,
)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="a17-phase6b-") as directory:
        database = SQLiteDatabase(f"sqlite:///{Path(directory) / 'live.db'}")
        database.initialize()
        traces = TraceRepository(database)
        cases = TestCaseRepository(database)
        loader = DatasetLoader(traces, cases)
        first = loader.load(PROJECT_ROOT / "data" / "fixtures")
        second = loader.load(PROJECT_ROOT / "data" / "fixtures")
        print(f"loaded={first.traces_loaded} generated={first.test_cases_generated}")
        print(f"second_run_loaded={second.traces_loaded} second_run_generated={second.test_cases_generated}")
        print(f"stored_traces={len(traces.list(100, 0))} stored_cases={len(cases.list(100, 0))}")

        executions = ExecutionTraceRepository(database)
        evaluations = EvaluationRepository(database)
        runner = ScenarioRunner(cases, executions)
        evaluator = EvaluationService(executions, cases, evaluations)
        run_ids = []
        for version in ("v1", "v2"):
            run = runner.run(ScenarioRunRequest(test_case_id="gtc_normal-booking-001", agent_version=version))
            result = evaluator.evaluate(EvaluationRequest(execution_id=run.execution_id).execution_id)
            run_ids.append(result.execution_id)
            print(f"evaluated={version} passed={result.passed} score={result.overall_score}")

        regression = RegressionService(
            evaluations,
            cases,
            executions,
            RegressionRepository(database),
        ).create(RegressionRequest(baseline_version="v1", candidate_version="v2"))
        print(f"regression_status={regression.regression_status} matched={regression.total_matched_comparisons}")
        print(f"report_id={regression.report_id} executions={len(run_ids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

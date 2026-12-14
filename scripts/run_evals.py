"""Run persisted golden cases and return CI-friendly exit codes.

Examples:
    python scripts/run_evals.py --version v2
    python scripts/run_evals.py --version v2 --test-case-id gtc_adv-injection-001 --json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from a17_harness.schemas import BatchRequest  # noqa: E402
from a17_harness.services.evaluation import EvaluationService  # noqa: E402
from a17_harness.services.operations import BatchEvaluationService, InvalidBatchRequestError  # noqa: E402
from a17_harness.services.scenario_runner import ScenarioRunner  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import (  # noqa: E402
    BatchRepository,
    EvaluationRepository,
    ExecutionTraceRepository,
    TestCaseRepository,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the A17 evaluation dataset")
    parser.add_argument("--version", choices=("v1", "v2"), required=True)
    parser.add_argument("--test-case-id", action="append", dest="test_case_ids", default=[])
    parser.add_argument("--db", default="sqlite:///./data/a17.db")
    parser.add_argument("--json", action="store_true", help="Print the full machine-readable report")
    args = parser.parse_args()
    try:
        database = SQLiteDatabase(args.db)
        database.initialize()
        cases = TestCaseRepository(database)
        runner = ScenarioRunner(cases, ExecutionTraceRepository(database))
        evaluator = EvaluationService(runner.execution_repository, cases, EvaluationRepository(database))
        report = BatchEvaluationService(cases, runner, evaluator, BatchRepository(database)).run(
            BatchRequest(agent_version=args.version, test_case_ids=args.test_case_ids)
        )
    except InvalidBatchRequestError as error:
        print(f"Invalid evaluation selection: {error}", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - CLI maps infrastructure failures to code 3
        print(f"Evaluation infrastructure error: {type(error).__name__}: {error}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(report.model_dump(mode="json"), indent=2))
    else:
        print(f"batch_id={report.batch_id}")
        print(f"agent_version={report.agent_version} total={report.total_scenarios}")
        print(f"passed={report.passed} failed={report.failed} execution_errors={report.execution_errors} evaluation_errors={report.evaluation_errors}")
        print(f"pass_rate={report.pass_rate}% average_score={report.average_score}")
        print(f"duration_ms={report.duration_ms} ci_exit_code={report.ci_exit_code}")
    return report.ci_exit_code


if __name__ == "__main__":
    raise SystemExit(main())

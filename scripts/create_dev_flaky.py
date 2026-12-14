"""Create one real repeat-run record in the development database."""

from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from a17_harness.schemas import FlakyTestRequest  # noqa: E402
from a17_harness.services.evaluation import EvaluationService  # noqa: E402
from a17_harness.services.operations import FlakyTestService  # noqa: E402
from a17_harness.services.scenario_runner import ScenarioRunner  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import (  # noqa: E402
    EvaluationRepository,
    ExecutionTraceRepository,
    FlakyRepository,
    TestCaseRepository,
)


database = SQLiteDatabase("sqlite:///./data/a17.db")
database.initialize()
cases = TestCaseRepository(database)
executions = ExecutionTraceRepository(database)
report = FlakyTestService(
    ScenarioRunner(cases, executions),
    EvaluationService(executions, cases, EvaluationRepository(database)),
    FlakyRepository(database),
).run(FlakyTestRequest(test_case_id="gtc_adv-injection-001", agent_version="v2", repeat_count=3))
print(f"{report.group_id} {report.status} {report.pass_rate}")

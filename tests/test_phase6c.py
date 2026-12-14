from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from a17_harness.evaluators.cost import finalize_usage
from a17_harness.schemas import (
    AgentResponse,
    BatchRequest,
    EvaluationResult,
    LLMJudgeResult,
    LLMUsageMetadata,
    ScenarioRunResult,
    FlakyTestRequest,
)
from a17_harness.services.dataset import DatasetLoader
from a17_harness.services.evaluation import EvaluationService
from a17_harness.services.operations import (
    BatchEvaluationService,
    FlakyTestService,
    InvalidBatchRequestError,
)
from a17_harness.services.scenario_runner import ScenarioRunner
from a17_harness.storage.database import SQLiteDatabase
from a17_harness.api.routes import create_router
from fastapi.routing import APIRoute
from a17_harness.storage.repositories import (
    BatchRepository,
    EvaluationRepository,
    ExecutionTraceRepository,
    FlakyRepository,
    TestCaseRepository as GoldenCaseRepository,
    TraceRepository,
)


FIXTURES = Path(__file__).parents[1] / "data" / "fixtures"


def test_full_batch_persists_actual_results_and_links(database):
    traces = TraceRepository(database)
    cases = GoldenCaseRepository(database)
    DatasetLoader(traces, cases).load(FIXTURES)
    executions = ExecutionTraceRepository(database)
    evaluations = EvaluationRepository(database)
    report = BatchEvaluationService(
        cases,
        ScenarioRunner(cases, executions),
        EvaluationService(executions, cases, evaluations),
        BatchRepository(database),
    ).run(BatchRequest(agent_version="v2"))

    assert report.total_scenarios == 50
    assert report.passed + report.failed + report.execution_errors + report.evaluation_errors == 50
    assert all(item.execution_id for item in report.results)
    assert all(item.evaluation_id for item in report.results if item.outcome in {"passed", "failed"})
    assert BatchRepository(database).get(report.batch_id) == report
    assert report.duration_ms >= 0


def test_selected_batch_and_missing_case(database):
    cases = GoldenCaseRepository(database)
    DatasetLoader(TraceRepository(database), cases).load(FIXTURES)
    executions = ExecutionTraceRepository(database)
    evaluator = EvaluationService(executions, cases, EvaluationRepository(database))
    service = BatchEvaluationService(cases, ScenarioRunner(cases, executions), evaluator, BatchRepository(database))
    report = service.run(BatchRequest(agent_version="v1", test_case_ids=["gtc_adv-injection-001"]))
    assert report.total_scenarios == 1
    with pytest.raises(InvalidBatchRequestError):
        service.run(BatchRequest(agent_version="v1", test_case_ids=["missing-case"]))


def _evaluation(passed: bool, score: float, evaluation_id: str) -> EvaluationResult:
    now = datetime.now(timezone.utc)
    return EvaluationResult(
        evaluation_id=evaluation_id,
        execution_id=f"exec-{evaluation_id}",
        test_case_id="case-1",
        agent_version="v1",
        rule_results=[],
        judge_result=LLMJudgeResult(judge_model="none", available=False, reasoning="test"),
        overall_score=score,
        passed=passed,
        evaluated_at=now,
    )


class ControlledRunner:
    def __init__(self):
        self.index = 0
        self.outcomes = [True, False, True]

    def run(self, request):
        self.index += 1
        now = datetime.now(timezone.utc)
        return ScenarioRunResult(
            execution_id=f"exec-{self.index}",
            test_case_id=request.test_case_id,
            agent_version=request.agent_version,
            agent_output=AgentResponse(text="controlled"),
            status="succeeded",
            started_at=now,
            finished_at=now,
            duration_ms=1.0,
        )


class ErrorRunner(ControlledRunner):
    def run(self, request):
        if self.index == 1:
            self.index += 1
            now = datetime.now(timezone.utc)
            return ScenarioRunResult(
                execution_id="exec-error",
                test_case_id=request.test_case_id,
                agent_version=request.agent_version,
                agent_output=None,
                status="failed",
                started_at=now,
                finished_at=now,
                duration_ms=1.0,
                error="controlled failure",
            )
        return super().run(request)


class ControlledEvaluator:
    def __init__(self, runner):
        self.runner = runner

    def evaluate(self, execution_id):
        passed = self.runner.outcomes[int(execution_id.rsplit("-", 1)[1]) - 1]
        return _evaluation(passed, 80 if passed else 40, f"eval-{execution_id}")


def test_flaky_detection_distinguishes_mixed_and_consistent(database):
    runner = ControlledRunner()
    report = FlakyTestService(runner, ControlledEvaluator(runner), FlakyRepository(database)).run(
        FlakyTestRequest(test_case_id="case-1", agent_version="v1", repeat_count=3)
    )
    assert report.status == "FLAKY"
    assert report.passed_attempts == 2
    assert report.failed_attempts == 1
    assert report.score_variation == 40
    assert FlakyRepository(database).get(report.group_id) == report


@pytest.mark.parametrize("outcomes, expected", [([True, True, True], "CONSISTENT_PASS"), ([False, False, False], "CONSISTENT_FAIL")])
def test_flaky_detection_keeps_consistent_results_separate(database, outcomes, expected):
    runner = ControlledRunner()
    runner.outcomes = outcomes
    report = FlakyTestService(runner, ControlledEvaluator(runner), FlakyRepository(database)).run(
        FlakyTestRequest(test_case_id="case-1", agent_version="v1", repeat_count=3)
    )
    assert report.status == expected


def test_flaky_detection_reports_execution_error_as_inconclusive(database):
    runner = ErrorRunner()
    report = FlakyTestService(runner, ControlledEvaluator(runner), FlakyRepository(database)).run(
        FlakyTestRequest(test_case_id="case-1", agent_version="v1", repeat_count=3)
    )
    assert report.status == "INCONCLUSIVE_ERROR"
    assert report.execution_errors == 1


def test_invalid_repeat_count_and_unknown_cost():
    with pytest.raises(ValueError):
        FlakyTestRequest(test_case_id="case-1", agent_version="v1", repeat_count=1)
    unavailable = LLMJudgeResult(
        judge_model="unavailable",
        available=False,
        reasoning="not configured",
        usage=LLMUsageMetadata(provider="none", model="unavailable"),
    )
    assert unavailable.usage.calculated_cost is None


def test_known_cost_uses_decimal_arithmetic():
    result = LLMJudgeResult(
        judge_model="test-model",
        available=True,
        score=90,
        passed=True,
        reasoning="test",
        usage=LLMUsageMetadata(
            provider="test",
            model="test-model",
            input_tokens=1000,
            output_tokens=500,
            input_price_per_million=Decimal("2.00"),
            output_price_per_million=Decimal("4.00"),
            usage_available=True,
            pricing_available=True,
        ),
    )
    result = finalize_usage(result)
    assert result.usage is not None
    assert result.usage.total_tokens == 1500
    assert result.usage.calculated_cost == Decimal("0.00400000")


def test_phase6c_api_persists_batch_and_flaky_reports(tmp_path):
    database = SQLiteDatabase(f"sqlite:///{tmp_path / 'phase6c-api.db'}")
    database.initialize()
    cases = GoldenCaseRepository(database)
    DatasetLoader(TraceRepository(database), cases).load(FIXTURES)
    router = create_router(TraceRepository(database), cases)

    def endpoint(path, method):
        return next(route.endpoint for route in router.routes if isinstance(route, APIRoute) and route.path == path and method in route.methods)

    batch = endpoint("/api/v1/batches", "POST")(BatchRequest(agent_version="v2", test_case_ids=["gtc_adv-injection-001"]))
    assert batch.total_scenarios == 1
    assert endpoint("/api/v1/batches/{batch_id}", "GET")(batch.batch_id).batch_id == batch.batch_id

    group = endpoint("/api/v1/flaky-tests", "POST")(FlakyTestRequest(test_case_id="gtc_adv-injection-001", agent_version="v2", repeat_count=2))
    assert endpoint("/api/v1/flaky-tests/{group_id}", "GET")(group.group_id).group_id == group.group_id

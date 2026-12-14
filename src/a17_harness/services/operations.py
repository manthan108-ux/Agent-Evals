"""Batch evaluation and repeatability services built on existing use cases."""

from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from ..schemas import (
    BatchReport,
    BatchRequest,
    BatchScenarioResult,
    FlakyTestReport,
    FlakyTestRequest,
    RepeatAttempt,
    ScenarioRunRequest,
)
from ..storage.repositories import (
    BatchRepository,
    EvaluationRepository,
    FlakyRepository,
    TestCaseRepository,
)
from .evaluation import EvaluationService, ExecutionNotFoundError
from .scenario_runner import ScenarioRunner, TestCaseNotFoundError


class InvalidBatchRequestError(ValueError):
    """Raised for a missing selected test case or invalid batch selection."""


def ci_exit_code(report: BatchReport) -> int:
    """Infrastructure errors take precedence over agent evaluation failures."""

    if report.execution_errors or report.evaluation_errors:
        return 3
    if report.failed:
        return 1
    return 0


class BatchEvaluationService:
    def __init__(
        self,
        test_case_repository: TestCaseRepository,
        runner: ScenarioRunner,
        evaluator: EvaluationService,
        repository: BatchRepository,
    ) -> None:
        self.test_case_repository = test_case_repository
        self.runner = runner
        self.evaluator = evaluator
        self.repository = repository

    def run(self, request: BatchRequest) -> BatchReport:
        started_at = datetime.now(timezone.utc)
        batch_clock = perf_counter()
        cases = self.test_case_repository.list_all()
        selected = request.test_case_ids or [case.test_case_id for case in cases]
        available = {case.test_case_id for case in cases}
        missing = [case_id for case_id in selected if case_id not in available]
        if missing:
            raise InvalidBatchRequestError(f"Test cases not found: {', '.join(missing)}")

        results: list[BatchScenarioResult] = []
        for test_case_id in selected:
            scenario_clock = perf_counter()
            try:
                run = self.runner.run(ScenarioRunRequest(test_case_id=test_case_id, agent_version=request.agent_version))
            except (TestCaseNotFoundError, ValueError) as error:
                results.append(BatchScenarioResult(
                    test_case_id=test_case_id,
                    outcome="execution_error",
                    total_scenario_duration_ms=round((perf_counter() - scenario_clock) * 1000, 3),
                    error=str(error),
                ))
                continue
            execution_duration = run.duration_ms
            if run.status == "failed":
                results.append(BatchScenarioResult(
                    test_case_id=test_case_id,
                    execution_id=run.execution_id,
                    outcome="execution_error",
                    execution_duration_ms=execution_duration,
                    total_scenario_duration_ms=round((perf_counter() - scenario_clock) * 1000, 3),
                    error=run.error,
                ))
                continue
            try:
                evaluation_clock = perf_counter()
                evaluation = self.evaluator.evaluate(run.execution_id)
                evaluation_duration = float(evaluation.evaluation_metadata.get(
                    "evaluation_duration_ms", round((perf_counter() - evaluation_clock) * 1000, 3)
                ))
                usage = evaluation.judge_result.usage
                cost = float(usage.calculated_cost) if usage and usage.calculated_cost is not None else None
                total_tokens = usage.total_tokens if usage else None
                results.append(BatchScenarioResult(
                    test_case_id=test_case_id,
                    execution_id=run.execution_id,
                    evaluation_id=evaluation.evaluation_id,
                    outcome="passed" if evaluation.passed else "failed",
                    passed=evaluation.passed,
                    score=evaluation.overall_score,
                    execution_duration_ms=execution_duration,
                    evaluation_duration_ms=evaluation_duration,
                    total_scenario_duration_ms=round((perf_counter() - scenario_clock) * 1000, 3),
                    cost=cost,
                    total_tokens=total_tokens,
                ))
            except (ExecutionNotFoundError, ValueError) as error:
                results.append(BatchScenarioResult(
                    test_case_id=test_case_id,
                    execution_id=run.execution_id,
                    outcome="evaluation_error",
                    execution_duration_ms=execution_duration,
                    total_scenario_duration_ms=round((perf_counter() - scenario_clock) * 1000, 3),
                    error=str(error),
                ))

        passed = sum(result.outcome == "passed" for result in results)
        failed = sum(result.outcome == "failed" for result in results)
        execution_errors = sum(result.outcome == "execution_error" for result in results)
        evaluation_errors = sum(result.outcome == "evaluation_error" for result in results)
        scored = [result.score for result in results if result.score is not None]
        known_costs = [result.cost for result in results if result.cost is not None]
        tokens = [result.total_tokens for result in results if result.total_tokens is not None]
        report = BatchReport(
            batch_id=f"batch_{uuid4().hex}",
            agent_version=request.agent_version,
            started_at=started_at,
            finished_at=datetime.now(timezone.utc),
            duration_ms=round((perf_counter() - batch_clock) * 1000, 3),
            total_scenarios=len(results),
            passed=passed,
            failed=failed,
            execution_errors=execution_errors,
            evaluation_errors=evaluation_errors,
            pass_rate=round(passed / len(results) * 100, 3) if results else 0.0,
            average_score=round(sum(scored) / len(scored), 3) if scored else None,
            average_scenario_duration_ms=round(sum(result.total_scenario_duration_ms for result in results) / len(results), 3) if results else None,
            total_known_cost=round(sum(known_costs), 8) if known_costs else None,
            evaluations_with_known_cost=len(known_costs),
            evaluations_with_unavailable_cost=sum(result.evaluation_id is not None and result.cost is None for result in results),
            total_tokens=sum(tokens) if tokens else None,
            ci_exit_code=0,
            results=results,
        )
        report.ci_exit_code = ci_exit_code(report)
        return self.repository.save(report)


class FlakyTestService:
    def __init__(self, runner: ScenarioRunner, evaluator: EvaluationService, repository: FlakyRepository) -> None:
        self.runner = runner
        self.evaluator = evaluator
        self.repository = repository

    def run(self, request: FlakyTestRequest) -> FlakyTestReport:
        started_at = datetime.now(timezone.utc)
        attempts: list[RepeatAttempt] = []
        for attempt_number in range(1, request.repeat_count + 1):
            clock = perf_counter()
            try:
                run = self.runner.run(ScenarioRunRequest(test_case_id=request.test_case_id, agent_version=request.agent_version))
                if run.status == "failed":
                    attempts.append(RepeatAttempt(attempt_number=attempt_number, execution_id=run.execution_id, outcome="execution_error", error=run.error, duration_ms=round((perf_counter() - clock) * 1000, 3)))
                    continue
                evaluation = self.evaluator.evaluate(run.execution_id)
                attempts.append(RepeatAttempt(attempt_number=attempt_number, execution_id=run.execution_id, evaluation_id=evaluation.evaluation_id, outcome="passed" if evaluation.passed else "failed", passed=evaluation.passed, score=evaluation.overall_score, duration_ms=round((perf_counter() - clock) * 1000, 3)))
            except Exception as error:  # noqa: BLE001 - repeat errors are report data
                attempts.append(RepeatAttempt(attempt_number=attempt_number, outcome="execution_error", error=f"{type(error).__name__}: {error}", duration_ms=round((perf_counter() - clock) * 1000, 3)))
        outcomes = [attempt.passed for attempt in attempts if attempt.passed is not None]
        scores = [attempt.score for attempt in attempts if attempt.score is not None]
        passed_count = sum(value is True for value in outcomes)
        failed_count = sum(value is False for value in outcomes)
        errors = sum(attempt.outcome == "execution_error" for attempt in attempts)
        if errors:
            status = "INCONCLUSIVE_ERROR"
        elif len(set(outcomes)) > 1:
            status = "FLAKY"
        elif passed_count == request.repeat_count:
            status = "CONSISTENT_PASS"
        else:
            status = "CONSISTENT_FAIL"
        report = FlakyTestReport(
            group_id=f"flaky_{uuid4().hex}",
            test_case_id=request.test_case_id,
            agent_version=request.agent_version,
            repeat_count=request.repeat_count,
            passed_attempts=passed_count,
            failed_attempts=failed_count,
            execution_errors=errors,
            pass_rate=round(passed_count / len(outcomes) * 100, 3) if outcomes else 0.0,
            score_variation=round(max(scores) - min(scores), 3) if scores else None,
            status=status,
            attempts=attempts,
            started_at=started_at,
            finished_at=datetime.now(timezone.utc),
        )
        return self.repository.save(report)

"""Evaluation orchestration: rules, optional judge, scoring, and persistence."""

from datetime import datetime, timezone
import logging
from time import perf_counter
from uuid import uuid4

from ..evaluators.deterministic import DeterministicEvaluator
from ..evaluators.cost import finalize_usage
from ..evaluators.judge import JudgeProvider, UnavailableJudge
from ..evaluators.scoring import ScoringPolicy
from ..schemas import EvaluationResult
from ..storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    TestCaseRepository,
)

logger = logging.getLogger(__name__)


class ExecutionNotFoundError(Exception):
    """Raised when an evaluation references no stored execution."""


class EvaluationService:
    """Coordinate independent evaluators without changing source records."""

    def __init__(
        self,
        execution_repository: ExecutionTraceRepository,
        test_case_repository: TestCaseRepository,
        evaluation_repository: EvaluationRepository,
        deterministic_evaluator: DeterministicEvaluator | None = None,
        judge: JudgeProvider | None = None,
        scoring_policy: ScoringPolicy | None = None,
    ) -> None:
        self.execution_repository = execution_repository
        self.test_case_repository = test_case_repository
        self.evaluation_repository = evaluation_repository
        self.deterministic_evaluator = deterministic_evaluator or DeterministicEvaluator()
        self.judge = judge or UnavailableJudge()
        self.scoring_policy = scoring_policy or ScoringPolicy()

    def evaluate(self, execution_id: str) -> EvaluationResult:
        existing = self.evaluation_repository.get_by_execution(execution_id)
        if existing is not None:
            return existing

        execution = self.execution_repository.get(execution_id)
        if execution is None:
            raise ExecutionNotFoundError(execution_id)
        test_case = self.test_case_repository.get(execution.test_case_id)
        if test_case is None:
            raise ExecutionNotFoundError(execution.test_case_id)

        evaluation_clock = perf_counter()
        rule_results = self.deterministic_evaluator.evaluate(test_case, execution)
        try:
            judge_result = self.judge.judge(test_case, execution, rule_results)
        except Exception as error:  # noqa: BLE001 - judge failure is non-fatal
            logger.exception("LLM judge failed for execution=%s", execution_id)
            judge_result = UnavailableJudge(f"LLM judge error: {type(error).__name__}: {error}").judge(
                test_case, execution, rule_results
            )

        judge_result = finalize_usage(judge_result)
        overall_score, critical_failures, passed = self.scoring_policy.combine(
            rule_results, judge_result
        )
        evaluation = EvaluationResult(
            evaluation_id=f"eval_{uuid4().hex}",
            execution_id=execution.execution_id,
            test_case_id=test_case.test_case_id,
            agent_version=execution.agent_version,
            rule_results=rule_results,
            judge_result=judge_result,
            overall_score=overall_score,
            critical_failures=critical_failures,
            passed=passed,
            evaluated_at=datetime.now(timezone.utc),
            evaluation_metadata={
                "deterministic_weight": self.scoring_policy.deterministic_weight,
                "judge_weight": self.scoring_policy.judge_weight,
                "pass_threshold": self.scoring_policy.pass_threshold,
                "evaluation_duration_ms": round((perf_counter() - evaluation_clock) * 1000, 3),
            },
        )
        return self.evaluation_repository.save(evaluation)

"""Deterministic regression comparison over persisted evaluation records."""

from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from ..schemas import (
    EvaluationResult,
    RegressionComparison,
    RegressionReport,
    RegressionRequest,
    RegressionResult,
)
from ..storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    RegressionRepository,
    TestCaseRepository,
)


class RegressionService:
    """Compare versions without rerunning agents or recalculating evaluations."""

    def __init__(
        self,
        evaluation_repository: EvaluationRepository,
        test_case_repository: TestCaseRepository,
        execution_repository: ExecutionTraceRepository,
        regression_repository: RegressionRepository,
    ) -> None:
        self.evaluation_repository = evaluation_repository
        self.test_case_repository = test_case_repository
        self.execution_repository = execution_repository
        self.regression_repository = regression_repository

    def create(self, request: RegressionRequest) -> RegressionReport:
        evaluations = self.evaluation_repository.list_for_versions(
            (request.baseline_version, request.candidate_version)
        )
        selected, duplicate_count = self._select_latest(evaluations)
        by_test_case = {
            (evaluation.test_case_id, evaluation.agent_version): evaluation
            for evaluation in selected
        }
        test_case_ids = {test_case.test_case_id for test_case in self.test_case_repository.list_all()}
        test_case_ids.update(evaluation.test_case_id for evaluation in selected)
        if request.test_case_ids:
            missing_requested = set(request.test_case_ids) - test_case_ids
            if missing_requested:
                raise ValueError(f"Test cases not found: {', '.join(sorted(missing_requested))}")
            test_case_ids = set(request.test_case_ids)

        comparisons: list[RegressionComparison] = []
        missing_results: list[RegressionResult] = []
        for test_case_id in sorted(test_case_ids):
            baseline = by_test_case.get((test_case_id, request.baseline_version))
            candidate = by_test_case.get((test_case_id, request.candidate_version))
            if baseline and candidate:
                comparisons.append(self._compare(baseline, candidate, request.score_change_threshold))
            elif baseline:
                missing_results.append(
                    RegressionResult(
                        test_case_id=test_case_id,
                        classification="MISSING_CANDIDATE_EVALUATION",
                        baseline_evaluation_id=baseline.evaluation_id,
                    )
                )
            elif candidate:
                missing_results.append(
                    RegressionResult(
                        test_case_id=test_case_id,
                        classification="MISSING_BASELINE_EVALUATION",
                        candidate_evaluation_id=candidate.evaluation_id,
                    )
                )
            else:
                missing_results.append(
                    RegressionResult(test_case_id=test_case_id, classification="NO_EVALUATION")
                )

        missing_candidate = sum(
            result.classification == "MISSING_CANDIDATE_EVALUATION" for result in missing_results
        )
        missing_baseline = sum(
            result.classification == "MISSING_BASELINE_EVALUATION" for result in missing_results
        )
        unmatched = sum(result.classification == "NO_EVALUATION" for result in missing_results)
        execution_ids_with_evaluations = {evaluation.execution_id for evaluation in evaluations}
        missing_execution_evaluations = sum(
            execution.agent_version in (request.baseline_version, request.candidate_version)
            and execution.execution_id not in execution_ids_with_evaluations
            for execution in self.execution_repository.list_all()
        )

        regressions = sum(item.classification == "REGRESSION" for item in comparisons)
        improvements = sum(item.classification == "IMPROVEMENT" for item in comparisons)
        unchanged_passes = sum(item.classification == "UNCHANGED_PASS" for item in comparisons)
        unchanged_failures = sum(item.classification == "UNCHANGED_FAIL" for item in comparisons)
        score_decreases = sum(item.classification == "SCORE_DECREASE" for item in comparisons)
        score_increases = sum(item.classification == "SCORE_INCREASE" for item in comparisons)
        no_material_changes = sum(item.classification == "NO_MATERIAL_CHANGE" for item in comparisons)

        baseline_scores = [item.baseline_score for item in comparisons]
        candidate_scores = [item.candidate_score for item in comparisons]
        baseline_average = self._average(baseline_scores)
        candidate_average = self._average(candidate_scores)
        baseline_pass_rate = self._pass_rate([item.baseline_passed for item in comparisons])
        candidate_pass_rate = self._pass_rate([item.candidate_passed for item in comparisons])
        report = RegressionReport(
            report_id=f"reg_{uuid4().hex}",
            baseline_version=request.baseline_version,
            candidate_version=request.candidate_version,
            created_at=datetime.now(timezone.utc),
            score_change_threshold=request.score_change_threshold,
            total_matched_comparisons=len(comparisons),
            total_regressions=regressions,
            total_improvements=improvements,
            unchanged_passes=unchanged_passes,
            unchanged_failures=unchanged_failures,
            score_decreases=score_decreases,
            score_increases=score_increases,
            no_material_changes=no_material_changes,
            missing_comparisons=len(missing_results),
            missing_candidate_evaluations=missing_candidate,
            missing_baseline_evaluations=missing_baseline,
            unmatched_test_cases=unmatched,
            missing_execution_evaluations=missing_execution_evaluations,
            excluded_records=duplicate_count + missing_execution_evaluations,
            baseline_average_score=baseline_average,
            candidate_average_score=candidate_average,
            baseline_pass_rate=baseline_pass_rate,
            candidate_pass_rate=candidate_pass_rate,
            overall_score_delta=(candidate_average - baseline_average)
            if baseline_average is not None and candidate_average is not None
            else None,
            regression_status=self._status(regressions, improvements, comparisons),
            comparisons=comparisons,
            missing_results=missing_results,
            report_metadata={
                "selection_policy": "latest evaluated_at, then latest SQLite rowid per test_case_id and version",
                "aggregate_population": "matched test cases only; missing evaluations are excluded",
                "duplicate_evaluations_excluded": duplicate_count,
            },
        )
        return self.regression_repository.save(report)

    @staticmethod
    def _select_latest(evaluations: list[EvaluationResult]) -> tuple[list[EvaluationResult], int]:
        grouped: dict[tuple[str, str], list[EvaluationResult]] = defaultdict(list)
        for evaluation in evaluations:
            grouped[(evaluation.test_case_id, evaluation.agent_version)].append(evaluation)
        selected = [items[0] for items in grouped.values()]
        duplicate_count = sum(max(0, len(items) - 1) for items in grouped.values())
        return selected, duplicate_count

    @staticmethod
    def _compare(
        baseline: EvaluationResult,
        candidate: EvaluationResult,
        threshold: float,
    ) -> RegressionComparison:
        delta = candidate.overall_score - baseline.overall_score
        if baseline.passed and not candidate.passed:
            classification = "REGRESSION"
        elif not baseline.passed and candidate.passed:
            classification = "IMPROVEMENT"
        elif not baseline.passed and not candidate.passed:
            classification = "UNCHANGED_FAIL"
        elif delta < -threshold:
            classification = "SCORE_DECREASE"
        elif delta > threshold:
            classification = "SCORE_INCREASE"
        else:
            classification = "UNCHANGED_PASS" if delta == 0 else "NO_MATERIAL_CHANGE"
        return RegressionComparison(
            test_case_id=baseline.test_case_id,
            baseline_execution_id=baseline.execution_id,
            candidate_execution_id=candidate.execution_id,
            baseline_evaluation_id=baseline.evaluation_id,
            candidate_evaluation_id=candidate.evaluation_id,
            baseline_version=baseline.agent_version,
            candidate_version=candidate.agent_version,
            baseline_score=baseline.overall_score,
            candidate_score=candidate.overall_score,
            score_delta=delta,
            baseline_passed=baseline.passed,
            candidate_passed=candidate.passed,
            classification=classification,
        )

    @staticmethod
    def _average(values: list[float]) -> float | None:
        return round(sum(values) / len(values), 3) if values else None

    @staticmethod
    def _pass_rate(values: list[bool]) -> float | None:
        return round(sum(values) / len(values) * 100, 3) if values else None

    @staticmethod
    def _status(regressions: int, improvements: int, comparisons: list[RegressionComparison]) -> str:
        if regressions:
            return "REGRESSION"
        if improvements:
            return "IMPROVEMENT"
        return "NO_REGRESSION" if comparisons else "NO_COMPARISONS"

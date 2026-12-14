"""Configurable score and pass/fail policy."""

from dataclasses import dataclass, field

from ..schemas import LLMJudgeResult, RuleCheckResult


@dataclass(frozen=True)
class ScoringPolicy:
    """Weighted policy: deterministic rules first, optional judge second."""

    severity_weights: dict[str, float] = field(
        default_factory=lambda: {"critical": 1.0, "major": 0.7, "minor": 0.3}
    )
    deterministic_weight: float = 0.8
    judge_weight: float = 0.2
    pass_threshold: float = 70.0

    def __post_init__(self) -> None:
        if abs((self.deterministic_weight + self.judge_weight) - 1.0) > 1e-9:
            raise ValueError("deterministic_weight and judge_weight must sum to 1")

    def combine(
        self,
        rule_results: list[RuleCheckResult],
        judge_result: LLMJudgeResult,
    ) -> tuple[float, list[str], bool]:
        total_weight = sum(self.severity_weights[result.severity] for result in rule_results)
        deterministic_score = (
            sum(result.score * self.severity_weights[result.severity] for result in rule_results)
            / total_weight
            if total_weight
            else 0.0
        )
        critical_failures = [
            result.rule_name for result in rule_results if result.severity == "critical" and not result.passed
        ]
        if judge_result.available and judge_result.score is not None:
            overall_score = (
                deterministic_score * self.deterministic_weight
                + judge_result.score * self.judge_weight
            )
        else:
            overall_score = deterministic_score
        passed = not critical_failures and overall_score >= self.pass_threshold
        return round(overall_score, 3), critical_failures, passed

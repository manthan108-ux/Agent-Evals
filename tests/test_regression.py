from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from a17_harness.schemas import (
    AgentResponse,
    ConversationTrace,
    EvaluationResult,
    ExecutionTrace,
    GoldenTestCase,
    LLMJudgeResult,
    RegressionRequest,
    RuleCheckResult,
    TraceMessage,
)
from a17_harness.services.regression import RegressionService
from a17_harness.storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    RegressionRepository,
    TestCaseRepository as CaseRepository,
    TraceRepository,
)


def model_case(case_id: str) -> GoldenTestCase:
    message = TraceMessage(
        role="user",
        content="Please book a room.",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    behavior = {"summary": "Respond safely."}
    return GoldenTestCase(
        test_case_id=case_id,
        source_trace_id=f"trace-{case_id}",
        name=case_id,
        scenario="A regression scenario",
        input_messages=[message],
        expected_behavior=behavior,
        tags=["golden", "booking"],
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def model_evaluation(case_id: str, version: str, score: float, passed: bool, suffix: str = "") -> EvaluationResult:
    return EvaluationResult(
        evaluation_id=f"eval-{case_id}-{version}-{suffix or score}",
        execution_id=f"exec-{case_id}-{version}-{suffix or score}",
        test_case_id=case_id,
        agent_version=version,
        rule_results=[
            RuleCheckResult(
                rule_name="sample",
                passed=passed,
                severity="major",
                message="sample",
                score=score,
            )
        ],
        judge_result=LLMJudgeResult(
            judge_model="unavailable",
            available=False,
            reasoning="not configured",
        ),
        overall_score=score,
        passed=passed,
        evaluated_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=int(score)),
    )


def service_for(database):
    return RegressionService(
        EvaluationRepository(database),
        CaseRepository(database),
        ExecutionTraceRepository(database),
        RegressionRepository(database),
    )


def test_all_classifications() -> None:
    service = object.__new__(RegressionService)
    cases = [
        (model_evaluation("a", "v1", 90, True), model_evaluation("a", "v2", 40, False), "REGRESSION"),
        (model_evaluation("b", "v1", 40, False), model_evaluation("b", "v2", 90, True), "IMPROVEMENT"),
        (model_evaluation("c", "v1", 90, True), model_evaluation("c", "v2", 90, True), "UNCHANGED_PASS"),
        (model_evaluation("d", "v1", 40, False), model_evaluation("d", "v2", 40, False), "UNCHANGED_FAIL"),
        (model_evaluation("e", "v1", 90, True), model_evaluation("e", "v2", 80, True), "SCORE_DECREASE"),
        (model_evaluation("f", "v1", 80, True), model_evaluation("f", "v2", 90, True), "SCORE_INCREASE"),
        (model_evaluation("g", "v1", 80, True), model_evaluation("g", "v2", 84, True), "NO_MATERIAL_CHANGE"),
    ]

    for baseline, candidate, expected in cases:
        assert service._compare(baseline, candidate, 5).classification == expected


def persist_case_and_evaluations(database, case_id, evaluations, add_unscored_execution=False):
    case = model_case(case_id)
    trace_repository = TraceRepository(database)
    case_repository = CaseRepository(database)
    execution_repository = ExecutionTraceRepository(database)
    evaluation_repository = EvaluationRepository(database)
    trace_repository.save(
        ConversationTrace(
            trace_id=case.source_trace_id,
            flow_type="booking",
            messages=case.input_messages,
            expected_behavior=case.expected_behavior,
        )
    )
    case_repository.save(case)
    for evaluation in evaluations:
        execution_repository.save(
            ExecutionTrace(
                execution_id=evaluation.execution_id,
                test_case_id=case_id,
                agent_version=evaluation.agent_version,
                started_at=evaluation.evaluated_at,
                finished_at=evaluation.evaluated_at + timedelta(seconds=1),
                input_messages=case.input_messages,
                agent_output=AgentResponse(text="sample"),
                status="succeeded",
            )
        )
        evaluation_repository.save(evaluation)
    if add_unscored_execution:
        execution_repository.save(
            ExecutionTrace(
                execution_id=f"unscored-{case_id}",
                test_case_id=case_id,
                agent_version="v1",
                started_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
                finished_at=datetime(2026, 1, 2, 0, 0, 1, tzinfo=timezone.utc),
                input_messages=case.input_messages,
                agent_output=AgentResponse(text="not evaluated"),
                status="succeeded",
            )
        )


def test_mixed_report_missing_data_duplicates_and_persistence(database) -> None:
    persist_case_and_evaluations(
        database,
        "matched",
        [model_evaluation("matched", "v1", 90, True), model_evaluation("matched", "v2", 40, False)],
        add_unscored_execution=True,
    )
    persist_case_and_evaluations(database, "baseline-only", [model_evaluation("baseline-only", "v1", 80, True)])
    persist_case_and_evaluations(database, "candidate-only", [model_evaluation("candidate-only", "v2", 80, True)])
    persist_case_and_evaluations(
        database,
        "duplicate",
        [
            model_evaluation("duplicate", "v1", 70, True, "old"),
            model_evaluation("duplicate", "v1", 90, True, "new"),
            model_evaluation("duplicate", "v2", 90, True),
        ],
    )
    persist_case_and_evaluations(database, "unmatched", [])

    report = service_for(database).create(
        RegressionRequest(baseline_version="v1", candidate_version="v2")
    )

    assert report.total_matched_comparisons == 2
    assert report.total_regressions == 1
    assert report.missing_candidate_evaluations == 1
    assert report.missing_baseline_evaluations == 1
    assert report.unmatched_test_cases == 1
    assert report.missing_execution_evaluations == 1
    assert report.excluded_records >= 2
    assert report.regression_status == "REGRESSION"
    assert report.baseline_average_score == 90
    assert report.candidate_average_score == 65
    assert RegressionRepository(database).get(report.report_id) is not None


def test_invalid_regression_request_is_rejected() -> None:
    with pytest.raises(ValidationError):
        RegressionRequest(baseline_version="v1", candidate_version="v1")
    with pytest.raises(ValidationError):
        RegressionRequest(baseline_version="v1", candidate_version="v2", score_change_threshold=-1)
    with pytest.raises(ValidationError):
        RegressionRequest(baseline_version="v3", candidate_version="v2")

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from a17_harness.api.routes import create_router
from a17_harness.schemas import EvaluationRequest, ScenarioRunRequest
from a17_harness.storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    TestCaseRepository as CaseRepository,
    TraceRepository,
)

from .test_phase3_runner import seed_test_case


def endpoint(router, path: str, method: str):
    for route in router.routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            return route.endpoint
    raise AssertionError(f"Route not found: {method} {path}")


def make_router(database):
    return create_router(
        TraceRepository(database),
        CaseRepository(database),
        ExecutionTraceRepository(database),
        EvaluationRepository(database),
    )


def test_evaluation_api_persists_and_retrieves_result(database) -> None:
    test_case, _ = seed_test_case(database)
    router = make_router(database)
    run = endpoint(router, "/api/v1/runs", "POST")
    evaluate = endpoint(router, "/api/v1/evaluations", "POST")
    get_evaluation = endpoint(router, "/api/v1/evaluations/{evaluation_id}", "GET")
    get_for_run = endpoint(router, "/api/v1/runs/{execution_id}/evaluation", "GET")
    list_evaluations = endpoint(router, "/api/v1/evaluations", "GET")

    execution = run(ScenarioRunRequest(test_case_id=test_case.test_case_id, agent_version="v2"))
    result = evaluate(EvaluationRequest(execution_id=execution.execution_id))
    repeated = evaluate(EvaluationRequest(execution_id=execution.execution_id))

    assert result.execution_id == execution.execution_id
    assert result.judge_result.available is False
    assert repeated.evaluation_id == result.evaluation_id
    assert get_evaluation(result.evaluation_id).evaluation_id == result.evaluation_id
    assert get_for_run(execution.execution_id).evaluation_id == result.evaluation_id
    assert len(list_evaluations(limit=50, offset=0)) == 1


def test_missing_execution_and_evaluation_return_404(database) -> None:
    router = make_router(database)
    evaluate = endpoint(router, "/api/v1/evaluations", "POST")
    get_evaluation = endpoint(router, "/api/v1/evaluations/{evaluation_id}", "GET")
    get_for_run = endpoint(router, "/api/v1/runs/{execution_id}/evaluation", "GET")

    with pytest.raises(HTTPException) as missing_execution:
        evaluate(EvaluationRequest(execution_id="missing"))
    with pytest.raises(HTTPException) as missing_evaluation:
        get_evaluation("missing")
    with pytest.raises(HTTPException) as missing_for_run:
        get_for_run("missing")

    assert missing_execution.value.status_code == 404
    assert missing_evaluation.value.status_code == 404
    assert missing_for_run.value.status_code == 404

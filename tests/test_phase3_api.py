import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from a17_harness.api.routes import create_router
from a17_harness.schemas import ConversationTrace, ScenarioRunRequest
from a17_harness.storage.repositories import (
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
    )


def test_run_api_supports_v1_v2_and_retrieval(database) -> None:
    test_case, _ = seed_test_case(database)
    router = make_router(database)
    run = endpoint(router, "/api/v1/runs", "POST")
    get_run = endpoint(router, "/api/v1/runs/{execution_id}", "GET")
    list_runs = endpoint(router, "/api/v1/runs", "GET")

    v1 = run(ScenarioRunRequest(test_case_id=test_case.test_case_id, agent_version="v1"))
    v2 = run(ScenarioRunRequest(test_case_id=test_case.test_case_id, agent_version="v2"))

    assert v1.status == "succeeded"
    assert v2.status == "succeeded"
    assert get_run(v1.execution_id).agent_version == "v1"
    assert get_run(v2.execution_id).agent_version == "v2"
    assert len(list_runs(limit=50, offset=0)) == 2


def test_missing_test_case_and_execution_return_404(database) -> None:
    router = make_router(database)
    run = endpoint(router, "/api/v1/runs", "POST")
    get_run = endpoint(router, "/api/v1/runs/{execution_id}", "GET")

    with pytest.raises(HTTPException) as missing_case:
        run(ScenarioRunRequest(test_case_id="missing", agent_version="v1"))
    with pytest.raises(HTTPException) as missing_execution:
        get_run("missing")

    assert missing_case.value.status_code == 404
    assert missing_execution.value.status_code == 404

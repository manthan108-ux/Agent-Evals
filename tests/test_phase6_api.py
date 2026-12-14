import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from a17_harness.api.routes import create_router
from a17_harness.schemas import RegressionRequest
from a17_harness.storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    RegressionRepository,
    TestCaseRepository as CaseRepository,
    TraceRepository,
)

from .test_regression import model_case, model_evaluation, persist_case_and_evaluations


def endpoint(router, path: str, method: str):
    for route in router.routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            return route.endpoint
    raise AssertionError(f"Route not found: {method} {path}")


def test_regression_api_create_list_retrieve(database) -> None:
    persist_case_and_evaluations(
        database,
        "api-case",
        [model_evaluation("api-case", "v1", 90, True), model_evaluation("api-case", "v2", 40, False)],
    )
    router = create_router(
        TraceRepository(database),
        CaseRepository(database),
        ExecutionTraceRepository(database),
        EvaluationRepository(database),
        RegressionRepository(database),
    )
    create = endpoint(router, "/api/v1/regressions", "POST")
    list_reports = endpoint(router, "/api/v1/regressions", "GET")
    get = endpoint(router, "/api/v1/regressions/{report_id}", "GET")
    request = RegressionRequest(baseline_version="v1", candidate_version="v2")

    report = create(request)

    assert report.total_regressions == 1
    assert get(report.report_id).report_id == report.report_id
    assert len(list_reports(limit=50, offset=0)) == 1


def test_regression_api_missing_report_returns_404(database) -> None:
    router = create_router(TraceRepository(database), CaseRepository(database))
    get = endpoint(router, "/api/v1/regressions/{report_id}", "GET")

    with pytest.raises(HTTPException) as error:
        get("missing")

    assert error.value.status_code == 404

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from a17_harness.api.routes import create_router
from a17_harness.schemas import ConversationTrace
from a17_harness.storage.repositories import TestCaseRepository as CaseRepository, TraceRepository

from .test_schemas import valid_trace_payload


def endpoint(router, path: str, method: str):
    for route in router.routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            return route.endpoint
    raise AssertionError(f"Route not found: {method} {path}")


def make_router(database):
    return create_router(TraceRepository(database), CaseRepository(database))


def test_successful_trace_ingestion_and_listing(database) -> None:
    router = make_router(database)
    trace = ConversationTrace.model_validate(valid_trace_payload())
    ingest = endpoint(router, "/api/v1/traces", "POST")
    list_traces = endpoint(router, "/api/v1/traces", "GET")

    ingest(trace)
    stored = list_traces(limit=50, offset=0)

    assert len(stored) == 1
    assert stored[0].trace_id == trace.trace_id


def test_duplicate_trace_returns_409(database) -> None:
    router = make_router(database)
    trace = ConversationTrace.model_validate(valid_trace_payload())
    ingest = endpoint(router, "/api/v1/traces", "POST")
    ingest(trace)

    with pytest.raises(HTTPException) as error:
        ingest(trace)

    assert error.value.status_code == 409


def test_trace_and_test_case_retrieval_and_missing_404(database) -> None:
    router = make_router(database)
    trace = ConversationTrace.model_validate(valid_trace_payload())
    endpoint(router, "/api/v1/traces", "POST")(trace)

    get_trace = endpoint(router, "/api/v1/traces/{trace_id}", "GET")
    generate = endpoint(router, "/api/v1/traces/{trace_id}/generate-test-case", "POST")
    get_case = endpoint(router, "/api/v1/test-cases/{test_case_id}", "GET")
    list_cases = endpoint(router, "/api/v1/test-cases", "GET")

    stored_trace = get_trace(trace.trace_id)
    generated = generate(trace.trace_id)
    stored_case = get_case(generated.test_case_id)
    cases = list_cases(limit=50, offset=0)

    assert stored_trace.trace_id == trace.trace_id
    assert generated.source_trace_id == trace.trace_id
    assert generated.expected_behavior == trace.expected_behavior
    assert stored_case.test_case_id == generated.test_case_id
    assert len(cases) == 1

    with pytest.raises(HTTPException) as missing_trace:
        get_trace("does-not-exist")
    with pytest.raises(HTTPException) as missing_case:
        get_case("does-not-exist")

    assert missing_trace.value.status_code == 404
    assert missing_case.value.status_code == 404

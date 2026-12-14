import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from pydantic import SecretStr
from starlette.requests import Request

from a17_harness.api.routes import create_router
from a17_harness.schemas import ConversationTrace
from a17_harness.storage.repositories import TestCaseRepository as CaseRepository, TraceRepository

from .test_schemas import valid_trace_payload


def _endpoint(router, path: str, method: str):
    for route in router.routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            return route.endpoint
    raise AssertionError(f"Route not found: {method} {path}")


def _request(token: str = "") -> Request:
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/api/v1/traces",
        "headers": [(b"x-a17-write-token", token.encode())],
    })


def test_production_write_guard_requires_token(database) -> None:
    router = create_router(
        TraceRepository(database),
        CaseRepository(database),
        write_token=SecretStr("demo-secret"),
        allow_public_writes=False,
    )
    ingest = _endpoint(router, "/api/v1/traces", "POST")
    trace = ConversationTrace.model_validate(valid_trace_payload())

    with pytest.raises(HTTPException) as denied:
        ingest(trace, _request())
    assert denied.value.status_code == 403

    stored = ingest(trace, _request("demo-secret"))
    assert stored.trace_id == trace.trace_id

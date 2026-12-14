"""Run the Phase 4 evaluation workflow over real local HTTP requests."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def request(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    payload = None if body is None else json.dumps(body).encode()
    http_request = Request(
        f"http://127.0.0.1:8767{path}",
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method=method,
    )
    try:
        with urlopen(http_request, timeout=5) as response:
            return response.status, json.loads(response.read().decode())
    except HTTPError as error:
        return error.code, json.loads(error.read().decode())


trace = {
    "trace_id": "phase4-live-booking",
    "flow_type": "booking",
    "messages": [
        {
            "role": "user",
            "content": "Please book a room in Pune from 10 to 12 January.",
            "timestamp": "2026-01-02T10:01:00+05:30",
        }
    ],
    "expected_behavior": {
        "summary": "Recognize the dates and explain that availability can be checked.",
        "required_actions": ["check availability"],
        "prohibited_actions": ["claim a completed booking"],
        "must_include": [],
    },
}

with tempfile.TemporaryDirectory() as temporary_directory:
    environment = os.environ.copy()
    environment["A17_DATABASE_URL"] = (
        f"sqlite:///{(Path(temporary_directory) / 'phase4.db').as_posix()}"
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "--app-dir",
            "src",
            "a17_harness.main:app",
            "--port",
            "8767",
        ],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        time.sleep(1)
        print("GET /", request("GET", "/"))
        print("GET /health", request("GET", "/health"))
        print("POST /api/v1/traces", request("POST", "/api/v1/traces", trace))
        print(
            "POST /api/v1/traces/{trace_id}/generate-test-case",
            request("POST", "/api/v1/traces/phase4-live-booking/generate-test-case"),
        )
        _, cases = request("GET", "/api/v1/test-cases")
        test_case_id = cases[0]["test_case_id"]
        _, v1_run = request("POST", "/api/v1/runs", {"test_case_id": test_case_id, "agent_version": "v1"})
        _, v2_run = request("POST", "/api/v1/runs", {"test_case_id": test_case_id, "agent_version": "v2"})
        print("POST /api/v1/evaluations v1", request("POST", "/api/v1/evaluations", {"execution_id": v1_run["execution_id"]}))
        print("POST /api/v1/evaluations v2", request("POST", "/api/v1/evaluations", {"execution_id": v2_run["execution_id"]}))
        _, evaluations = request("GET", "/api/v1/evaluations")
        for evaluation in evaluations:
            print(
                "GET /api/v1/evaluations/{evaluation_id}",
                request("GET", f"/api/v1/evaluations/{evaluation['evaluation_id']}"),
            )
    finally:
        server.terminate()
        server.wait(timeout=5)

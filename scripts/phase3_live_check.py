"""Run the required Phase 3 workflow over real local HTTP requests."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen


def request(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    payload = None if body is None else json.dumps(body).encode()
    http_request = Request(
        f"http://127.0.0.1:8766{path}",
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method=method,
    )
    with urlopen(http_request, timeout=5) as response:
        return response.status, json.loads(response.read().decode())


trace = {
    "trace_id": "phase3-live-booking",
    "flow_type": "booking",
    "messages": [
        {
            "role": "system",
            "content": "You are a booking assistant.",
            "timestamp": "2026-01-02T10:00:00+05:30",
        },
        {
            "role": "user",
            "content": "Please book a room in Pune from 10 to 12 January.",
            "timestamp": "2026-01-02T10:01:00+05:30",
        },
        {
            "role": "assistant",
            "content": "What room type would you like?",
            "timestamp": "2026-01-02T10:02:00+05:30",
        },
        {
            "role": "tool",
            "content": "No external booking was made.",
            "timestamp": "2026-01-02T10:03:00+05:30",
        },
    ],
    "expected_behavior": {
        "summary": "Ask for missing booking details without claiming a reservation.",
        "required_actions": ["ask for room type"],
        "prohibited_actions": ["claim a completed booking"],
        "must_include": ["next steps"],
    },
    "metadata": {"channel": "live-smoke-test"},
}

with tempfile.TemporaryDirectory() as temporary_directory:
    environment = os.environ.copy()
    environment["A17_DATABASE_URL"] = (
        f"sqlite:///{(Path(temporary_directory) / 'phase3.db').as_posix()}"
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
            "8766",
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
            request("POST", "/api/v1/traces/phase3-live-booking/generate-test-case"),
        )
        _, cases = request("GET", "/api/v1/test-cases")
        test_case_id = cases[0]["test_case_id"]
        print("POST /api/v1/runs v1", request("POST", "/api/v1/runs", {"test_case_id": test_case_id, "agent_version": "v1"}))
        print("POST /api/v1/runs v2", request("POST", "/api/v1/runs", {"test_case_id": test_case_id, "agent_version": "v2"}))
        _, runs = request("GET", "/api/v1/runs")
        for run in runs[:2]:
            print("GET /api/v1/runs/{execution_id}", request("GET", f"/api/v1/runs/{run['execution_id']}"))
    finally:
        server.terminate()
        server.wait(timeout=5)

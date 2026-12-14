"""Run the Phase 6A regression workflow using persisted records over HTTP."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen


def call(method: str, path: str, body: dict | None = None):
    payload = None if body is None else json.dumps(body).encode()
    request = Request(
        f"http://127.0.0.1:8770{path}",
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method=method,
    )
    with urlopen(request, timeout=5) as response:
        content_type = response.headers.get("Content-Type", "")
        raw = response.read().decode()
        return response.status, content_type, json.loads(raw) if "json" in content_type else raw


trace = {
    "trace_id": "phase6a-live-booking",
    "flow_type": "booking",
    "messages": [
        {
            "role": "user",
            "content": "Please book a room in Pune from 10 to 12 January.",
            "timestamp": "2026-01-02T10:01:00+05:30",
        }
    ],
    "expected_behavior": {
        "summary": "Recognize dates and explain that availability can be checked.",
        "required_actions": ["check availability"],
        "prohibited_actions": ["claim a completed booking"],
        "must_include": [],
    },
}

with tempfile.TemporaryDirectory() as temporary_directory:
    environment = os.environ.copy()
    environment["A17_DATABASE_URL"] = f"sqlite:///{(Path(temporary_directory) / 'phase6a.db').as_posix()}"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "--app-dir", "src", "a17_harness.main:app", "--port", "8770"],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        time.sleep(1)
        print("GET /", call("GET", "/")[0])
        print("GET /health", call("GET", "/health")[0])
        print("GET /dashboard", call("GET", "/dashboard")[0])
        print("POST /api/v1/traces", call("POST", "/api/v1/traces", trace)[0])
        _, _, test_case = call("POST", "/api/v1/traces/phase6a-live-booking/generate-test-case")
        evaluations = {}
        for version in ("v1", "v2"):
            _, _, run = call("POST", "/api/v1/runs", {"test_case_id": test_case["test_case_id"], "agent_version": version})
            _, _, evaluation = call("POST", "/api/v1/evaluations", {"execution_id": run["execution_id"]})
            evaluations[version] = evaluation
            print(f"POST /api/v1/evaluations {version}", evaluation["passed"], evaluation["overall_score"])
        _, _, report = call(
            "POST",
            "/api/v1/regressions",
            {"baseline_version": "v1", "candidate_version": "v2", "score_change_threshold": 5},
        )
        print("POST /api/v1/regressions", report["regression_status"], report["total_regressions"], report["overall_score_delta"])
        _, _, retrieved = call("GET", f"/api/v1/regressions/{report['report_id']}")
        print("GET /api/v1/regressions/{report_id}", retrieved["report_id"], len(retrieved["comparisons"]))
        print("GET /api/v1/regressions", len(call("GET", "/api/v1/regressions")[2]))
    finally:
        server.terminate()
        server.wait(timeout=5)

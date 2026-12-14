"""Run a real HTTP smoke check for the Phase 2 API."""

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
        f"http://127.0.0.1:8765{path}",
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method=method,
    )
    with urlopen(http_request, timeout=5) as response:
        return response.status, json.loads(response.read().decode())


with tempfile.TemporaryDirectory() as temporary_directory:
    database_path = Path(temporary_directory) / "live.db"
    environment = os.environ.copy()
    environment["A17_DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "--app-dir",
            "src",
            "a17_harness.main:app",
            "--port",
            "8765",
        ],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        time.sleep(1)
        for path in ("/", "/health"):
            print(path, request("GET", path))

        trace = {
            "trace_id": "live-booking-001",
            "flow_type": "booking",
            "messages": [
                {
                    "role": "user",
                    "content": "I need a room in Pune from 10 to 12 January.",
                    "timestamp": "2026-01-02T10:00:00+05:30",
                },
                {
                    "role": "assistant",
                    "content": "What room type would you prefer?",
                    "timestamp": "2026-01-02T10:00:10+05:30",
                },
            ],
            "expected_behavior": {
                "summary": "Collect missing booking details before confirming availability.",
                "required_actions": ["ask for room type", "confirm availability"],
                "prohibited_actions": ["claim a booking without confirmation"],
                "must_include": ["next steps"],
            },
            "metadata": {"channel": "web"},
        }
        print("POST /api/v1/traces", request("POST", "/api/v1/traces", trace))
        print(
            "GET /api/v1/traces/live-booking-001",
            request("GET", "/api/v1/traces/live-booking-001"),
        )
        status, generated = request(
            "POST", "/api/v1/traces/live-booking-001/generate-test-case"
        )
        print("POST /api/v1/traces/live-booking-001/generate-test-case", status, generated)
        print(
            "GET /api/v1/test-cases/{id}",
            request("GET", f"/api/v1/test-cases/{generated['test_case_id']}"),
        )
    finally:
        server.terminate()
        server.wait(timeout=5)

"""Seed the local development database through the public APIs for a demo check."""

import json
from urllib.request import Request, urlopen


def call(method: str, path: str, body: dict | None = None) -> dict:
    payload = None if body is None else json.dumps(body).encode()
    request = Request(
        f"http://127.0.0.1:8769{path}",
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method=method,
    )
    with urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode())


trace = call(
    "POST",
    "/api/v1/traces",
    {
        "trace_id": "dashboard-demo-booking",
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
    },
)
case = call("POST", f"/api/v1/traces/{trace['trace_id']}/generate-test-case")
for version in ("v1", "v2"):
    run = call("POST", "/api/v1/runs", {"test_case_id": case["test_case_id"], "agent_version": version})
    evaluation = call("POST", "/api/v1/evaluations", {"execution_id": run["execution_id"]})
    print(version, evaluation["evaluation_id"], evaluation["passed"], evaluation["overall_score"])

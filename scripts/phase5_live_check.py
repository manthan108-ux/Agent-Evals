"""Verify the dashboard assets and API-backed page workflow over HTTP."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen


def request(method: str, path: str, body: dict | None = None):
    payload = None if body is None else json.dumps(body).encode()
    http_request = Request(
        f"http://127.0.0.1:8768{path}",
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method=method,
    )
    with urlopen(http_request, timeout=5) as response:
        content_type = response.headers.get("Content-Type", "")
        return response.status, content_type, response.read()


with tempfile.TemporaryDirectory() as temporary_directory:
    environment = os.environ.copy()
    environment["A17_DATABASE_URL"] = f"sqlite:///{(Path(temporary_directory) / 'phase5.db').as_posix()}"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "--app-dir", "src", "a17_harness.main:app", "--port", "8768"],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        time.sleep(1)
        for path in ("/dashboard", "/dashboard/", "/dashboard/styles.css", "/dashboard/app.js"):
            status, content_type, body = request("GET", path)
            print(path, status, content_type, len(body))
        status, _, body = request("GET", "/api/v1/evaluations?limit=100")
        print("GET /api/v1/evaluations?limit=100", status, json.loads(body.decode()))
        status, _, body = request("GET", "/health")
        print("GET /health", status, json.loads(body.decode()))
    finally:
        server.terminate()
        server.wait(timeout=5)

import json
from urllib.request import Request, urlopen


request = Request(
    "http://127.0.0.1:8771/api/v1/regressions",
    data=json.dumps({"baseline_version": "v1", "candidate_version": "v2", "score_change_threshold": 5}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urlopen(request, timeout=5) as response:
    report = json.loads(response.read().decode())
print(report["report_id"], report["regression_status"], report["overall_score_delta"])

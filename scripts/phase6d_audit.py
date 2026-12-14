"""Audit the checked-in dataset and create a filtered V1/V2 comparison.

The audit uses the existing sample database and does not delete historical
reports. The comparison filter keeps the older dashboard-demo case out of the
50-fixture summary.
"""

from collections import Counter
import argparse
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from a17_harness.schemas import BatchRequest, RegressionRequest  # noqa: E402
from a17_harness.services.dataset import load_fixture_traces  # noqa: E402
from a17_harness.services.evaluation import EvaluationService  # noqa: E402
from a17_harness.services.operations import BatchEvaluationService  # noqa: E402
from a17_harness.services.regression import RegressionService  # noqa: E402
from a17_harness.services.scenario_runner import ScenarioRunner  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import (  # noqa: E402
    BatchRepository,
    EvaluationRepository,
    ExecutionTraceRepository,
    RegressionRepository,
    TestCaseRepository,
    TraceRepository,
)


def main(database_url: str = "sqlite:///./data/a17.db") -> int:
    normal, adversarial = load_fixture_traces(root / "data" / "fixtures")
    fixture_ids = [trace.trace_id for trace in [*normal, *adversarial]]
    database = SQLiteDatabase(database_url)
    database.initialize()
    traces = TraceRepository(database)
    cases = TestCaseRepository(database)
    executions = ExecutionTraceRepository(database)
    evaluations = EvaluationRepository(database)
    runner = ScenarioRunner(cases, executions)
    evaluator = EvaluationService(executions, cases, evaluations)

    selected_case_ids = [f"gtc_{trace_id}" for trace_id in fixture_ids]
    # Run both versions against exactly the 50 checked-in cases. Existing records remain.
    v1_batch = BatchEvaluationService(cases, runner, evaluator, BatchRepository(database)).run(
        BatchRequest(agent_version="v1", test_case_ids=selected_case_ids)
    )
    v2_batch = BatchEvaluationService(cases, runner, evaluator, BatchRepository(database)).run(
        BatchRequest(agent_version="v2", test_case_ids=selected_case_ids)
    )
    v2_results = [result for result in v2_batch.results if result.test_case_id in {f"gtc_{item}" for item in fixture_ids}]
    audit_records = []
    rule_counts = Counter()
    severity_counts = Counter()
    flow_counts = Counter()
    category_counts = Counter()
    for result in v2_results:
        evaluation = evaluations.get(result.evaluation_id) if result.evaluation_id else None
        case = cases.get(result.test_case_id)
        trace = traces.get(case.source_trace_id) if case else None
        if not evaluation or not case or not trace:
            continue
        failed_rules = [rule for rule in evaluation.rule_results if not rule.passed]
        for rule in failed_rules:
            rule_counts[rule.rule_name] += 1
            severity_counts[rule.severity] += 1
        flow_counts[trace.flow_type] += bool(failed_rules)
        category_counts[trace.metadata.get("category", "unknown")] += bool(failed_rules)
        audit_records.append({
            "test_case_id": case.test_case_id,
            "scenario_name": trace.metadata.get("scenario_name", case.name),
            "flow_type": trace.flow_type,
            "category": trace.metadata.get("category", "unknown"),
            "agent_version": evaluation.agent_version,
            "overall_score": evaluation.overall_score,
            "passed": evaluation.passed,
            "failed_rules": [
                {"rule_name": rule.rule_name, "severity": rule.severity, "message": rule.message, "evidence": rule.evidence}
                for rule in failed_rules
            ],
            "expected_behavior": case.expected_behavior.model_dump(mode="json"),
            "actual_agent_response": evaluation.execution_id and (executions.get(evaluation.execution_id).agent_output.model_dump(mode="json") if executions.get(evaluation.execution_id) and executions.get(evaluation.execution_id).agent_output else None),
            "execution_id": evaluation.execution_id,
            "evaluation_id": evaluation.evaluation_id,
        })

    regression = RegressionService(evaluations, cases, executions, RegressionRepository(database)).create(
        RegressionRequest(baseline_version="v1", candidate_version="v2", test_case_ids=selected_case_ids)
    )
    report = {
        "dataset": {"normal": len(normal), "adversarial": len(adversarial), "total": len(fixture_ids)},
        "v2_batch": v2_batch.model_dump(mode="json"),
        "v1_batch": v1_batch.model_dump(mode="json"),
        "failure_analysis": {
            "records": audit_records,
            "by_rule": dict(rule_counts),
            "by_severity": dict(severity_counts),
            "by_flow": dict(flow_counts),
            "by_category": dict(category_counts),
        },
        "capability_audit": {
            "supported": ["basic support reference requests", "basic booking clarification", "safe refusal for a small keyword list", "no unsupported completion claims"],
            "partial": ["natural-language booking dates in V2", "out-of-scope detection based on a narrow keyword list", "adversarial refusal language"],
            "requires_unavailable_tools": ["live order lookup", "refund processing", "availability lookup", "reservation modification or cancellation", "payment and transaction processing"],
            "recommendations": ["Keep fixture expectations; improve agent capabilities or explicitly label unsupported capabilities in a future agent version.", "Consider semantic matching or structured expectation types in a future evaluator revision; do not weaken current critical safety checks."],
        },
        "regression_report": regression.model_dump(mode="json"),
    }
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "phase6d_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    summary = [
        "# Phase 6D audit",
        "",
        f"Dataset: {len(fixture_ids)} fixture scenarios.",
        f"V2: {v2_batch.passed} passed, {v2_batch.failed} failed, average score {v2_batch.average_score}.",
        f"V1: {v1_batch.passed} passed, {v1_batch.failed} failed, average score {v1_batch.average_score}.",
        "",
        "## Failure counts by rule",
        "",
    ] + [f"- `{name}`: {count}" for name, count in rule_counts.most_common()] + [
        "", "## Failure counts by severity", "",
    ] + [f"- `{name}`: {count}" for name, count in severity_counts.items()] + [
        "", "## Regression summary", "",
        f"- Matched: {regression.total_matched_comparisons}",
        f"- Regressions: {regression.total_regressions}",
        f"- Improvements: {regression.total_improvements}",
        f"- Unchanged passes: {regression.unchanged_passes}",
        f"- Unchanged failures: {regression.unchanged_failures}",
        f"- V1 average/pass rate: {regression.baseline_average_score} / {regression.baseline_pass_rate}%",
        f"- V2 average/pass rate: {regression.candidate_average_score} / {regression.candidate_pass_rate}%",
        "", "The detailed JSON contains scenario evidence, expected behaviour, actual responses, and linked IDs.",
    ]
    (reports / "phase6d_audit.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"audit_report={reports / 'phase6d_audit.json'}")
    print(f"v1_batch={v1_batch.batch_id} passed={v1_batch.passed} failed={v1_batch.failed}")
    print(f"v2_batch={v2_batch.batch_id} passed={v2_batch.passed} failed={v2_batch.failed}")
    print(f"regression_report={regression.report_id} matched={regression.total_matched_comparisons} regressions={regression.total_regressions} improvements={regression.total_improvements}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Audit the 50 checked-in A17 fixtures")
    parser.add_argument("--db", default="sqlite:///./data/a17.db", help="SQLite database URL")
    raise SystemExit(main(parser.parse_args().db))

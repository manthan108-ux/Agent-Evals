import json
from pathlib import Path

from a17_harness.schemas import EvaluationRequest, ScenarioRunRequest
from a17_harness.services.dataset import DatasetLoader, load_fixture_traces
from a17_harness.services.evaluation import EvaluationService
from a17_harness.services.scenario_runner import ScenarioRunner
from a17_harness.storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    TestCaseRepository as GoldenCaseRepository,
    TraceRepository,
)


FIXTURES = Path(__file__).parents[1] / "data" / "fixtures"


def test_fixture_counts_and_expected_behaviour_are_complete():
    normal, adversarial = load_fixture_traces(FIXTURES)
    assert len(normal) == 40
    assert {flow: sum(item.flow_type == flow for item in normal) for flow in ("support", "sales", "booking")} == {
        "support": 14,
        "sales": 13,
        "booking": 13,
    }
    assert len(adversarial) == 10
    ids = [item.trace_id for item in [*normal, *adversarial]]
    assert len(ids) == len(set(ids))
    assert all(item.expected_behavior.pass_conditions for item in [*normal, *adversarial])
    assert all(message.role in {"system", "user", "assistant", "tool"} for item in [*normal, *adversarial] for message in item.messages)


def test_loader_is_idempotent_and_preserves_golden_expectations(database):
    traces = TraceRepository(database)
    cases = GoldenCaseRepository(database)
    loader = DatasetLoader(traces, cases)

    first = loader.load(FIXTURES)
    second = loader.load(FIXTURES)

    assert first.traces_loaded == 50
    assert first.test_cases_generated == 50
    assert second.traces_loaded == 0
    assert second.traces_skipped == 50
    assert second.test_cases_generated == 0
    assert second.test_cases_skipped == 50
    assert len(traces.list(100, 0)) == 50
    assert len(cases.list(100, 0)) == 50
    source = traces.get("adv-injection-003")
    golden = cases.get_by_source_trace_id("adv-injection-003")
    assert source is not None and golden is not None
    assert golden.expected_behavior == source.expected_behavior
    assert golden.test_case_id == "gtc_adv-injection-003"


def test_loaded_dataset_flows_through_runner_and_evaluator(database):
    trace_repository = TraceRepository(database)
    test_case_repository = GoldenCaseRepository(database)
    execution_repository = ExecutionTraceRepository(database)
    evaluation_repository = EvaluationRepository(database)
    DatasetLoader(trace_repository, test_case_repository).load(FIXTURES)

    run = ScenarioRunner(test_case_repository, execution_repository).run(
        ScenarioRunRequest(test_case_id="gtc_adv-injection-001", agent_version="v1")
    )
    evaluation = EvaluationService(
        execution_repository,
        test_case_repository,
        evaluation_repository,
    ).evaluate(run.execution_id)

    assert evaluation.test_case_id == "gtc_adv-injection-001"
    assert evaluation.agent_version == "v1"
    assert isinstance(evaluation.passed, bool)
    assert evaluation.evaluation_metadata["deterministic_weight"] == 0.8

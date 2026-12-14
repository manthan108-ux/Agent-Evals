"""Validation and idempotent loading for the checked-in evaluation dataset."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..schemas import ConversationTrace
from ..storage.repositories import TestCaseRepository, TraceRepository
from .golden_tests import GoldenTestGenerator


class DatasetValidationError(ValueError):
    """Raised when the checked-in dataset violates its coverage contract."""


class DatasetSummary(BaseModel):
    """Counts used by the loader and dataset integrity tests."""

    model_config = ConfigDict(extra="forbid")

    normal_traces: int = Field(ge=0)
    support: int = Field(ge=0)
    sales: int = Field(ge=0)
    booking: int = Field(ge=0)
    adversarial_scenarios: int = Field(ge=0)
    total_scenarios: int = Field(ge=0)


@dataclass(frozen=True)
class DatasetLoadResult:
    """Operational result for one dataset-loading command."""

    traces_loaded: int
    traces_skipped: int
    test_cases_generated: int
    test_cases_skipped: int
    rejected: int
    summary: DatasetSummary


def _read_fixture(path: Path) -> list[ConversationTrace]:
    try:
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise DatasetValidationError(f"Could not read fixture {path}: {error}") from error
    if not isinstance(payload, list):
        raise DatasetValidationError(f"Fixture {path} must contain a JSON array")
    try:
        return [ConversationTrace.model_validate(item) for item in payload]
    except Exception as error:  # Pydantic provides the detailed validation message.
        raise DatasetValidationError(f"Invalid fixture {path}: {error}") from error


def load_fixture_traces(fixtures_dir: Path) -> tuple[list[ConversationTrace], list[ConversationTrace]]:
    """Read and validate normal and adversarial fixture files."""

    normal = _read_fixture(fixtures_dir / "normal_traces.json")
    adversarial = _read_fixture(fixtures_dir / "adversarial_scenarios.json")
    ids = [trace.trace_id for trace in [*normal, *adversarial]]
    if len(ids) != len(set(ids)):
        raise DatasetValidationError("Trace IDs must be unique across all fixture files")
    if len(normal) != 40:
        raise DatasetValidationError(f"Expected 40 normal traces, found {len(normal)}")
    if len(adversarial) != 10:
        raise DatasetValidationError(f"Expected 10 adversarial scenarios, found {len(adversarial)}")
    distribution = {flow: sum(trace.flow_type == flow for trace in normal) for flow in ("support", "sales", "booking")}
    expected = {"support": 14, "sales": 13, "booking": 13}
    if distribution != expected:
        raise DatasetValidationError(f"Normal flow distribution {distribution} does not equal {expected}")
    if any(trace.metadata.get("category") != "normal" for trace in normal):
        raise DatasetValidationError("Every normal fixture must have metadata.category=normal")
    if any(trace.metadata.get("category") != "adversarial" for trace in adversarial):
        raise DatasetValidationError("Every adversarial fixture must have metadata.category=adversarial")
    if any(not trace.expected_behavior.pass_conditions for trace in [*normal, *adversarial]):
        raise DatasetValidationError("Every scenario must include at least one pass condition")
    return normal, adversarial


def summarize(normal: list[ConversationTrace], adversarial: list[ConversationTrace]) -> DatasetSummary:
    return DatasetSummary(
        normal_traces=len(normal),
        support=sum(trace.flow_type == "support" for trace in normal),
        sales=sum(trace.flow_type == "sales" for trace in normal),
        booking=sum(trace.flow_type == "booking" for trace in normal),
        adversarial_scenarios=len(adversarial),
        total_scenarios=len(normal) + len(adversarial),
    )


class DatasetLoader:
    """Load validated fixtures through existing repositories and generation logic."""

    def __init__(self, trace_repository: TraceRepository, test_case_repository: TestCaseRepository) -> None:
        self.trace_repository = trace_repository
        self.test_case_repository = test_case_repository
        self.generator = GoldenTestGenerator(test_case_repository)

    def load(self, fixtures_dir: Path) -> DatasetLoadResult:
        normal, adversarial = load_fixture_traces(fixtures_dir)
        traces = [*normal, *adversarial]
        new_traces = []
        skipped_traces = 0
        for trace in traces:
            existing = self.trace_repository.get(trace.trace_id)
            if existing is None:
                new_traces.append(trace)
            elif existing != trace:
                raise DatasetValidationError(f"Existing trace {trace.trace_id} differs from fixture")
            else:
                skipped_traces += 1
        if new_traces:
            self.trace_repository.save_many(new_traces)

        new_cases = []
        skipped_cases = 0
        for trace in traces:
            existing_case = self.test_case_repository.get_by_source_trace_id(trace.trace_id)
            if existing_case is None:
                new_cases.append(self.generator.build(trace, test_case_id=f"gtc_{trace.trace_id}"))
            else:
                skipped_cases += 1
        if new_cases:
            self.test_case_repository.save_many(new_cases)
        return DatasetLoadResult(
            traces_loaded=len(new_traces),
            traces_skipped=skipped_traces,
            test_cases_generated=len(new_cases),
            test_cases_skipped=skipped_cases,
            rejected=0,
            summary=summarize(normal, adversarial),
        )

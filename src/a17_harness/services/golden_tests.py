"""Deterministic generation of golden test cases from stored traces."""

from datetime import datetime, timezone
from uuid import uuid4

from ..schemas import ConversationTrace, GoldenTestCase
from ..storage.repositories import TestCaseRepository


class GoldenTestGenerator:
    """Create replayable cases without asking an LLM to invent expectations."""

    def __init__(self, test_case_repository: TestCaseRepository) -> None:
        self.test_case_repository = test_case_repository

    def build(self, trace: ConversationTrace, *, test_case_id: str | None = None) -> GoldenTestCase:
        test_case = GoldenTestCase(
            test_case_id=test_case_id or f"gtc_{uuid4().hex}",
            source_trace_id=trace.trace_id,
            name=trace.metadata.get("scenario_name", f"{trace.flow_type.title()} trace {trace.trace_id}"),
            scenario=trace.expected_behavior.summary,
            input_messages=list(trace.messages),
            expected_behavior=trace.expected_behavior,
            tags=["golden", trace.flow_type],
            created_at=datetime.now(timezone.utc),
        )
        return test_case

    def generate(self, trace: ConversationTrace, *, test_case_id: str | None = None) -> GoldenTestCase:
        test_case = self.build(trace, test_case_id=test_case_id)
        return self.test_case_repository.save(test_case)

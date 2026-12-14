"""Repositories that keep SQL separate from API and service code."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..schemas import (
    ConversationTrace,
    EvaluationResult,
    ExecutionTrace,
    GoldenTestCase,
    RegressionReport,
    BatchReport,
    FlakyTestReport,
    TraceMessage,
)
from .database import SQLiteDatabase


class DuplicateTraceError(Exception):
    """Raised when a trace ID already exists."""


class TraceRepository:
    """Persistence operations for traces and their ordered messages."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, trace: ConversationTrace) -> ConversationTrace:
        self.save_many([trace])
        return trace

    def save_many(self, traces: list[ConversationTrace]) -> None:
        try:
            with self.database.connection() as connection:
                for trace in traces:
                    connection.execute(
                        """
                        INSERT INTO traces(trace_id, flow_type, expected_behavior_json, metadata_json)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            trace.trace_id,
                            trace.flow_type,
                            json.dumps(trace.expected_behavior.model_dump(mode="json")),
                            json.dumps(trace.metadata),
                        ),
                    )
                    connection.executemany(
                        """
                        INSERT INTO messages(trace_id, message_index, role, content, timestamp)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [
                            (trace.trace_id, index, message.role, message.content, message.timestamp.isoformat())
                            for index, message in enumerate(trace.messages)
                        ],
                    )
        except sqlite3.IntegrityError as error:
            if "traces.trace_id" in str(error) or "UNIQUE constraint failed: traces.trace_id" in str(error):
                raise DuplicateTraceError(str(error)) from error
            raise

    def get(self, trace_id: str) -> ConversationTrace | None:
        with self.database.connection() as connection:
            trace_row = connection.execute(
                "SELECT * FROM traces WHERE trace_id = ?", (trace_id,)
            ).fetchone()
            if trace_row is None:
                return None
            message_rows = connection.execute(
                """
                SELECT role, content, timestamp
                FROM messages
                WHERE trace_id = ?
                ORDER BY message_index ASC
                """,
                (trace_id,),
            ).fetchall()
        return self._to_model(trace_row, message_rows)

    def list(self, limit: int, offset: int) -> list[ConversationTrace]:
        with self.database.connection() as connection:
            trace_rows = connection.execute(
                "SELECT * FROM traces ORDER BY rowid ASC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
            return [
                self._to_model(
                    row,
                    connection.execute(
                        """
                        SELECT role, content, timestamp
                        FROM messages
                        WHERE trace_id = ?
                        ORDER BY message_index ASC
                        """,
                        (row["trace_id"],),
                    ).fetchall(),
                )
                for row in trace_rows
            ]

    @staticmethod
    def _to_model(trace_row: sqlite3.Row, message_rows: list[Any]) -> ConversationTrace:
        return ConversationTrace(
            trace_id=trace_row["trace_id"],
            flow_type=trace_row["flow_type"],
            expected_behavior=json.loads(trace_row["expected_behavior_json"]),
            metadata=json.loads(trace_row["metadata_json"]),
            messages=[TraceMessage.model_validate(dict(row)) for row in message_rows],
        )


class TestCaseRepository:
    """Persistence operations for generated golden test cases."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, test_case: GoldenTestCase) -> GoldenTestCase:
        self.save_many([test_case])
        return test_case

    def save_many(self, test_cases: list[GoldenTestCase]) -> None:
        with self.database.connection() as connection:
            for test_case in test_cases:
                connection.execute(
                    """
                    INSERT INTO test_cases(
                        test_case_id, source_trace_id, name, scenario,
                        input_messages_json, expected_behavior_json, tags_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        test_case.test_case_id,
                        test_case.source_trace_id,
                        test_case.name,
                        test_case.scenario,
                        json.dumps([message.model_dump(mode="json") for message in test_case.input_messages]),
                        json.dumps(test_case.expected_behavior.model_dump(mode="json")),
                        json.dumps(test_case.tags),
                        test_case.created_at.isoformat(),
                    ),
                )

    def get(self, test_case_id: str) -> GoldenTestCase | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM test_cases WHERE test_case_id = ?", (test_case_id,)
            ).fetchone()
        return self._to_model(row) if row is not None else None

    def get_by_source_trace_id(self, trace_id: str) -> GoldenTestCase | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM test_cases WHERE source_trace_id = ? ORDER BY created_at ASC LIMIT 1",
                (trace_id,),
            ).fetchone()
        return self._to_model(row) if row is not None else None

    def list(self, limit: int, offset: int) -> list[GoldenTestCase]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM test_cases ORDER BY created_at ASC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def list_all(self) -> list[GoldenTestCase]:
        with self.database.connection() as connection:
            rows = connection.execute("SELECT * FROM test_cases ORDER BY created_at ASC").fetchall()
        return [self._to_model(row) for row in rows]

    @staticmethod
    def _to_model(row: sqlite3.Row) -> GoldenTestCase:
        return GoldenTestCase(
            test_case_id=row["test_case_id"],
            source_trace_id=row["source_trace_id"],
            name=row["name"],
            scenario=row["scenario"],
            input_messages=json.loads(row["input_messages_json"]),
            expected_behavior=json.loads(row["expected_behavior_json"]),
            tags=json.loads(row["tags_json"]),
            created_at=row["created_at"],
        )


class ExecutionTraceRepository:
    """Persistence operations for scenario execution traces."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, execution: ExecutionTrace) -> ExecutionTrace:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO execution_traces(
                    execution_id, test_case_id, agent_version, started_at, finished_at,
                    input_messages_json, agent_output_json, status, error,
                    execution_metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    execution.execution_id,
                    execution.test_case_id,
                    execution.agent_version,
                    execution.started_at.isoformat(),
                    execution.finished_at.isoformat(),
                    json.dumps([message.model_dump(mode="json") for message in execution.input_messages]),
                    json.dumps(execution.agent_output.model_dump(mode="json"))
                    if execution.agent_output is not None
                    else None,
                    execution.status,
                    execution.error,
                    json.dumps(execution.execution_metadata),
                ),
            )
        return execution

    def get(self, execution_id: str) -> ExecutionTrace | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM execution_traces WHERE execution_id = ?", (execution_id,)
            ).fetchone()
        return self._to_model(row) if row is not None else None

    def list(self, limit: int, offset: int = 0) -> list[ExecutionTrace]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM execution_traces
                ORDER BY started_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def list_all(self) -> list[ExecutionTrace]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM execution_traces ORDER BY started_at ASC"
            ).fetchall()
        return [self._to_model(row) for row in rows]

    @staticmethod
    def _to_model(row: sqlite3.Row) -> ExecutionTrace:
        return ExecutionTrace(
            execution_id=row["execution_id"],
            test_case_id=row["test_case_id"],
            agent_version=row["agent_version"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            input_messages=json.loads(row["input_messages_json"]),
            agent_output=(
                json.loads(row["agent_output_json"])
                if row["agent_output_json"] is not None
                else None
            ),
            status=row["status"],
            error=row["error"],
            execution_metadata=json.loads(row["execution_metadata_json"]),
        )


class EvaluationRepository:
    """Persistence operations for complete evaluation results."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, evaluation: EvaluationResult) -> EvaluationResult:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO evaluations(
                    evaluation_id, execution_id, test_case_id, agent_version,
                    rule_results_json, judge_result_json, overall_score,
                    critical_failures_json, passed, evaluated_at, evaluation_metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evaluation.evaluation_id,
                    evaluation.execution_id,
                    evaluation.test_case_id,
                    evaluation.agent_version,
                    json.dumps([result.model_dump(mode="json") for result in evaluation.rule_results]),
                    json.dumps(evaluation.judge_result.model_dump(mode="json")),
                    evaluation.overall_score,
                    json.dumps(evaluation.critical_failures),
                    int(evaluation.passed),
                    evaluation.evaluated_at.isoformat(),
                    json.dumps(evaluation.evaluation_metadata),
                ),
            )
        return evaluation

    def get(self, evaluation_id: str) -> EvaluationResult | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM evaluations WHERE evaluation_id = ?", (evaluation_id,)
            ).fetchone()
        return self._to_model(row) if row is not None else None

    def get_by_execution(self, execution_id: str) -> EvaluationResult | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM evaluations WHERE execution_id = ?", (execution_id,)
            ).fetchone()
        return self._to_model(row) if row is not None else None

    def list(self, limit: int, offset: int = 0) -> list[EvaluationResult]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM evaluations ORDER BY evaluated_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def list_all(self) -> list[EvaluationResult]:
        """Return all evaluations for maintenance scripts and audits."""

        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM evaluations ORDER BY evaluated_at DESC, rowid DESC"
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def list_for_versions(self, versions: tuple[str, str]) -> list[EvaluationResult]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM evaluations
                WHERE agent_version IN (?, ?)
                ORDER BY evaluated_at DESC, rowid DESC
                """,
                versions,
            ).fetchall()
        return [self._to_model(row) for row in rows]

    @staticmethod
    def _to_model(row: sqlite3.Row) -> EvaluationResult:
        return EvaluationResult(
            evaluation_id=row["evaluation_id"],
            execution_id=row["execution_id"],
            test_case_id=row["test_case_id"],
            agent_version=row["agent_version"],
            rule_results=json.loads(row["rule_results_json"]),
            judge_result=json.loads(row["judge_result_json"]),
            overall_score=row["overall_score"],
            critical_failures=json.loads(row["critical_failures_json"]),
            passed=bool(row["passed"]),
            evaluated_at=row["evaluated_at"],
            evaluation_metadata=json.loads(row["evaluation_metadata_json"]),
        )


class RegressionRepository:
    """Persistence operations for immutable regression reports."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, report: RegressionReport) -> RegressionReport:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO regression_reports(
                    report_id, baseline_version, candidate_version, created_at,
                    score_change_threshold, report_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    report.baseline_version,
                    report.candidate_version,
                    report.created_at.isoformat(),
                    report.score_change_threshold,
                    json.dumps(report.model_dump(mode="json")),
                ),
            )
        return report

    def get(self, report_id: str) -> RegressionReport | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT report_json FROM regression_reports WHERE report_id = ?", (report_id,)
            ).fetchone()
        return RegressionReport.model_validate(json.loads(row["report_json"])) if row else None

    def list(self, limit: int, offset: int = 0) -> list[RegressionReport]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT report_json FROM regression_reports
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [RegressionReport.model_validate(json.loads(row["report_json"])) for row in rows]


class BatchRepository:
    """Persistence operations for complete batch evaluation reports."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, report: BatchReport) -> BatchReport:
        with self.database.connection() as connection:
            connection.execute(
                "INSERT INTO batch_reports(batch_id, created_at, report_json) VALUES (?, ?, ?)",
                (report.batch_id, report.started_at.isoformat(), json.dumps(report.model_dump(mode="json"))),
            )
        return report

    def get(self, batch_id: str) -> BatchReport | None:
        with self.database.connection() as connection:
            row = connection.execute("SELECT report_json FROM batch_reports WHERE batch_id = ?", (batch_id,)).fetchone()
        return BatchReport.model_validate(json.loads(row["report_json"])) if row else None

    def list(self, limit: int, offset: int = 0) -> list[BatchReport]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT report_json FROM batch_reports ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
        return [BatchReport.model_validate(json.loads(row["report_json"])) for row in rows]


class FlakyRepository:
    """Persistence operations for repeated-test reports."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, report: FlakyTestReport) -> FlakyTestReport:
        with self.database.connection() as connection:
            connection.execute(
                "INSERT INTO flaky_reports(group_id, created_at, report_json) VALUES (?, ?, ?)",
                (report.group_id, report.started_at.isoformat(), json.dumps(report.model_dump(mode="json"))),
            )
        return report

    def get(self, group_id: str) -> FlakyTestReport | None:
        with self.database.connection() as connection:
            row = connection.execute("SELECT report_json FROM flaky_reports WHERE group_id = ?", (group_id,)).fetchone()
        return FlakyTestReport.model_validate(json.loads(row["report_json"])) if row else None

    def list(self, limit: int, offset: int = 0) -> list[FlakyTestReport]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT report_json FROM flaky_reports ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
        return [FlakyTestReport.model_validate(json.loads(row["report_json"])) for row in rows]

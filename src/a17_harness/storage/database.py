"""SQLite connection and schema management."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS traces (
    trace_id TEXT PRIMARY KEY,
    flow_type TEXT NOT NULL,
    expected_behavior_json TEXT NOT NULL,
    metadata_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL,
    message_index INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    FOREIGN KEY (trace_id) REFERENCES traces(trace_id) ON DELETE CASCADE,
    UNIQUE (trace_id, message_index)
);

CREATE TABLE IF NOT EXISTS test_cases (
    test_case_id TEXT PRIMARY KEY,
    source_trace_id TEXT NOT NULL,
    name TEXT NOT NULL,
    scenario TEXT NOT NULL,
    input_messages_json TEXT NOT NULL,
    expected_behavior_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_trace_id) REFERENCES traces(trace_id)
);

CREATE TABLE IF NOT EXISTS execution_traces (
    execution_id TEXT PRIMARY KEY,
    test_case_id TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    input_messages_json TEXT NOT NULL,
    agent_output_json TEXT,
    status TEXT NOT NULL,
    error TEXT,
    execution_metadata_json TEXT NOT NULL,
    FOREIGN KEY (test_case_id) REFERENCES test_cases(test_case_id)
);

CREATE TABLE IF NOT EXISTS evaluations (
    evaluation_id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL UNIQUE,
    test_case_id TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    rule_results_json TEXT NOT NULL,
    judge_result_json TEXT NOT NULL,
    overall_score REAL NOT NULL,
    critical_failures_json TEXT NOT NULL,
    passed INTEGER NOT NULL,
    evaluated_at TEXT NOT NULL,
    evaluation_metadata_json TEXT NOT NULL,
    FOREIGN KEY (execution_id) REFERENCES execution_traces(execution_id),
    FOREIGN KEY (test_case_id) REFERENCES test_cases(test_case_id)
);

CREATE TABLE IF NOT EXISTS regression_reports (
    report_id TEXT PRIMARY KEY,
    baseline_version TEXT NOT NULL,
    candidate_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    score_change_threshold REAL NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS batch_reports (
    batch_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flaky_reports (
    group_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);
"""


class SQLiteDatabase:
    """Small database gateway that creates safe, foreign-key-aware connections."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.database_path = self._parse_database_url(database_url)

    @staticmethod
    def _parse_database_url(database_url: str) -> str:
        prefix = "sqlite:///"
        if not database_url.startswith(prefix):
            raise ValueError("Only sqlite:/// database URLs are supported")
        path = database_url[len(prefix) :]
        if not path:
            raise ValueError("SQLite database path must not be empty")
        return path

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection and commit or roll back the caller's transaction."""

        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)

        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the trace, test-case, and execution tables if needed."""

        with self.connection() as connection:
            connection.executescript(SCHEMA)

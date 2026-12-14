"""Load the checked-in A17 dataset into SQLite.

Example:
    python scripts/load_dataset.py --db sqlite:///./data/a17.db
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from a17_harness.services.dataset import DatasetLoader  # noqa: E402
from a17_harness.storage.database import SQLiteDatabase  # noqa: E402
from a17_harness.storage.repositories import TestCaseRepository, TraceRepository  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Load A17 normal and adversarial fixtures")
    parser.add_argument("--db", default="sqlite:///./data/a17.db", help="SQLite database URL")
    parser.add_argument(
        "--fixtures",
        default=str(PROJECT_ROOT / "data" / "fixtures"),
        help="Fixture directory containing normal_traces.json and adversarial_scenarios.json",
    )
    args = parser.parse_args()

    database = SQLiteDatabase(args.db)
    database.initialize()
    result = DatasetLoader(TraceRepository(database), TestCaseRepository(database)).load(Path(args.fixtures))
    print(f"normal_traces={result.summary.normal_traces}")
    print(f"support={result.summary.support} sales={result.summary.sales} booking={result.summary.booking}")
    print(f"adversarial_scenarios={result.summary.adversarial_scenarios}")
    print(f"traces_loaded={result.traces_loaded} traces_skipped={result.traces_skipped}")
    print(f"test_cases_generated={result.test_cases_generated} test_cases_skipped={result.test_cases_skipped}")
    print(f"rejected={result.rejected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

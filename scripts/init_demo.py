"""Prepare a local A17 demo without deleting or rewriting history."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Load fixtures and add labelled demo records")
    parser.add_argument("--db", default="sqlite:///./data/a17.db", help="SQLite database URL")
    parser.add_argument("--audit", action="store_true", help="Also run the Phase 6D V1/V2 audit")
    args = parser.parse_args()
    python = sys.executable
    subprocess.run([python, str(PROJECT_ROOT / "scripts" / "load_dataset.py"), "--db", args.db], check=True)
    subprocess.run([python, str(PROJECT_ROOT / "scripts" / "create_phase6d_demo.py"), "--db", args.db], check=True)
    if args.audit:
        subprocess.run([python, str(PROJECT_ROOT / "scripts" / "phase6d_audit.py"), "--db", args.db], check=True)
    print("demo_initialization=complete history_preserved=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from pathlib import Path

import pytest

from a17_harness.config import Settings
from a17_harness.storage.database import SQLiteDatabase


@pytest.fixture
def database(tmp_path: Path) -> SQLiteDatabase:
    database = SQLiteDatabase(f"sqlite:///{tmp_path / 'test.db'}")
    database.initialize()
    return database


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(database_url=f"sqlite:///{tmp_path / 'api.db'}")

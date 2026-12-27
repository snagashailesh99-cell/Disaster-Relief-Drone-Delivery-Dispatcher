"""Shared pytest fixtures creating isolated SQLite-backed engines and API clients."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.persistence.repository import SQLiteRepository
from backend.services.dispatch_engine import DispatchEngine


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_dispatcher.db"


@pytest.fixture
def engine(db_path: Path):
    repo = SQLiteRepository(db_path)
    eng = DispatchEngine(repository=repo, auto_seed=True)
    yield eng
    repo.close()


@pytest.fixture
def client(db_path: Path):
    app = create_app(db_path=db_path)
    with TestClient(app) as test_client:
        yield test_client
    app.state.repository.close()

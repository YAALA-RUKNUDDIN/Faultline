"""Pytest fixtures providing isolated temporary SQLite databases and seed workspaces."""

import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from faultline.config import settings
from faultline.models.db import Base, create_db_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_faultline.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    data_dir = tmp_path / "data"
    artifacts_dir = data_dir / "artifacts"
    sink_path = data_dir / "webhook_sink.jsonl"

    monkeypatch.setattr(settings, "database_url", db_url)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "artifacts_dir", artifacts_dir)
    monkeypatch.setattr(settings, "webhook_sink_path", sink_path)
    monkeypatch.setattr(settings, "llm_mode", "deterministic")

    import faultline.models.db as db_mod

    engine = create_db_engine(db_url)
    SessionTesting = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    monkeypatch.setattr(db_mod, "_engine", engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionTesting)
    Base.metadata.create_all(bind=engine)

    # Patch main's imported SessionLocal reference
    import faultline.main as main_mod
    monkeypatch.setattr(main_mod, "SessionLocal", SessionTesting)

    yield {
        "tmp_path": tmp_path,
        "engine": engine,
        "SessionTesting": SessionTesting,
        "sink_path": sink_path,
    }
    engine.dispose()


@pytest.fixture()
def api_client(isolated_env):
    from faultline.main import app
    from faultline.models.db import get_db

    SessionTesting = isolated_env["SessionTesting"]

    def _override_get_db():
        db = SessionTesting()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()

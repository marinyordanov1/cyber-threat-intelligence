"""Shared pytest fixtures for the Defensive Threat Dashboard."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import BASE_DIR, Settings
from app.db.session import create_engine_and_session_factory, initialize_database
from app.main import create_app


@pytest.fixture
def sample_data_path() -> Path:
    """Return the path to the bundled sample dataset."""

    return BASE_DIR / "sample_data" / "threat_indicators.json"


@pytest.fixture
def temp_settings(tmp_path: Path, sample_data_path: Path) -> Settings:
    """Create isolated settings for tests using a temporary SQLite database."""

    database_path = tmp_path / "test_dashboard.db"
    return Settings(
        database_url=f"sqlite:///{database_path}",
        sample_data_path=sample_data_path,
        bootstrap_sample_data=True,
        scheduler_enabled=False,
        include_sample_data=True,
        cache_ttl_minutes=60,
    )


@pytest.fixture
def session_factory(temp_settings: Settings):
    """Create an isolated SQLAlchemy session factory for service tests."""

    engine, test_session_factory = create_engine_and_session_factory(temp_settings.database_url)
    initialize_database(engine)
    try:
        yield test_session_factory
    finally:
        engine.dispose()


@pytest.fixture
def client(temp_settings: Settings):
    """Create a FastAPI test client with bootstrapped sample data."""

    app = create_app(temp_settings)
    with TestClient(app) as test_client:
        yield test_client

"""Shared test fixtures: a fresh SQLite database file per test."""

import pytest

from app.db import init_db, make_engine, make_session_factory


@pytest.fixture
def db_url(tmp_path):
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def session_factory(db_url):
    engine = make_engine(db_url)
    init_db(engine)
    yield make_session_factory(engine)
    engine.dispose()

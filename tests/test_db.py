"""Database URL handling for local SQLite and Railway Postgres."""

import pytest

from app.db import make_engine, normalize_database_url


@pytest.mark.parametrize("url", ["postgres://u:p@host:5432/db", "postgresql://u:p@host:5432/db"])
def test_postgres_urls_use_psycopg(url):
    assert normalize_database_url(url) == "postgresql+psycopg://u:p@host:5432/db"


def test_other_urls_unchanged():
    assert normalize_database_url("sqlite:///./ndr.db") == "sqlite:///./ndr.db"
    assert normalize_database_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"


def test_engine_uses_pre_ping(db_url):
    engine = make_engine(db_url)
    assert engine.pool._pre_ping is True
    engine.dispose()


def test_postgres_engine_loads_psycopg_driver():
    engine = make_engine("postgresql://u:p@localhost:5432/db")  # no connection is opened
    assert engine.dialect.driver == "psycopg"

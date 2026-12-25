"""Shared test fixtures: a fresh SQLite database file per test, and the real app on a fake TMS."""

import pytest
from fastapi.testclient import TestClient

from app.agent import ChatAgent
from app.db import init_db, make_engine, make_session_factory
from app.main import app
from app.settings import Settings
from app.tenants import TenantClients
from tests.fakes import FakeTms
from tests.helpers import fake_client_kwargs


@pytest.fixture
def db_url(tmp_path):
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def session_factory(db_url):
    engine = make_engine(db_url)
    init_db(engine)
    yield make_session_factory(engine)
    engine.dispose()


@pytest.fixture
def open_app(db_url):
    """Returns a function that starts the app. Extra keywords change the settings."""
    opened = []

    def _open(enabled=True, fake=None, **overrides):
        values = {"database_url": db_url, "tms_base_url": "https://tms.test", "tms_api_key": "",
                  "phone_hash_salt": "salt", "poll_enabled": False, "poll_interval_seconds": 300,
                  "poll_page_delay_seconds": 4, "poll_per_page": 100, "eval_enabled": enabled, **overrides}
        app.state.settings = Settings(**values)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        clients = TenantClients("https://tms.test", **fake_client_kwargs(fake or FakeTms()))
        app.state.clients = clients
        app.state.agent = ChatAgent(app.state.session_factory, clients, "salt")
        return client

    yield _open
    for client in opened:
        client.__exit__(None, None, None)
    del app.state.settings

"""The two eval endpoints, on the real FastAPI app with a fake TMS."""

import pytest
from fastapi.testclient import TestClient

from app.agent import ChatAgent
from app.main import app
from app.settings import Settings
from app.tenants import TenantClients
from tests.fakes import FakeTms
from tests.helpers import fake_client_kwargs


@pytest.fixture
def open_app(db_url):
    """Returns a function that starts the app with eval on or off."""
    opened = []

    def _open(enabled=True, fake=None):
        app.state.settings = Settings(database_url=db_url, tms_base_url="https://tms.test", tms_api_key="",
                                      phone_hash_salt="salt", poll_enabled=False, poll_interval_seconds=300,
                                      poll_page_delay_seconds=4, poll_per_page=100, eval_enabled=enabled)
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


START = {"awb": "AWB1", "tms_api_key": "key"}


def test_exact_shapes_and_write_before_reply(open_app):
    fake = FakeTms()
    client = open_app(fake=fake)
    started = client.post("/api/eval/conversations", json=START).json()
    assert set(started) == {"conversation_id", "messages"}
    assert [set(message) for message in started["messages"]] == [{"text"}]
    url = f"/api/eval/conversations/{started['conversation_id']}/messages"
    client.post(url, json={"text": "I never ordered this"})
    assert fake.posts() == []
    answer = client.post(url, json={"text": "yes"}).json()
    assert set(answer) == {"messages"} and "Done" in answer["messages"][0]["text"]
    assert fake.shipments["AWB1"]["status"] == "RTO_CONFIRMED"
    client.post(url, json={"text": "STOP"})
    assert client.post(url, json={"text": "hi"}).json() == {"messages": []}


def test_disabled_by_default(open_app):
    client = open_app(enabled=False)
    assert client.post("/api/eval/conversations", json=START).status_code == 404
    assert client.post("/api/eval/conversations/1/messages", json={"text": "hi"}).status_code == 404


def test_unknown_awb_and_conversation(open_app):
    client = open_app()
    assert client.post("/api/eval/conversations", json={**START, "awb": "NOPE"}).status_code == 404
    assert client.post("/api/eval/conversations/99/messages", json={"text": "hi"}).status_code == 404


def test_tms_down(open_app):
    assert open_app(fake=FakeTms(default="500")).post("/api/eval/conversations", json=START).status_code == 503

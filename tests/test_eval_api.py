"""The two eval endpoints, on the real FastAPI app with a fake TMS."""

from app.models import ChatInfo
from tests.fakes import FakeTms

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


def test_eval_endpoints_cannot_touch_demo_or_pilot_chats(open_app):
    client = open_app(tms_api_key="own-key")
    client.post("/demo", data={"reason": "COD_NOT_READY", "language": "en"})
    assert client.post("/api/eval/conversations/1/messages", json={"text": "hi"}).status_code == 404


def test_old_chat_without_chat_info_still_works(open_app):
    client = open_app()
    started = client.post("/api/eval/conversations", json=START).json()
    with client.app.state.session_factory() as session:
        session.delete(session.get(ChatInfo, int(started["conversation_id"])))
        session.commit()
    url = f"/api/eval/conversations/{started['conversation_id']}/messages"
    assert client.post(url, json={"text": "hello"}).json()["messages"]

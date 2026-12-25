"""Home, demo chats and the customer's chat page."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import repository
from app.limits import VisitorLimit
from app.main import app
from app.models import ChatInfo, Conversation, Event
from tests.fakes import FakeTms

DEMO = {"reason": "CUSTOMER_NOT_REACHABLE", "language": "en"}


def start_demo(client, **changes):
    """Create a demo chat. Returns its URL."""
    response = client.post("/demo", data={**DEMO, **changes}, follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"]


def test_home(open_app):
    page = open_app().get("/")
    assert 'href="/console"' in page.text and 'action="/demo"' in page.text
    assert "script-src 'self'" in page.headers["content-security-policy"]


def test_demo_chat_uses_the_agent(open_app):
    fake = FakeTms()
    client = open_app(fake=fake, tms_api_key="own-key")
    url = start_demo(client)
    assert "Plum parcel" in client.get(url).text
    client.post(f"{url}/messages", data={"text": "I never ordered this"})
    client.post(f"{url}/messages", data={"text": "yes"})
    assert fake.shipments["DLVS1"]["status"] == "RTO_CONFIRMED"
    assert "Done" in client.get(f"{url}/messages").text
    with app.state.session_factory() as session:
        assert session.scalar(select(ChatInfo.source)) == "demo"


def test_demo_language(open_app):
    client = open_app(tms_api_key="own-key")
    assert "Namaste" in client.get(start_demo(client, language="hinglish")).text
    assert "வணக்கம்" in client.get(start_demo(client, language="ta")).text


def test_stop_in_one_demo_does_not_silence_the_next(open_app):
    client = open_app(tms_api_key="own-key")
    client.post(f"{start_demo(client)}/messages", data={"text": "STOP"})
    assert "Plum parcel" in client.get(start_demo(client)).text


def test_demo_limit_per_hour(open_app):
    fake = FakeTms()
    client = open_app(fake=fake, tms_api_key="own-key", demo_limit_per_hour=2)
    start_demo(client)
    start_demo(client)
    assert client.post("/demo", data=DEMO).status_code == 429
    assert fake.sandbox_count == 2
    with app.state.session_factory() as session:
        session.scalars(select(Conversation)).first().started_at -= timedelta(hours=2)
        session.commit()
    start_demo(client)


def test_demo_errors(open_app):
    assert open_app().post("/demo", data=DEMO).status_code == 503  # no TMS key
    client = open_app(fake=FakeTms(default="500"), tms_api_key="own-key")
    assert client.post("/demo", data=DEMO).status_code == 503
    assert client.post("/demo", data={**DEMO, "reason": "nonsense"}).status_code == 422


def test_wrong_token(open_app):
    client = open_app(tms_api_key="own-key")
    start_demo(client)
    for path in ("/chat/1", "/chat/1/messages"):
        assert client.get(path).status_code == 404
    assert client.post("/chat/1/messages", data={"text": "hi"}).status_code == 404


def test_no_customer_text_in_the_timeline(open_app):
    client = open_app(tms_api_key="own-key")
    client.post(f"{start_demo(client)}/messages", data={"text": "my secret 9876543210"})
    with app.state.session_factory() as session:
        assert not [e for e in session.scalars(select(Event)) if "secret" in (e.detail or "")]


# ---------- message limits ----------

def send(client, url, text="hello", visitor="1.1.1.1"):
    return client.post(f"{url}/messages", data={"text": text}, headers={"X-Real-IP": visitor})


def test_limit_per_demo_chat(open_app):
    client = open_app(tms_api_key="own-key", demo_messages_per_chat=2)
    url = start_demo(client, language="hinglish")
    assert [send(client, url, "kal shaam", f"1.1.1.{i}").status_code for i in range(3)] == [200, 200, 429]
    assert "dhanyavaad" in send(client, url, "kal shaam").json()["detail"]  # polite, in the chat's language
    with app.state.session_factory() as session:
        assert repository.count_customer_messages(session, 1) == 2  # refused messages are not saved
    assert send(client, start_demo(client)).status_code == 200  # a new demo chat works


def test_limit_per_visitor_counts_all_their_demo_chats(open_app):
    client = open_app(tms_api_key="own-key", demo_messages_per_visitor=2)
    first, second = start_demo(client), start_demo(client)
    assert send(client, first).status_code == send(client, second).status_code == 200
    refused = send(client, first)
    assert refused.status_code == 429 and "Thank you" in refused.json()["detail"]
    assert send(client, first, visitor="2.2.2.2").status_code == 200


@pytest.mark.parametrize("limit", ["demo_messages_per_chat", "demo_messages_per_visitor"])
def test_stop_works_after_the_limit(open_app, limit):
    fake = FakeTms()
    client = open_app(fake=fake, tms_api_key="own-key", **{limit: 1})
    url = start_demo(client)
    send(client, url)
    assert send(client, url, "STOP").status_code == 200
    assert fake.shipments["DLVS1"]["opted_out"]
    assert send(client, url, "STOP").status_code == 429  # already opted out: no endless rows


def test_real_customers_and_evals_are_not_limited(open_app):
    fake = FakeTms()
    client = open_app(fake=fake, tms_api_key="own-key", demo_messages_per_chat=1, demo_messages_per_visitor=1)
    url = start_demo(client)
    with app.state.session_factory() as session:
        session.scalars(select(ChatInfo)).one().source = "pilot"
        session.commit()
    assert [send(client, url).status_code for _ in range(4)] == [200] * 4
    chat = client.post("/api/eval/conversations", json={"awb": "AWB1", "tms_api_key": "k"}).json()["conversation_id"]
    path = f"/api/eval/conversations/{chat}/messages"
    assert [client.post(path, json={"text": "hi"}).status_code for _ in range(4)] == [200] * 4


def test_visitor_limit_ends_after_an_hour_and_forgets():
    now = [0]
    limit = VisitorLimit(2, clock=lambda: now[0])
    assert [limit.allow("a") for _ in range(3)] == [True, True, False]
    now[0] = 3600
    assert limit.allow("b") and list(limit._sent) == ["b"]
    assert limit.allow("a")

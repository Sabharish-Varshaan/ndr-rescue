"""Home, demo chats and the customer's chat page."""

from datetime import timedelta

from sqlalchemy import select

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

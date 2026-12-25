"""The console over HTTP: list, filters, conversation view, actions, metrics and escaping."""

from datetime import datetime, timedelta, timezone

import pytest

from app import console_data, repository
from app.console_data import Filters
from app.main import app
from app.models import ChatInfo, Conversation, TmsWrite
from tests.fakes import FakeTms
from tests.test_auth import CONSOLE, GOOD
from tests.test_web import start_demo

EVIL = "<script>alert(1)</script><img src=x onerror=alert(2)>"
START = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def desk_client(open_app):
    client = open_app(tms_api_key="own-key", **CONSOLE)
    client.post("/console/login", data=GOOD)
    return client


def test_actions_over_http(desk_client):
    url = start_demo(desk_client)
    api = "/api/console/chats/1"
    assert desk_client.post(f"{api}/reply", data={"text": "hi"}).status_code == 409
    assert desk_client.post(f"{api}/takeover").status_code == 200
    desk_client.post(f"{url}/messages", data={"text": "hello?"})
    assert desk_client.post(f"{api}/reply", data={"text": "Fatima here"}).status_code == 200
    page = desk_client.get(url).text
    assert "Fatima here" in page and "Team member" in page
    assert "With a person" in desk_client.get("/api/console/list?status=human").text
    desk_client.post(f"{url}/messages", data={"text": "STOP"})
    blocked = desk_client.post(f"{api}/reply", data={"text": "please wait"})
    assert blocked.status_code == 409 and "opted out" in blocked.json()["detail"]
    assert "please wait" not in desk_client.get(url).text
    assert desk_client.post("/api/console/chats/99/takeover").status_code == 404


def test_conversation_view_masks_the_phone(desk_client):
    start_demo(desk_client)
    page = desk_client.get("/console/chats/1").text
    assert "9876543210" not in page and "•••••• 3210" in page
    assert "NDR_RECEIVED" in page and "own-key" not in page
    assert desk_client.get("/console/chats/99").status_code == 404


def test_customer_text_is_escaped_everywhere(desk_client):
    url = start_demo(desk_client)
    desk_client.post("/api/console/chats/1/takeover")
    desk_client.post(f"{url}/messages", data={"text": EVIL})
    pages = [url, f"{url}/messages", "/console", "/api/console/list", "/console/chats/1", "/api/console/chats/1"]
    for path in pages:
        html = desk_client.get(path).text
        assert "&lt;script&gt;alert(1)" in html, path
        assert "<script>alert" not in html and "<img" not in html, path


def test_shipment_fields_and_filters_are_escaped(desk_client):
    add_chat("EVIL1", brand='"><script>alert(3)</script>')
    for path in ("/console", "/console/chats/1", '/console?brand="><script>alert(3)</script>'):
        assert "<script>alert" not in desk_client.get(path).text


def test_unknown_write_shows_check_again(open_app):
    fake = FakeTms()
    client = open_app(fake=fake, tms_api_key="own-key", **CONSOLE)
    client.post("/console/login", data=GOOD)
    url = start_demo(client)
    client.post(f"{url}/messages", data={"text": "I never ordered this"})
    fake.script = ["lose-response"] + ["500"] * 7
    client.post(f"{url}/messages", data={"text": "yes"})
    assert "Check again" in client.get("/api/console/chats/1").text
    assert "confirmed" in client.post("/api/console/chats/1/check-writes").json()["message"]
    assert "Check again" not in client.get("/api/console/chats/1").text


# ---------- list and metrics, on rows we write ourselves ----------

def add_chat(awb, source="pilot", writes=(), opened=True, brand="Plum", reason="COD_NOT_READY", language="en", **fields):
    """One chat that started at START. `writes` is a list of (action, minutes after the start)."""
    with app.state.session_factory() as session:
        repository.save_ndr(session, 1, {"awb": awb, "brand": brand, "reason_code": reason})
        chat, draft = repository.create_conversation(session, 1, awb, language, source=source or "eval")
        chat.started_at = START
        draft.needs_desk = fields.pop("needs_desk", False)
        for name, value in fields.items():
            setattr(chat, name, value)
        if opened:
            repository.add_message(session, chat, "agent", "Hello", "")
        for action, minutes in writes:
            session.add(TmsWrite(tenant_id=1, awb=awb, action=action, body={}, status="done",
                                 idempotency_key=f"{awb}-{action}", updated_at=START + timedelta(minutes=minutes)))
        session.flush()
        if source is None:  # a chat from before the chat_info table
            session.delete(session.get(ChatInfo, chat.id))
        session.commit()
        return chat.id


def metrics(source="live"):
    with app.state.session_factory() as session:
        return console_data.get_metrics(session, source)


def test_metrics_by_hand(desk_client):
    add_chat("M1", writes=[("reattempt", 10)])
    add_chat("M2", source="demo", writes=[("prepaid", 20)], state="opted_out", outcome="opt_out")  # a fix, then STOP
    add_chat("M3", writes=[("address", 30), ("rto", 90)])  # a fix that became a return
    add_chat("M4", needs_desk=True)
    add_chat("M5", opened=False, state="opted_out")  # never messaged
    add_chat("M6", source="eval", writes=[("reattempt", 999)])
    add_chat("M7", source=None, writes=[("reattempt", 999)])
    assert metrics() == {"contacted": 4, "resolved": 3, "rescued": 2, "rescued_percent": 50,
                         "median_seconds": 20 * 60, "needs_desk": 1, "opt_outs": 1}
    assert metrics("demo")["contacted"] == 1
    assert metrics("eval")["contacted"] == 2
    assert metrics("all")["contacted"] == 6
    page = desk_client.get("/console").text
    assert "Rescued (confirmed fixes)" in page and "50%" in page and "20 min" in page


def test_metrics_with_no_chats(desk_client):
    assert metrics()["rescued_percent"] is None and metrics()["median_seconds"] is None
    assert "No chats match" in desk_client.get("/console").text


def awbs(**filters):
    with app.state.session_factory() as session:
        return [row["chat"].awb for row in console_data.list_chats(session, Filters(**filters), 1)[0]]


def test_filters(desk_client):
    add_chat("F1", reason="ADDRESS_ISSUE", language="ta", brand="Mint")
    add_chat("F2", source="demo", needs_desk=True)
    add_chat("F3", state="done")
    add_chat("F4", human_takeover=True)
    add_chat("F5", source=None)
    assert awbs() == ["F4", "F3", "F2", "F1"]  # newest activity first, eval hidden
    assert awbs(reason="ADDRESS_ISSUE") == awbs(language="ta") == awbs(brand="Mint") == ["F1"]
    assert awbs(needs_desk="yes") == awbs(source="demo") == ["F2"]
    assert awbs(status="done") == ["F3"] and awbs(status="human") == ["F4"]
    assert awbs(source="eval") == ["F5"]
    with app.state.session_factory() as session:
        old = session.query(Conversation).filter_by(awb="F5").one().id
    assert desk_client.get(f"/console/chats/{old}").status_code == 200  # no chat_info row, no crash


def test_pages(desk_client):
    for number in range(30):
        add_chat(f"P{number}")
    first = desk_client.get("/api/console/list?reason=COD_NOT_READY").text
    assert "30 chats" in first and "Page 1 of 2" in first and first.count("<li><a") == 25
    assert "reason=COD_NOT_READY" in first.split('class="pager"')[1]  # the filter stays on the next page
    assert desk_client.get("/api/console/list?page_number=2").text.count("<li><a") == 5
    assert "Page 2 of 2" in desk_client.get("/api/console/list?page_number=99").text

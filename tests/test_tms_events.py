"""The TMS's own events in the console: labelled, cached, without the detail text, and never in the way."""

import asyncio
import logging
from datetime import datetime, timezone

import pytest

from app.models import Event
from app.tms_events import TmsTimeline, merge_timelines, read_events
from tests.fakes import FakeTms
from tests.test_auth import CONSOLE, GOOD
from tests.test_web import start_demo

SECRET = "Flat 7, Secret Street"
PIECE = "/api/console/chats/1"


def timeline(*names):
    return [{"at": "2026-12-25T18:51:38.977Z", "event": name, "detail": SECRET} for name in names]


class FakeClient:
    def __init__(self, answer, wait=0):
        self.answer, self.wait, self.calls = answer, wait, 0

    async def get_shipment(self, awb):
        self.calls += 1
        await asyncio.sleep(self.wait)
        if isinstance(self.answer, Exception):
            raise self.answer
        return {"timeline": self.answer}


@pytest.fixture
def desk(open_app):
    """A logged-in desk with one demo chat, whose parcel has events in the fake TMS."""
    fake = FakeTms()
    client = open_app(fake=fake, tms_api_key="own-key", **CONSOLE)
    client.post("/console/login", data=GOOD)
    start_demo(client)
    fake.shipments["DLVS1"] = {**fake._new_shipment("DLVS1"), "timeline": timeline("DELIVERY_FAILED")}
    return client, fake


def reads(fake):
    return [request for request in fake.requests if request.url.path == "/v1/shipments/DLVS1"]


def test_tms_events_are_shown_labelled_and_without_detail(desk, caplog):
    client, _ = desk
    caplog.set_level(logging.DEBUG)
    html = client.get(PIECE).text
    assert '<span class="badge">TMS</span> <strong>DELIVERY_FAILED</strong>' in html and "NDR_RECEIVED" in html
    timeline_html = html.split('<ol class="timeline">')[1]
    assert "Secret" not in timeline_html and "Secret" not in caplog.text


def test_page_opens_without_asking_and_refreshes_ask_once_a_minute(desk):
    client, fake = desk
    page = client.get("/console/chats/1")
    assert page.status_code == 200 and "Asking the TMS" in page.text and reads(fake) == []
    for _ in range(3):
        client.get(PIECE)
    assert len(reads(fake)) == 1


def test_page_works_when_the_tms_is_down(desk):
    client, fake = desk
    fake.default = "500"
    page = client.get(PIECE)
    assert page.status_code == 200 and "TMS is not answering" in page.text and "NDR_RECEIVED" in page.text


def test_unknown_chat_and_no_login(desk):
    client, fake = desk
    assert client.get("/api/console/chats/99").status_code == 404
    client.post("/console/logout")
    assert client.get(PIECE).status_code == 401 and reads(fake) == []


async def test_cache_ends_after_60_seconds_and_remembers_failures():
    now = [0]
    cache = TmsTimeline(clock=lambda: now[0])
    good, bad = FakeClient(timeline("DELIVERY_FAILED")), FakeClient(RuntimeError(SECRET))
    for second in (0, 59, 60):
        now[0] = second
        assert len(await cache.get(good, 1, "A")) == 1
        assert await cache.get(bad, 2, "A") is None  # another tenant's parcel has its own entry
    assert (good.calls, bad.calls) == (2, 2)


async def test_a_slow_tms_is_not_waited_for(caplog):
    assert await TmsTimeline(max_wait=0.01).get(FakeClient([], wait=30), 1, "A") is None
    assert await TmsTimeline().get(FakeClient(RuntimeError(SECRET)), 1, "A") is None
    assert "TimeoutError" in caplog.text and "Secret" not in caplog.text


def test_only_plain_event_names_are_kept():
    assert [name for _, name in read_events({"timeline": timeline("RTO_CONFIRMED", SECRET)})] == ["RTO_CONFIRMED", "OTHER"]
    assert read_events({}) == []


def test_both_timelines_in_order_of_time():
    ours = [Event(event="OLD", created_at=datetime(2026, 12, 25, 18, 0)), Event(event="NEW", created_at=datetime(2026, 12, 25, 19, 0))]
    assert [row["name"] for row in merge_timelines(ours, read_events({"timeline": timeline("DELIVERY_FAILED")}))] == [
        "OLD", "DELIVERY_FAILED", "NEW"]

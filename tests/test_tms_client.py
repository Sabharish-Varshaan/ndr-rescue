"""Tests for app/tms_client.py using an in-memory fake TMS (no network)."""

import json
import logging
import re

import httpx
import pytest

from app import tms_client
from app.tms_client import RateLimiter, TmsClient, TmsError, TmsUnknownOutcome, validate_pincode

API_KEY = "test-secret-key-123"
PHONE = "9876543210"
LINE1 = "Flat 7, Secret Street"


class FakeTms:
    """Pretends to be the TMS. `script` is a list of actions, one per request:
    "ok", "500", "timeout", "connect", "429", "429-no-header", or
    "lose-response" (a POST is saved, then the response is lost).
    When the script is empty, `default` is used."""

    def __init__(self, script=None, default="ok"):
        self.script = list(script or [])
        self.default = default
        self.requests = []
        self.saved_writes = {}  # idempotency key -> response body
        self.shipments = {"AWB1": self._new_shipment("AWB1")}
        self.ndrs = [{"ndr_id": f"N{i}", "awb": f"AWB{i}", "customer": {"phone": PHONE},
                      "address": {"line1": LINE1, "pincode": "400013"}} for i in range(1, 6)]

    @staticmethod
    def _new_shipment(awb):
        return {"awb": awb, "status": "NDR", "next_attempt": None, "opted_out": False,
                "payment_mode": "COD", "address": {"line1": LINE1, "city": "Mumbai", "pincode": "400013"},
                "timeline": []}

    def bookings(self, awb):
        return [e for e in self.shipments[awb]["timeline"] if e["event"] == "REATTEMPT_SCHEDULED"]

    def handler(self, request):
        self.requests.append(request)
        action = self.script.pop(0) if self.script else self.default
        if action == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if action == "connect":
            raise httpx.ConnectError("refused", request=request)
        if action == "500":
            return httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "boom"}})
        if action == "429":
            return httpx.Response(429, headers={"Retry-After": "7"})
        if action == "429-no-header":
            return httpx.Response(429)
        response = self.route(request)
        if action == "lose-response" and request.method == "POST":
            raise httpx.ReadTimeout("response lost", request=request)
        return response

    def route(self, request):
        path = request.url.path
        if request.method == "GET" and path == "/v1/ndr":
            awb = request.url.params.get("awb")
            if awb:
                return httpx.Response(200, json={"data": [n for n in self.ndrs if n["awb"] == awb]})
            page, per_page = int(request.url.params["page"]), int(request.url.params["per_page"])
            data = self.ndrs[(page - 1) * per_page: page * per_page]
            next_page = page + 1 if page * per_page < len(self.ndrs) else None
            return httpx.Response(200, json={"data": data, "page": page, "next_page": next_page})
        if request.method == "GET" and path.startswith("/v1/pincodes/"):
            return httpx.Response(200, json={"pincode": path.split("/")[-1], "valid": True, "serviceable": True})
        match = re.fullmatch(r"/v1/shipments/(\w+)(?:/reattempt)?", path)
        awb = match.group(1)
        if request.method == "GET":
            return httpx.Response(200, json=self.shipments[awb])
        key = request.headers["Idempotency-Key"]
        if key not in self.saved_writes:  # same key -> do nothing new, return the stored answer
            data = json.loads(request.content)
            shipment = self.shipments[awb]
            shipment["status"] = "REATTEMPT_SCHEDULED"
            shipment["next_attempt"] = {"date": data["date"], "slot": data["slot"]}
            shipment["timeline"].append({"event": "REATTEMPT_SCHEDULED"})
            self.saved_writes[key] = dict(shipment)
        return httpx.Response(200, json=self.saved_writes[key])


@pytest.fixture
def sleeps():
    return []


@pytest.fixture
def make_client(sleeps):
    async def fake_sleep(seconds):
        sleeps.append(seconds)

    def _make(fake, **kwargs):
        return TmsClient(API_KEY, "https://tms.test", transport=httpx.MockTransport(fake.handler),
                         limiter=RateLimiter(max_calls=1000), sleep=fake_sleep, **kwargs)

    return _make


# ---------- pincode ----------

@pytest.mark.parametrize("bad", ["012345", "12345", "40001a", "4000133", ""])
async def test_bad_pincode_rejected_without_calling_tms(make_client, bad):
    fake = FakeTms()
    client = make_client(fake)
    with pytest.raises(ValueError):
        await client.check_pincode(bad)
    assert fake.requests == []


def test_good_pincode_accepted():
    assert validate_pincode("400013") == "400013"


# ---------- retries ----------

async def test_500_then_success_retries_with_growing_wait(make_client, sleeps):
    fake = FakeTms(script=["500", "500"])
    shipment = await make_client(fake).get_shipment("AWB1")
    assert shipment["awb"] == "AWB1"
    assert len(fake.requests) == 3
    assert sleeps == [1.0, 2.0]


async def test_timeout_and_connection_error_are_retried(make_client):
    fake = FakeTms(script=["timeout", "connect"])
    await make_client(fake).get_shipment("AWB1")
    assert len(fake.requests) == 3


async def test_gives_up_after_max_retries(make_client):
    fake = FakeTms(default="500")
    with pytest.raises(TmsError) as info:
        await make_client(fake).get_shipment("AWB1")
    assert info.value.code == "SERVER_ERROR"
    assert len(fake.requests) == 4  # first try + 3 retries


async def test_4xx_is_not_retried(make_client):
    fake = FakeTms()
    fake.route = lambda request: httpx.Response(422, json={"error": {"code": "BAD_DATE", "message": "x"}})
    with pytest.raises(TmsError) as info:
        await make_client(fake).book_reattempt("AWB1", "2026-12-24", "morning", idempotency_key="k1")
    assert info.value.code == "BAD_DATE"
    assert len(fake.requests) == 1  # no retry, no read-back


# ---------- 429 ----------

async def test_429_waits_for_retry_after(make_client, sleeps):
    fake = FakeTms(script=["429"])
    await make_client(fake).get_shipment("AWB1")
    assert sleeps == [7.0]


async def test_429_without_retry_after_uses_default_wait(make_client, sleeps):
    fake = FakeTms(script=["429-no-header"])
    await make_client(fake).get_shipment("AWB1")
    assert sleeps == [5.0]


async def test_429_retries_are_capped(make_client, sleeps):
    fake = FakeTms(default="429")
    with pytest.raises(TmsError) as info:
        await make_client(fake).get_shipment("AWB1")
    assert info.value.code == "RATE_LIMITED"
    assert len(fake.requests) == 6  # first try + 5 retries, then stop
    assert sleeps == [7.0] * 5


# ---------- reads ----------

async def test_list_open_ndrs_fetches_every_page(make_client):
    fake = FakeTms()
    ndrs = await make_client(fake).list_open_ndrs(per_page=2)
    assert [n["ndr_id"] for n in ndrs] == ["N1", "N2", "N3", "N4", "N5"]
    assert len(fake.requests) == 3


async def test_get_ndr_returns_matching_ndr(make_client):
    fake = FakeTms()
    ndr = await make_client(fake).get_ndr("AWB3")
    assert ndr["ndr_id"] == "N3"
    assert fake.requests[0].url.params["awb"] == "AWB3"


async def test_get_ndr_returns_none_when_missing(make_client):
    assert await make_client(FakeTms()).get_ndr("NOPE") is None


# ---------- writes and idempotency ----------

async def test_write_requires_idempotency_key(make_client):
    with pytest.raises(ValueError):
        await make_client(FakeTms()).book_reattempt("AWB1", "2026-12-24", "morning", idempotency_key="")


async def test_lost_response_then_retry_gives_one_booking(make_client):
    fake = FakeTms(script=["lose-response", "lose-response"])
    shipment = await make_client(fake).book_reattempt("AWB1", "2026-12-24", "morning", idempotency_key="k1")
    assert shipment["status"] == "REATTEMPT_SCHEDULED"
    assert len(fake.requests) == 3
    assert {r.headers["Idempotency-Key"] for r in fake.requests} == {"k1"}  # same key every time
    assert len(fake.bookings("AWB1")) == 1


async def test_lost_response_every_time_is_confirmed_by_read_back(make_client):
    fake = FakeTms(default="lose-response")  # POSTs save but never answer; GETs work
    shipment = await make_client(fake).book_reattempt("AWB1", "2026-12-24", "morning", idempotency_key="k1")
    assert shipment["next_attempt"] == {"date": "2026-12-24", "slot": "morning"}
    assert fake.requests[-1].method == "GET"
    assert len(fake.bookings("AWB1")) == 1


async def test_read_back_with_wrong_slot_is_not_counted_as_saved(make_client):
    fake = FakeTms(script=["500"] * 4)  # every POST attempt fails, then the GET works
    fake.shipments["AWB1"].update(status="REATTEMPT_SCHEDULED",
                                  next_attempt={"date": "2026-12-24", "slot": "morning"})
    with pytest.raises(TmsError) as info:
        await make_client(fake).book_reattempt("AWB1", "2026-12-24", "evening", idempotency_key="k1")
    assert info.value.code == "SERVER_ERROR"
    assert not isinstance(info.value, TmsUnknownOutcome)


async def test_read_back_with_matching_date_and_slot_counts_as_saved(make_client):
    fake = FakeTms(script=["500"] * 4)
    fake.shipments["AWB1"].update(status="REATTEMPT_SCHEDULED",
                                  next_attempt={"date": "2026-12-24", "slot": "evening"})
    shipment = await make_client(fake).book_reattempt("AWB1", "2026-12-24", "evening", idempotency_key="k1")
    assert shipment["status"] == "REATTEMPT_SCHEDULED"


async def test_write_and_read_back_both_fail_gives_unknown_outcome(make_client):
    fake = FakeTms(default="500")
    with pytest.raises(TmsUnknownOutcome) as info:
        await make_client(fake).book_reattempt("AWB1", "2026-12-24", "morning", idempotency_key="k1")
    assert info.value.awb == "AWB1"
    assert info.value.idempotency_key == "k1"


# ---------- rate limiter ----------

def test_clients_with_same_key_share_one_limiter():
    tms_client._limiters.clear()
    a = TmsClient("key-A", "https://tms.test")
    b = TmsClient("key-A", "https://tms.test")
    c = TmsClient("key-B", "https://tms.test")
    assert a._limiter is b._limiter
    assert a._limiter is not c._limiter
    assert a._limiter.max_calls == 28


async def test_limiter_waits_when_window_is_full():
    now = [0.0]
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(max_calls=28, period=60.0, clock=lambda: now[0], sleep=fake_sleep)
    for _ in range(28):
        await limiter.acquire()
    assert waits == []
    await limiter.acquire()  # the 29th call must wait for the oldest to expire
    assert waits == [60.0]


# ---------- logging ----------

async def test_logs_never_contain_phone_address_key_or_pincode(make_client, caplog):
    caplog.set_level(logging.DEBUG, logger="app.tms_client")
    fake = FakeTms(script=["500"])
    client = make_client(fake)
    await client.list_open_ndrs(per_page=2)
    await client.check_pincode("400013")
    text = caplog.text
    assert "/pincodes/******" in text
    for secret in (PHONE, LINE1, API_KEY, "400013"):
        assert secret not in text

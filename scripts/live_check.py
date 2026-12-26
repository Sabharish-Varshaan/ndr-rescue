"""Check the deployed app: play 5 chats through the live eval endpoints and read the TMS after each.

    .venv/bin/python scripts/live_check.py https://your-app.up.railway.app

It makes its own fresh sandbox tenant, so it needs no key from you, and it never prints the key.
The live app must have EVAL_ENABLED=true.
"""

import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

TMS_URL = "https://d2fx6o52qv8n2b.cloudfront.net"
IST = timezone(timedelta(hours=5, minutes=30))
PINCODE = "400021"  # served by the TMS (see docs/tms-notes.md)


class CheckFailed(Exception):
    """Something was not as expected. The message is safe to print."""


def tms_call(client, method, path, **kwargs):
    """Call the TMS, waiting and retrying on 429, 5xx and network errors."""
    for attempt in range(6):
        try:
            response = client.request(method, path, **kwargs)
        except httpx.TransportError:
            time.sleep(2 * (attempt + 1))
            continue
        if response.status_code == 429 or response.status_code >= 500:
            time.sleep(float(response.headers.get("Retry-After", 2 * (attempt + 1))))
            continue
        if response.status_code >= 400:
            raise CheckFailed(f"TMS {method} {path} answered {response.status_code}")
        return response.json()
    raise CheckFailed(f"TMS {method} {path} kept failing")


def create_tenant():
    """Make a fresh sandbox tenant and return its API key."""
    with httpx.Client(base_url=TMS_URL, timeout=20) as client:
        body = tms_call(client, "POST", "/v1/sandbox/tenants", json={"name": "ndr-live-check"})
    key = body.get("api_key") or body.get("key")
    if not key:
        raise CheckFailed(f"no key in the new tenant, only the fields {sorted(body)}")
    return key


def next_working_day(today):
    """(Hinglish word, date) for tomorrow, or the day after when tomorrow is a Sunday."""
    for word, days in (("kal", 1), ("parso", 2)):
        day = today + timedelta(days=days)
        if day.weekday() != 6:
            return word, day.isoformat()


def make_chats(today=None):
    """(name, reason_code, language, customer messages, check on the final shipment)."""
    word, day = next_working_day(today or datetime.now(IST).date())

    def address_saved(shipment):
        address = shipment["address"]
        return (address.get("line1"), address.get("landmark"), address.get("pincode")) == ("House 14", "bus stop", PINCODE)

    return [
        ("Hinglish slot", "CUSTOMER_NOT_REACHABLE", "hi", [f"bhaiya {word} shaam ko bhej do", "haan sahi hai"],
         lambda s: s["status"] == "REATTEMPT_SCHEDULED" and s["next_attempt"] == {"date": day, "slot": "evening"}),
        ("Address, wrong pincode first", "ADDRESS_ISSUE", "en",
         [f"House 14, near bus stop, {PINCODE[:5]}", f"Sorry, it is {PINCODE}", "Yes, correct"], address_saved),
        ("Hindi prepaid", "COD_NOT_READY", "hi", ["क्या मैं ऑनलाइन भुगतान कर सकता हूँ?", "हाँ"],
         lambda s: s["payment_mode"] == "PREPAID_PENDING"),
        ("Tamil return", "CUSTOMER_REFUSED", "ta", ["எனக்கு வேண்டாம், திருப்பி அனுப்புங்கள்", "ஆம், சரி"],
         lambda s: s["status"] == "RTO_CONFIRMED"),
        ("STOP", "CUSTOMER_NOT_REACHABLE", "en", ["STOP"], lambda s: s["opted_out"] is True),
    ]


def app_call(app, path, body):
    """Call the live app and return its JSON."""
    try:
        response = app.post(path, json=body)
    except httpx.TransportError as error:
        raise CheckFailed(f"live app: {type(error).__name__}") from None
    if response.status_code != 200:
        hint = " (is EVAL_ENABLED=true?)" if response.status_code == 404 else ""
        raise CheckFailed(f"live app answered {response.status_code}{hint}")
    return response.json()


def events_of(tms, awb):
    """The shipment, and the names of its timeline events (never the details: they hold addresses)."""
    shipment = tms_call(tms, "GET", f"/v1/shipments/{awb}")
    return shipment, [event["event"] for event in shipment["timeline"]]


def play(app, tms, key, reason, language, turns, is_right):
    """Play one chat. Raises CheckFailed if anything is wrong."""
    awb = tms_call(tms, "POST", "/v1/sandbox/ndr",
                   json={"reason_code": reason, "language": language, "customer_name": "Live Check"})["awb"]
    _, before = events_of(tms, awb)
    chat = app_call(app, "/api/eval/conversations", {"awb": awb, "tms_api_key": key})
    if not chat["messages"]:
        raise CheckFailed("no opening message")
    path = f"/api/eval/conversations/{chat['conversation_id']}/messages"

    for number, text in enumerate(turns, 1):
        if number == len(turns) and events_of(tms, awb)[1] != before:
            raise CheckFailed("the TMS changed before the customer said yes")
        if not app_call(app, path, {"text": text})["messages"]:
            raise CheckFailed(f"no reply to message {number}")

    shipment, after = events_of(tms, awb)
    if len(after) != len(before) + 1:
        raise CheckFailed(f"expected exactly 1 write, the TMS shows {len(after) - len(before)}")
    if not is_right(shipment):
        raise CheckFailed(f"wrong result: status={shipment['status']}, next_attempt={shipment['next_attempt']}, "
                          f"payment_mode={shipment['payment_mode']}, opted_out={shipment['opted_out']}")
    if turns == ["STOP"] and app_call(app, path, {"text": "hello?"})["messages"]:
        raise CheckFailed("replied after STOP")


def main():
    if len(sys.argv) != 2 or not sys.argv[1].startswith("http"):
        sys.exit("Usage: scripts/live_check.py https://your-live-url")
    failed = 0
    try:
        key = create_tenant()
    except CheckFailed as error:
        sys.exit(f"FAIL  setup: {error}")
    with (httpx.Client(base_url=sys.argv[1].rstrip("/"), timeout=180) as app,
          httpx.Client(base_url=TMS_URL, timeout=20, headers={"Authorization": f"Bearer {key}"}) as tms):
        for name, reason, language, turns, is_right in make_chats():
            try:
                play(app, tms, key, reason, language, turns, is_right)
                print(f"PASS  {name}")
            except CheckFailed as error:
                failed += 1
                print(f"FAIL  {name}: {error}")
    print(f"\n{5 - failed}/5 passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

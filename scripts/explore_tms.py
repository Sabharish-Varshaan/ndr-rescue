"""Explore the Dellivery TMS sandbox API and print what it returns.

Run:  .venv/bin/python scripts/explore_tms.py
The API key is read from TMS_API_KEY in .env and is never printed.
"""

import json
import os
import re
import sys
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
from dotenv import load_dotenv

BASE_URL = "https://d2fx6o52qv8n2b.cloudfront.net"
SECONDS_BETWEEN_REQUESTS = 2.1  # 60 / 2.1 = about 28 requests a minute, under the 30 limit
MAX_RETRIES = 3
IST = timezone(timedelta(hours=5, minutes=30))

# Keys whose values are personal data and must never be printed.
SENSITIVE_KEYS = ("phone", "mobile", "address", "line1", "line2", "landmark", "name", "email")
# Indian mobile: optional +91, then 10 digits starting 6-9. Does not match dates.
PHONE_PATTERN = re.compile(r"(\+91[\s-]?)?\b[6-9]\d{9}\b")

last_request_time = 0.0


def mask(value):
    """Return a copy of the JSON with personal data replaced by '***'."""
    if isinstance(value, dict):
        masked = {}
        for key, item in value.items():
            is_sensitive = any(word in key.lower() for word in SENSITIVE_KEYS)
            if is_sensitive and isinstance(item, (str, int)):
                masked[key] = "***"
            else:
                masked[key] = mask(item)
        return masked
    if isinstance(value, list):
        return [mask(item) for item in value]
    if isinstance(value, str):
        return PHONE_PATTERN.sub("***", value)
    return value


def wait_for_rate_limit():
    """Sleep so that requests are at least SECONDS_BETWEEN_REQUESTS apart."""
    global last_request_time
    elapsed = time.monotonic() - last_request_time
    if elapsed < SECONDS_BETWEEN_REQUESTS:
        time.sleep(SECONDS_BETWEEN_REQUESTS - elapsed)
    last_request_time = time.monotonic()


def call(client, method, path, body=None, idempotency_key=None):
    """Send one request, retrying 5xx and 429. Writes reuse the same Idempotency-Key."""
    headers = {}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    for attempt in range(1, MAX_RETRIES + 2):  # first try + 3 retries
        wait_for_rate_limit()
        try:
            response = client.request(method, path, json=body, headers=headers)
        except httpx.TransportError as error:
            print(f"  attempt {attempt}: network error {type(error).__name__}")
            if attempt > MAX_RETRIES:
                raise
            time.sleep(2 ** attempt)
            continue

        if response.status_code == 429:
            wait = int(response.headers.get("Retry-After", "5"))
            print(f"  attempt {attempt}: 429 rate limited, waiting {wait}s")
            time.sleep(wait)
            continue
        if response.status_code >= 500 and attempt <= MAX_RETRIES:
            print(f"  attempt {attempt}: {response.status_code}, retrying")
            time.sleep(2 ** attempt)  # 2s, 4s, 8s
            continue
        return response
    return response


def show(title, response):
    """Print a step title, the status code and the masked JSON body."""
    print(f"\n=== {title} ===")
    print(f"{response.request.method} {response.request.url.path} -> {response.status_code}")
    try:
        print(json.dumps(mask(response.json()), indent=2, ensure_ascii=False))
    except ValueError:
        print(response.text[:500])


def next_valid_date(today):
    """Return the first date after today that is not a Sunday."""
    day = today + timedelta(days=1)
    while day.weekday() == 6:  # Monday is 0, Sunday is 6
        day += timedelta(days=1)
    return day


def next_sunday(today):
    """Return the next Sunday after today."""
    return today + timedelta(days=(6 - today.weekday()) or 7)


def create_test_ndr(client, label):
    """Create a sandbox NDR and return its AWB (or None if it failed)."""
    body = {"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en", "customer_name": "Test User"}
    response = call(client, "POST", "/v1/sandbox/ndr", body, idempotency_key=str(uuid.uuid4()))
    show(label, response)
    if response.status_code >= 400:
        return None
    data = response.json()
    return data.get("awb") or data.get("ndr", {}).get("awb")


def main():
    load_dotenv()
    api_key = os.getenv("TMS_API_KEY")
    if not api_key:
        sys.exit("TMS_API_KEY is missing from .env")

    headers = {"Authorization": f"Bearer {api_key}"}
    today_ist = datetime.now(IST).date()

    with httpx.Client(base_url=BASE_URL, headers=headers, timeout=15) as client:
        # 1. First page of open NDRs, 2 per page
        show("1. Open NDRs, page 1", call(client, "GET", "/v1/ndr?status=open&page=1&per_page=2"))

        # 2. Create a test NDR
        awb = create_test_ndr(client, "2. Create test NDR")
        if not awb:
            sys.exit("Could not create a test NDR; stopping.")

        # 3. Get that shipment
        show("3. Get shipment", call(client, "GET", f"/v1/shipments/{awb}"))

        # 4. One valid and one invalid pincode
        show("4a. Valid pincode", call(client, "GET", "/v1/pincodes/400013"))
        show("4b. Invalid pincode", call(client, "GET", "/v1/pincodes/12345"))

        # 5. Book the same re-attempt twice with ONE key, then read the shipment back
        key = str(uuid.uuid4())
        body = {"date": next_valid_date(today_ist).isoformat(), "slot": "morning", "note": "explore test"}
        show("5a. Re-attempt (first)", call(client, "POST", f"/v1/shipments/{awb}/reattempt", body, key))
        show("5b. Re-attempt (same key)", call(client, "POST", f"/v1/shipments/{awb}/reattempt", body, key))
        show("5c. Shipment after re-attempt", call(client, "GET", f"/v1/shipments/{awb}"))

        # 6. Sunday re-attempt on a second test NDR
        awb2 = create_test_ndr(client, "6a. Create second test NDR")
        if awb2:
            sunday = next_sunday(today_ist)
            body = {"date": sunday.isoformat(), "slot": "morning", "note": "sunday test"}
            print(f"\n(today IST is {today_ist:%a %Y-%m-%d}; trying Sunday {sunday})")
            show("6b. Sunday re-attempt", call(client, "POST", f"/v1/shipments/{awb2}/reattempt", body, str(uuid.uuid4())))


if __name__ == "__main__":
    main()

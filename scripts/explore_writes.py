"""Try each write endpoint once on a fresh sandbox NDR and show what changes.

Run:  .venv/bin/python scripts/explore_writes.py
Reuses the helpers in explore_tms.py (rate limit, retries, masking).
"""

import os
import sys
import uuid

import httpx
from dotenv import load_dotenv

from explore_tms import BASE_URL, call, create_test_ndr, mask, show

# (label, path suffix, body) for each write we want to check.
WRITES = [
    ("address", "address", {"line1": "Flat 2, Test Building", "landmark": "Near test park",
                            "city": "Mumbai", "pincode": "400013"}),
    ("prepaid", "payment-mode", {"mode": "prepaid"}),
    ("rto", "rto", {"reason": "explore test"}),
    ("opt-out", "opt-out", {}),
]


def changed_fields(before, after):
    """Return {field: (before, after)} for top-level shipment fields that changed."""
    changes = {}
    for key in sorted(set(before) | set(after)):
        if key == "timeline":
            continue
        if before.get(key) != after.get(key):
            changes[key] = (mask(before.get(key)), mask(after.get(key)))
    return changes


def main():
    load_dotenv()
    api_key = os.getenv("TMS_API_KEY")
    if not api_key:
        sys.exit("TMS_API_KEY is missing from .env")

    headers = {"Authorization": f"Bearer {api_key}"}
    with httpx.Client(base_url=BASE_URL, headers=headers, timeout=15) as client:
        for label, suffix, body in WRITES:
            awb = create_test_ndr(client, f"Create NDR for {label}")
            if not awb:
                continue
            before = call(client, "GET", f"/v1/shipments/{awb}").json()
            response = call(client, "POST", f"/v1/shipments/{awb}/{suffix}", body, str(uuid.uuid4()))
            show(f"{label}: write", response)
            after = call(client, "GET", f"/v1/shipments/{awb}").json()
            print(f"--- {label}: changed fields ---")
            for key, (old, new) in changed_fields(before, after).items():
                print(f"  {key}: {mask({key: old})[key]} -> {mask({key: new})[key]}")
            new_events = after.get("timeline", [])[len(before.get("timeline", [])):]
            print(f"  new timeline events: {mask(new_events)}")


if __name__ == "__main__":
    main()

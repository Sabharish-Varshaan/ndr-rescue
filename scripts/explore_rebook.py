"""Re-attempt an already scheduled shipment with a NEW key and a different slot.

Run:  .venv/bin/python scripts/explore_rebook.py
Question: does the TMS replace the booking, add a second one, or reject it?
"""

import os
import sys
import uuid
from datetime import datetime

import httpx
from dotenv import load_dotenv

from explore_tms import BASE_URL, IST, call, create_test_ndr, mask, next_valid_date, show


def main():
    load_dotenv()
    api_key = os.getenv("TMS_API_KEY")
    if not api_key:
        sys.exit("TMS_API_KEY is missing from .env")

    day = next_valid_date(datetime.now(IST).date()).isoformat()
    headers = {"Authorization": f"Bearer {api_key}"}
    with httpx.Client(base_url=BASE_URL, headers=headers, timeout=15) as client:
        awb = create_test_ndr(client, "Create NDR")
        path = f"/v1/shipments/{awb}/reattempt"
        show("1. Book morning", call(client, "POST", path, {"date": day, "slot": "morning", "note": "first"},
                                    str(uuid.uuid4())))
        show("2. Book evening, new key", call(client, "POST", path, {"date": day, "slot": "evening", "note": "second"},
                                              str(uuid.uuid4())))
        shipment = call(client, "GET", f"/v1/shipments/{awb}").json()
        print("\n=== 3. Result ===")
        print("next_attempt:", shipment.get("next_attempt"))
        print("timeline:", mask(shipment.get("timeline")))


if __name__ == "__main__":
    main()

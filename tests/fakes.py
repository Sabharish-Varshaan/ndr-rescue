"""An in-memory fake TMS for tests, plugged into httpx with MockTransport."""

import json
import re

import httpx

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
        self.unserviceable = set()  # pincodes the TMS does not serve
        self.sandbox_count = 0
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
        if request.method == "POST" and path == "/v1/sandbox/ndr":
            data = json.loads(request.content)
            self.sandbox_count += 1
            return httpx.Response(201, json={
                "ndr_id": f"S{self.sandbox_count}", "awb": f"DLVS{self.sandbox_count}", "brand": "Plum",
                "reason_code": data["reason_code"], "payment_mode": "COD", "cod_amount": 500,
                "customer": {"name": data["customer_name"], "phone": PHONE, "preferred_language": data["language"]},
                "address": {"line1": LINE1, "city": "Mumbai", "pincode": "400013"}})
        if request.method == "GET" and path.startswith("/v1/pincodes/"):
            pincode = path.split("/")[-1]
            return httpx.Response(200, json={"pincode": pincode, "valid": True,
                                             "serviceable": pincode not in self.unserviceable})
        match = re.fullmatch(r"/v1/shipments/(\w+)(?:/([\w-]+))?", path)
        awb, action = match.group(1), match.group(2)
        shipment = self.shipments.setdefault(awb, self._new_shipment(awb))
        if request.method == "GET":
            return httpx.Response(200, json=shipment)
        key = request.headers["Idempotency-Key"]
        if key not in self.saved_writes:  # same key -> do nothing new, return the stored answer
            self.apply_write(shipment, action, json.loads(request.content))
            self.saved_writes[key] = dict(shipment)
        return httpx.Response(200, json=self.saved_writes[key])

    @staticmethod
    def apply_write(shipment, action, data):
        """Change the shipment the way the sandbox does (see docs/tms-notes.md)."""
        if action == "reattempt":
            shipment["status"] = "REATTEMPT_SCHEDULED"
            shipment["next_attempt"] = {"date": data["date"], "slot": data["slot"]}
            shipment["timeline"].append({"event": "REATTEMPT_SCHEDULED"})
        elif action == "address":
            shipment["address"] = dict(data)
            shipment["timeline"].append({"event": "ADDRESS_UPDATED"})
        elif action == "payment-mode":
            shipment["payment_mode"] = "PREPAID_PENDING"
            shipment["timeline"].append({"event": "PAYMENT_LINK_SENT"})
        elif action == "rto":
            shipment["status"] = "RTO_CONFIRMED"
            shipment["timeline"].append({"event": "RTO_CONFIRMED"})
        elif action == "opt-out":
            shipment["opted_out"] = True
            shipment["timeline"].append({"event": "CUSTOMER_OPTED_OUT"})

    def posts(self):
        return [r for r in self.requests if r.method == "POST"]

"""A small async client for the Dellivery TMS API.

- One shared rate limiter per API key (28 calls a minute, under the 30 limit).
- Retries timeouts, connection errors and 5xx with growing waits.
- Waits for Retry-After on 429 (a capped number of times).
- Every write needs an idempotency key, reused on every retry.
- If a write still fails, reads the shipment back to check if it was saved.
- Logs only method, path (pincode masked), status and attempt number.
"""

import asyncio
import collections
import hashlib
import logging
import re
import time

import httpx

logger = logging.getLogger(__name__)

PINCODE_PATTERN = re.compile(r"^[1-9]\d{5}$")  # 6 digits, not starting with 0
PINCODE_IN_PATH = re.compile(r"/pincodes/[^/?]+")


class TmsError(Exception):
    """The TMS call failed. `retryable` is True for network/5xx/429 failures,
    where the write may still have been saved on the server."""

    def __init__(self, status_code, code, message, retryable=False):
        super().__init__(f"{status_code} {code}")  # not the message: the TMS may repeat an address in it
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable


class TmsUnknownOutcome(TmsError):
    """The write failed AND the read-back failed, so we do not know if it was saved.
    Never tell the customer it is done. Retry later with the SAME idempotency key."""

    def __init__(self, awb, idempotency_key):
        super().__init__(None, "UNKNOWN_OUTCOME", f"could not confirm write for {awb}", retryable=True)
        self.awb = awb
        self.idempotency_key = idempotency_key


class RateLimiter:
    """Allows at most `max_calls` calls in any `period` seconds (sliding window)."""

    def __init__(self, max_calls=28, period=60.0, clock=time.monotonic, sleep=asyncio.sleep):
        self.max_calls = max_calls
        self.period = period
        self._clock = clock
        self._sleep = sleep
        self._calls = collections.deque()  # times of recent calls, oldest first
        self._lock = asyncio.Lock()

    async def acquire(self):
        """Wait until a call is allowed, then record it."""
        async with self._lock:
            while True:
                now = self._clock()
                while self._calls and now - self._calls[0] >= self.period:
                    self._calls.popleft()
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return
                await self._sleep(self.period - (now - self._calls[0]))


_limiters = {}


def get_limiter(api_key):
    """Return the one RateLimiter shared by every client using this API key."""
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    if key_hash not in _limiters:
        _limiters[key_hash] = RateLimiter()
    return _limiters[key_hash]


def validate_pincode(pincode):
    """Return the pincode if it is 6 digits not starting with 0, else raise ValueError."""
    pincode = str(pincode).strip()
    if not PINCODE_PATTERN.match(pincode):
        raise ValueError("pincode must be 6 digits and not start with 0")
    return pincode


def _safe_path(path):
    """Hide the pincode in a URL path before logging it."""
    return PINCODE_IN_PATH.sub("/pincodes/******", path)


def _require_key(idempotency_key):
    if not idempotency_key:
        raise ValueError("an idempotency_key is required for every write")


class TmsClient:
    def __init__(self, api_key, base_url, *, max_retries=3, base_delay=1.0,
                 max_429_retries=5, default_retry_after=5.0,
                 limiter=None, transport=None, sleep=asyncio.sleep):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_429_retries = max_429_retries
        self.default_retry_after = default_retry_after
        self._limiter = limiter or get_limiter(api_key)
        self._sleep = sleep
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10.0,
            transport=transport,
        )

    async def close(self):
        await self._http.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        await self.close()

    # ---------- core request loop ----------

    def _retry_after_seconds(self, response):
        """Read Retry-After as seconds, or use the default if missing or unreadable."""
        try:
            return float(response.headers["Retry-After"])
        except (KeyError, ValueError):
            return self.default_retry_after

    async def _request(self, method, path, json=None, params=None, idempotency_key=None):
        """Send one logical request with rate limiting and retries. Returns the JSON body."""
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        safe = _safe_path(path)
        failures = 0      # timeouts, connection errors, 5xx
        rate_limited = 0  # 429s
        attempt = 0

        while True:
            attempt += 1
            await self._limiter.acquire()
            try:
                response = await self._http.request(method, path, json=json, params=params, headers=headers)
            except httpx.TransportError as error:  # includes timeouts and connection errors
                failures += 1
                logger.warning("TMS %s %s -> %s (attempt %d)", method, safe, type(error).__name__, attempt)
                if failures > self.max_retries:
                    raise TmsError(None, "NETWORK_ERROR", type(error).__name__, retryable=True) from error
                await self._sleep(self.base_delay * 2 ** (failures - 1))
                continue

            logger.info("TMS %s %s -> %d (attempt %d)", method, safe, response.status_code, attempt)

            if response.status_code == 429:
                rate_limited += 1
                if rate_limited > self.max_429_retries:
                    raise TmsError(429, "RATE_LIMITED", "too many 429 responses", retryable=True)
                await self._sleep(self._retry_after_seconds(response))
                continue

            if response.status_code >= 500:
                failures += 1
                if failures > self.max_retries:
                    raise TmsError(response.status_code, "SERVER_ERROR", "TMS server error", retryable=True)
                await self._sleep(self.base_delay * 2 ** (failures - 1))
                continue

            if response.status_code >= 400:
                try:
                    error = response.json()["error"]
                    code, message = error.get("code"), error.get("message")
                except (ValueError, KeyError, TypeError):
                    code, message = "HTTP_ERROR", "request rejected"
                raise TmsError(response.status_code, code, message)

            return response.json()

    async def _write_then_verify(self, path, body, idempotency_key, awb, was_saved):
        """POST a write. If it fails in a way where it MAY have saved, read the
        shipment back and return it if `was_saved(shipment)` is True."""
        _require_key(idempotency_key)
        try:
            return await self._request("POST", path, json=body, idempotency_key=idempotency_key)
        except TmsError as error:
            if not error.retryable:
                raise  # a 4xx like BAD_DATE: the TMS rejected it, nothing saved
            try:
                shipment = await self.get_shipment(awb)
            except TmsError as read_error:
                raise TmsUnknownOutcome(awb, idempotency_key) from read_error
            if was_saved(shipment):
                logger.info("TMS write to %s confirmed by read-back", _safe_path(path))
                return shipment
            raise

    # ---------- reads ----------

    async def get_shipment(self, awb):
        return await self._request("GET", f"/v1/shipments/{awb}")

    async def get_ndr(self, awb):
        """Return the NDR for one AWB, or None if there is none."""
        body = await self._request("GET", "/v1/ndr", params={"awb": awb})
        data = body.get("data") or []
        return data[0] if data else None

    async def get_ndr_page(self, page, per_page=50):
        """Fetch one page of open NDRs. Returns {data, page, next_page, ...}."""
        return await self._request("GET", "/v1/ndr", params={"status": "open", "page": page, "per_page": per_page})

    async def list_open_ndrs(self, per_page=50):
        """Fetch every page of open NDRs until next_page is null."""
        ndrs = []
        page = 1
        while page is not None:
            body = await self.get_ndr_page(page, per_page)
            ndrs.extend(body["data"])
            page = body.get("next_page")
        return ndrs

    async def check_pincode(self, pincode):
        """Validate locally first, then ask the TMS. Returns {pincode, valid, serviceable}."""
        pincode = validate_pincode(pincode)
        return await self._request("GET", f"/v1/pincodes/{pincode}")

    # ---------- sandbox ----------

    async def create_sandbox_ndr(self, reason_code, language, customer_name, *, idempotency_key):
        """Create a test NDR for the demo page. Returns the NDR object."""
        body = {"reason_code": reason_code, "language": language, "customer_name": customer_name}
        return await self._request("POST", "/v1/sandbox/ndr", json=body, idempotency_key=idempotency_key)

    # ---------- writes ----------

    async def book_reattempt(self, awb, date, slot, note="", *, idempotency_key):
        """Book a re-attempt. `date` is an ISO string like '2026-12-24'."""
        body = {"date": date, "slot": slot, "note": note}

        def was_saved(shipment):
            booked = shipment.get("next_attempt") or {}
            return (shipment.get("status") == "REATTEMPT_SCHEDULED"
                    and booked.get("date") == date and booked.get("slot") == slot)

        return await self._write_then_verify(f"/v1/shipments/{awb}/reattempt", body, idempotency_key, awb, was_saved)

    async def update_address(self, awb, line1, landmark, city, pincode, *, idempotency_key):
        pincode = validate_pincode(pincode)
        body = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}

        def was_saved(shipment):
            address = shipment.get("address") or {}
            return address.get("line1") == line1 and address.get("pincode") == pincode

        return await self._write_then_verify(f"/v1/shipments/{awb}/address", body, idempotency_key, awb, was_saved)

    async def switch_to_prepaid(self, awb, *, idempotency_key):
        def was_saved(shipment):
            return shipment.get("payment_mode") in ("PREPAID_PENDING", "PREPAID")

        return await self._write_then_verify(f"/v1/shipments/{awb}/payment-mode", {"mode": "prepaid"},
                                             idempotency_key, awb, was_saved)

    async def mark_rto(self, awb, reason, *, idempotency_key):
        def was_saved(shipment):
            return shipment.get("status") == "RTO_CONFIRMED"

        return await self._write_then_verify(f"/v1/shipments/{awb}/rto", {"reason": reason},
                                             idempotency_key, awb, was_saved)

    async def opt_out(self, awb, *, idempotency_key):
        def was_saved(shipment):
            return shipment.get("opted_out") is True

        return await self._write_then_verify(f"/v1/shipments/{awb}/opt-out", {}, idempotency_key, awb, was_saved)

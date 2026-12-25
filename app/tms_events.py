"""The TMS's own timeline events for one parcel, shown to the desk next to ours.

We keep only the name and the time of an event. The TMS also sends a "detail" text that can hold
an address, so it is never read, saved, shown or logged.
"""

import asyncio
import logging
import re
import time
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
CACHE_SECONDS = 60
MAX_WAIT_SECONDS = 3  # a slow TMS may hold up one refresh of the page for this long, not more


def _as_utc(value):
    """SQLite forgets the time zone, so a time without one is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def read_events(shipment):
    """[(time, name)] from the TMS's answer."""
    events = []
    for item in shipment.get("timeline") or []:
        name = str(item.get("event"))
        if not re.fullmatch(r"[A-Z_]{1,50}", name):
            name = "OTHER"  # not a plain event name, so it could be free text
        events.append((_as_utc(datetime.fromisoformat(item["at"])), name))
    return events


class TmsTimeline:
    """Remembers each answer for a minute, because an open page refreshes every few seconds."""

    def __init__(self, clock=time.monotonic, max_wait=MAX_WAIT_SECONDS):
        self._clock = clock
        self._max_wait = max_wait
        self._cache = {}  # (tenant id, awb) -> (time we asked, events or None)

    async def get(self, client, tenant_id, awb):
        """The TMS events, or None if the TMS did not answer. A failure is remembered too,
        so a TMS that is down is asked once a minute, not at every refresh."""
        now = self._clock()
        self._cache = {key: value for key, value in self._cache.items() if now - value[0] < CACHE_SECONDS}
        if (tenant_id, awb) not in self._cache:
            try:
                events = read_events(await asyncio.wait_for(client.get_shipment(awb), self._max_wait))
            except Exception as error:  # whatever goes wrong, the desk still gets its page
                logger.warning("TMS timeline not available: %s", type(error).__name__)
                events = None
            self._cache[tenant_id, awb] = (self._clock(), events)
        return self._cache[tenant_id, awb][1]


def merge_timelines(our_events, tms_events):
    """One list for the page, oldest first. TMS events have no detail."""
    ours = [{"time": _as_utc(event.created_at), "source": "", "name": event.event, "detail": event.detail or ""}
            for event in our_events]
    theirs = [{"time": when, "source": "TMS", "name": name, "detail": ""} for when, name in tms_events or []]
    return sorted(ours + theirs, key=lambda row: row["time"])

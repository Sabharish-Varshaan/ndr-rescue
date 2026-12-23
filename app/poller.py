"""Background poller: saves open NDRs from the TMS for every tenant, without duplicates.

It fetches one page at a time and waits between pages, so it uses only part of the
28-a-minute budget and leaves room for customer replies on the same key.
"""

import asyncio
import logging

from sqlalchemy import select

from app import repository
from app.models import TmsTenant
from app.tms_client import TmsError

logger = logging.getLogger(__name__)


def _save_page(session_factory, tenant_id, ndrs):
    """Save one page of NDRs. Returns how many were new."""
    with session_factory() as session:
        return sum(repository.save_ndr(session, tenant_id, ndr) for ndr in ndrs)


async def poll_tenant(session_factory, client, tenant_id, per_page=100, page_delay=4.0, sleep=asyncio.sleep):
    """Fetch every page for one tenant. Returns how many new shipments were saved."""
    new_count = 0
    page = 1
    while page is not None:
        body = await client.get_ndr_page(page, per_page)
        # Database work runs in a thread so it does not block the server.
        new_count += await asyncio.to_thread(_save_page, session_factory, tenant_id, body["data"])
        page = body.get("next_page")
        if page is not None:
            await sleep(page_delay)
    return new_count


async def poll_once(session_factory, clients, per_page=100, page_delay=4.0, sleep=asyncio.sleep):
    """Poll every tenant once. One tenant failing does not stop the others."""
    with session_factory() as session:
        tenants = list(session.scalars(select(TmsTenant)))
    total = 0
    for tenant in tenants:
        try:
            total += await poll_tenant(session_factory, clients.get(tenant), tenant.id, per_page, page_delay, sleep)
        except TmsError as error:
            logger.warning("poll failed for tenant %d: %s", tenant.id, error.code)
    logger.info("poll finished: %d new shipments", total)
    return total


async def run_poller(session_factory, clients, settings):
    """Poll forever, every poll_interval_seconds. Stopped by cancelling the task."""
    while True:
        try:
            await poll_once(session_factory, clients, settings.poll_per_page, settings.poll_page_delay_seconds)
        except Exception:
            logger.exception("poller crashed; will try again next round")
        await asyncio.sleep(settings.poll_interval_seconds)

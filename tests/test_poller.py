"""Poller tests: saving open NDRs without duplicates, and leaving rate-limit room."""

from sqlalchemy import func, select

from app import repository
from app.models import Event, Shipment
from app.poller import poll_once, poll_tenant
from app.tenants import TenantClients
from tests.fakes import FakeTms
from tests.helpers import fake_client_kwargs, make_fake_client, no_sleep


def count(session_factory, model):
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(model))


async def test_polling_twice_creates_no_duplicates(session_factory):
    fake = FakeTms()  # 5 NDRs
    with session_factory() as session:
        repository.get_or_create_tenant(session, "tenant-key")
    clients = TenantClients("https://tms.test", **fake_client_kwargs(fake))

    first = await poll_once(session_factory, clients, per_page=2, sleep=no_sleep)
    second = await poll_once(session_factory, clients, per_page=2, sleep=no_sleep)

    assert (first, second) == (5, 0)
    assert count(session_factory, Shipment) == 5
    assert count(session_factory, Event) == 5  # one NDR_RECEIVED each, not two
    await clients.close_all()


async def test_poller_waits_between_pages(session_factory):
    fake = FakeTms()  # 5 NDRs, 2 per page -> 3 pages, 2 waits
    waits = []

    async def record_sleep(seconds):
        waits.append(seconds)

    with session_factory() as session:
        tenant = repository.get_or_create_tenant(session, "tenant-key")
    client = make_fake_client(fake)
    await poll_tenant(session_factory, client, tenant.id, per_page=2, page_delay=4.0, sleep=record_sleep)
    assert waits == [4.0, 4.0]  # 4 s apart = at most 15 poll calls a minute


async def test_same_awb_for_two_tenants_is_two_shipments(session_factory):
    fake = FakeTms()
    with session_factory() as session:
        repository.get_or_create_tenant(session, "key-A")
        repository.get_or_create_tenant(session, "key-B")
    clients = TenantClients("https://tms.test", **fake_client_kwargs(fake))
    await poll_once(session_factory, clients, per_page=10, sleep=no_sleep)
    assert count(session_factory, Shipment) == 10
    # each tenant's requests used its own key
    keys = {r.headers["Authorization"] for r in fake.requests}
    assert keys == {"Bearer key-A", "Bearer key-B"}
    await clients.close_all()


async def test_only_our_own_tenant_is_polled(session_factory):
    fake = FakeTms()
    with session_factory() as session:
        own = repository.get_or_create_tenant(session, "own-key")
        repository.get_or_create_tenant(session, "eval-key")
    clients = TenantClients("https://tms.test", **fake_client_kwargs(fake))
    await poll_once(session_factory, clients, per_page=10, sleep=no_sleep, only_tenant_id=own.id)
    assert {r.headers["Authorization"] for r in fake.requests} == {"Bearer own-key"}
    await clients.close_all()

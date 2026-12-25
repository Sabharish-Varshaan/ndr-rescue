"""Outreach: a limited number of backlog chats, and one chat for every later NDR."""

from sqlalchemy import func, select

from app import repository
from app.agent import ChatAgent
from app.models import Conversation, Message, OutreachStart
from app.outreach import start_outreach
from app.poller import poll_once
from app.tenants import TenantClients
from tests.fakes import FakeTms
from tests.helpers import fake_client_kwargs, no_sleep


def setup(session_factory, fake=None):
    clients = TenantClients("https://tms.test", **fake_client_kwargs(fake or FakeTms()))
    with session_factory() as session:
        tenant_id = repository.get_or_create_tenant(session, "key").id
    return clients, ChatAgent(session_factory, clients, "salt"), tenant_id


def save(session_factory, tenant_id, *awbs, phone=None):
    with session_factory() as session:
        for awb in awbs:
            repository.save_ndr(session, tenant_id, {"awb": awb, "reason_code": "COD_NOT_READY",
                                                     "customer": {"phone": phone}})


def chats(session_factory):
    with session_factory() as session:
        return list(session.scalars(select(Conversation.awb).order_by(Conversation.id)))


async def test_backlog_limit_is_a_total_and_new_ndrs_always_get_a_chat(session_factory):
    _, agent, tenant_id = setup(session_factory)
    save(session_factory, tenant_id, "A", "B", "C", "D")
    for _ in range(3):
        await start_outreach(session_factory, agent, tenant_id, limit=2)
    assert chats(session_factory) == ["A", "B"]
    save(session_factory, tenant_id, "E", "F", "G")
    for _ in range(2):
        await start_outreach(session_factory, agent, tenant_id, limit=2)
    assert chats(session_factory) == ["A", "B", "E", "F", "G"]


async def test_customer_who_said_stop_gets_no_opening(session_factory):
    _, agent, tenant_id = setup(session_factory)
    save(session_factory, tenant_id, "A", phone="9876543210")
    with session_factory() as session:
        repository.add_opt_out(session, tenant_id, "+91 98765 43210", "salt")
    await start_outreach(session_factory, agent, tenant_id, limit=5)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Message)) == 0


async def test_poller_starts_outreach_only_after_a_complete_poll(session_factory):
    fake = FakeTms(script=["ok"] + ["500"] * 4)  # page 1 works, page 2 keeps failing
    clients, agent, _ = setup(session_factory, fake)

    async def after_poll(tenant_id):
        await start_outreach(session_factory, agent, tenant_id, limit=3)

    await poll_once(session_factory, clients, per_page=2, sleep=no_sleep, after_poll=after_poll)
    assert chats(session_factory) == []
    await poll_once(session_factory, clients, per_page=2, sleep=no_sleep, after_poll=after_poll)
    assert len(chats(session_factory)) == 3
    with session_factory() as session:
        assert session.scalar(select(OutreachStart.last_backlog_id)) == 5

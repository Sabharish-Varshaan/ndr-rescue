"""Outreach: open a chat for each NDR the poller saved. Runs after every complete poll."""

import asyncio
import logging

from sqlalchemy import exists, func, select

from app.models import ChatInfo, Conversation, OutreachStart, Shipment

logger = logging.getLogger(__name__)


def backlog_end(session, tenant_id):
    """The id of the last backlog shipment. Decided once, after the first complete poll, and then kept."""
    start = session.get(OutreachStart, tenant_id)
    if start is None:
        newest = session.scalar(select(func.max(Shipment.id)).where(Shipment.tenant_id == tenant_id)) or 0
        start = OutreachStart(tenant_id=tenant_id, last_backlog_id=newest)
        session.add(start)
        session.commit()
    return start.last_backlog_id


def shipments_to_contact(session, tenant_id, limit):
    """AWBs without a chat: every new one, plus old backlog ones until `limit` backlog chats exist in total."""
    end = backlog_end(session, tenant_id)
    same_shipment = (Conversation.tenant_id == Shipment.tenant_id) & (Conversation.awb == Shipment.awb)
    opened = session.scalar(
        select(func.count()).select_from(Shipment).join(Conversation, same_shipment)
        .join(ChatInfo, ChatInfo.conversation_id == Conversation.id)
        .where(Shipment.tenant_id == tenant_id, Shipment.id <= end, ChatInfo.source == "pilot"))
    no_chat = (select(Shipment.awb).where(Shipment.tenant_id == tenant_id, ~exists().where(same_shipment))
               .order_by(Shipment.id))
    new = session.scalars(no_chat.where(Shipment.id > end)).all()
    backlog = session.scalars(no_chat.where(Shipment.id <= end).limit(max(0, limit - opened))).all()
    return [*new, *backlog]


async def start_outreach(session_factory, agent, tenant_id, limit):
    """Open the chats. The agent itself skips customers who opted out. Returns how many were handled."""
    with session_factory() as session:
        awbs = shipments_to_contact(session, tenant_id, limit)
    for awb in awbs:
        await agent.start_conversation(tenant_id, awb, source="pilot")
        await asyncio.sleep(0)  # let waiting customer messages run in between
    if awbs:
        logger.info("outreach: %d chats opened", len(awbs))
    return len(awbs)

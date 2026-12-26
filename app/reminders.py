"""One reminder when a customer goes quiet, and after the same wait again: the desk.

"Sending" a message means saving a row, so the reminder and its "already sent" mark are
saved in ONE commit. After a restart we see either both or neither, and never send twice.
"""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import func, or_, select

from app.models import ChatDraft, ChatInfo, Conversation, Message, utcnow

logger = logging.getLogger(__name__)
CHECK_EVERY_SECONDS = 60


def find_quiet_chats(session, wait_minutes, conversation_id=None):
    """Ids of pilot and demo chats where our message is the last one and it is older than the wait.
    Eval chats, and chats that are closed, done, opted out, taken over or already flagged, are left out."""
    last = (select(func.max(Message.id)).where(Message.conversation_id == Conversation.id)
            .correlate(Conversation).scalar_subquery())  # correlate: use the outer query's conversation row
    query = (
        select(Conversation.id)
        .join(ChatInfo, ChatInfo.conversation_id == Conversation.id)  # no row means an old eval chat: left out
        .join(ChatDraft, ChatDraft.conversation_id == Conversation.id)
        .join(Message, Message.id == last)
        .where(ChatInfo.source.in_(("pilot", "demo")),
               Conversation.state.in_(("open", "confirming")),
               Conversation.human_takeover.is_(False),
               ChatDraft.needs_desk.is_(False),
               or_(ChatDraft.action.is_(None), ChatDraft.action != "opt_out"),  # we asked "stop messages?": do not push
               Message.sender != "customer",
               Message.created_at <= utcnow() - timedelta(minutes=wait_minutes))
        .order_by(Conversation.id))
    if conversation_id is not None:
        query = query.where(Conversation.id == conversation_id)
    return list(session.scalars(query))


async def follow_up(agent, conversation_id, wait_minutes):
    """Remind one quiet customer, or flag the desk if we already reminded them."""
    async with agent.open_turn(conversation_id) as turn:
        # Look again now that we hold the lock: the customer or the desk may have acted since.
        if not find_quiet_chats(turn.session, wait_minutes, conversation_id):
            return
        if agent.is_blocked(turn):  # said STOP in another chat
            turn.conversation.state = "opted_out"
            turn.log("REMINDER_SKIPPED", "customer opted out")
        elif turn.conversation.reminder_sent_at is None:
            turn.conversation.reminder_sent_at = utcnow()
            turn.say("reminder", brand=turn.shipment.brand or "")
        else:
            turn.flag_desk("no reply after the reminder")
        agent.finish(turn)  # one commit for the message, the mark and the timeline


async def check_reminders(session_factory, agent, wait_minutes):
    """One round over all quiet chats. One broken chat does not stop the others."""
    with session_factory() as session:
        quiet = find_quiet_chats(session, wait_minutes)
    for conversation_id in quiet:
        try:
            await follow_up(agent, conversation_id, wait_minutes)
        except Exception:
            logger.exception("reminder failed for conversation %d", conversation_id)
        await asyncio.sleep(0)


async def run_reminders(session_factory, agent, wait_minutes):
    """Check every minute, forever. Stopped by cancelling the task."""
    while True:
        try:
            await check_reminders(session_factory, agent, wait_minutes)
        except Exception:
            logger.exception("reminder round crashed; will try again")
        await asyncio.sleep(CHECK_EVERY_SECONDS)

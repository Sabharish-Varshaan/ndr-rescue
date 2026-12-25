"""Read-only database queries for the console: the chat list, one chat, and the metrics."""

import statistics
from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select

from app import repository
from app.models import ChatDraft, ChatInfo, Conversation, Event, Message, Shipment, TmsWrite

PER_PAGE = 25
STATUSES = {"open": "Open", "confirming": "Waiting for yes", "done": "Fix saved", "human": "With a person",
            "closed": "Closed", "opted_out": "Opted out"}
SOURCES = {"live": "Pilot + demo", "pilot": "Pilot", "demo": "Demo", "eval": "Eval", "all": "All"}
SOURCE = func.coalesce(ChatInfo.source, "eval")  # no chat_info row = a chat from before that table = eval
SAME_SHIPMENT = and_(Shipment.tenant_id == Conversation.tenant_id, Shipment.awb == Conversation.awb)
FIXES = ("reattempt", "address", "prepaid")


@dataclass
class Filters:
    status: str = ""
    reason: str = ""
    language: str = ""
    brand: str = ""
    needs_desk: str = ""
    source: str = "live"


def status_of(conversation):
    """One word for the status column. A takeover hides the bot's own state, except after STOP."""
    if conversation.human_takeover and conversation.state != "opted_out":
        return "human"
    return conversation.state


def _source_is(source):
    """The WHERE part for the source filter. An unknown value falls back to pilot + demo."""
    if source == "all":
        return True
    if source in ("pilot", "demo", "eval"):
        return SOURCE == source
    return SOURCE.in_(("pilot", "demo"))


def _conditions(filters):
    conditions = [_source_is(filters.source)]
    if filters.status == "human":
        conditions += [Conversation.human_takeover.is_(True), Conversation.state != "opted_out"]
    elif filters.status:
        conditions += [Conversation.state == filters.status,
                       or_(Conversation.human_takeover.is_(False), Conversation.state == "opted_out")]
    if filters.reason:
        conditions.append(Shipment.reason_code == filters.reason)
    if filters.language:
        conditions.append(Conversation.language == filters.language)
    if filters.brand:
        conditions.append(Shipment.brand == filters.brand)
    if filters.needs_desk:
        conditions.append(ChatDraft.needs_desk.is_(filters.needs_desk == "yes"))
    return conditions


def _chats(*columns):
    """SELECT ... FROM conversations with their draft, shipment and (maybe missing) chat_info."""
    return (select(*columns).select_from(Conversation)
            .join(ChatDraft, ChatDraft.conversation_id == Conversation.id)
            .join(Shipment, SAME_SHIPMENT)
            .outerjoin(ChatInfo, ChatInfo.conversation_id == Conversation.id))


def list_chats(session, filters, page):
    """One page of chats, latest activity first. Returns (rows, total, page, number of pages)."""
    conditions = _conditions(filters)
    total = session.scalar(_chats(func.count()).where(*conditions))
    pages = max(1, -(-total // PER_PAGE))  # division rounded up
    page = min(max(1, page), pages)
    last = (select(Message.conversation_id, func.max(Message.id).label("message_id"))
            .group_by(Message.conversation_id).subquery())
    query = (_chats(Conversation, ChatDraft, Shipment, SOURCE.label("source"), Message)
             .outerjoin(last, last.c.conversation_id == Conversation.id)
             .outerjoin(Message, Message.id == last.c.message_id)
             .where(*conditions)
             .order_by(func.coalesce(Message.id, 0).desc(), Conversation.id.desc())
             .limit(PER_PAGE).offset((page - 1) * PER_PAGE))
    rows = [{"chat": chat, "draft": draft, "shipment": shipment, "source": source, "last": message,
             "status": status_of(chat)} for chat, draft, shipment, source, message in session.execute(query)]
    return rows, total, page, pages


def list_brands(session):
    """Brands that have a chat, for the filter."""
    return session.scalars(select(Shipment.brand).join(Conversation, SAME_SHIPMENT)
                           .where(Shipment.brand.is_not(None)).distinct().order_by(Shipment.brand)).all()


def get_chat(session, conversation_id, salt):
    """Everything for the conversation view, or None."""
    chat = session.get(Conversation, conversation_id)
    if chat is None:
        return None
    draft = session.get(ChatDraft, conversation_id)
    shipment = repository.get_shipment(session, chat.tenant_id, chat.awb)
    info = session.get(ChatInfo, conversation_id)  # None for old chats
    return {
        "chat": chat, "draft": draft, "shipment": shipment, "status": status_of(chat),
        "source": info.source if info else "eval", "token": info.token if info else None,
        "blocked": repository.is_blocked(session, shipment, draft.stop_per_shipment, salt),
        "open_writes": repository.open_writes(session, chat.tenant_id, chat.awb),
        "messages": session.scalars(select(Message).where(Message.conversation_id == conversation_id)
                                    .order_by(Message.id)).all(),
        "events": session.scalars(select(Event).where(Event.tenant_id == chat.tenant_id, Event.awb == chat.awb)
                                  .order_by(Event.id)).all(),
    }


def get_metrics(session, source):
    """The numbers at the top of the console. Each shipment counts once, with its latest chat.

    Fixes come from tms_writes, not from conversation.outcome, because a later STOP or
    discount question overwrites the outcome."""
    latest = {}
    for chat, needs_desk in session.execute(_chats(Conversation, ChatDraft.needs_desk).where(_source_is(source))
                                            .order_by(Conversation.id)):
        latest[chat.tenant_id, chat.awb] = (chat, needs_desk)
    messaged = set(session.scalars(select(Message.conversation_id).where(Message.sender != "customer").distinct()))
    writes = {}
    for write in session.scalars(select(TmsWrite).where(TmsWrite.status == "done", TmsWrite.action != "opt_out")
                                 .order_by(TmsWrite.updated_at, TmsWrite.id)):
        writes.setdefault((write.tenant_id, write.awb), []).append(write)

    contacted = resolved = rescued = 0
    seconds = []
    for key, (chat, _) in latest.items():
        if chat.id not in messaged:
            continue
        contacted += 1
        confirmed = [write for write in writes.get(key, []) if write.updated_at >= chat.started_at]
        if confirmed:
            resolved += 1
            rescued += confirmed[-1].action in FIXES
            seconds.append((confirmed[0].updated_at - chat.started_at).total_seconds())
    return {
        "contacted": contacted,
        "resolved": resolved,
        "rescued": rescued,
        "rescued_percent": round(100 * rescued / contacted) if contacted else None,
        "median_seconds": statistics.median(seconds) if seconds else None,
        "needs_desk": sum(needs_desk for _, needs_desk in latest.values()),
        "opt_outs": sum(chat.outcome == "opt_out" for chat, _ in latest.values()),
    }

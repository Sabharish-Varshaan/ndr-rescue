"""Small database helpers. Each function takes a Session and does one job."""

import hashlib
import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import ChatDraft, ChatInfo, Conversation, Event, Message, OptOut, Shipment, TmsTenant, TmsWrite, utcnow


# ---------- tenants ----------

def hash_key(api_key):
    return hashlib.sha256(api_key.encode()).hexdigest()


def get_or_create_tenant(session, api_key):
    """Find the tenant for this API key, or create it."""
    key_hash = hash_key(api_key)
    tenant = session.scalar(select(TmsTenant).where(TmsTenant.key_hash == key_hash))
    if tenant is None:
        tenant = TmsTenant(key=api_key, key_hash=key_hash)
        session.add(tenant)
        session.commit()
    return tenant


# ---------- shipments and events ----------

def add_event(session, tenant_id, awb, event, detail=None):
    """Append one timeline event. Events are never updated or deleted."""
    session.add(Event(tenant_id=tenant_id, awb=awb, event=event, detail=detail))


def count_ai_calls(session):
    """AI calls in the last 24 hours. Counted in the database, so a restart does not reset the limit."""
    return session.scalar(select(func.count()).select_from(Event)
                          .where(Event.event == "AI_CALL", Event.created_at > utcnow() - timedelta(hours=24)))


def save_ndr(session, tenant_id, ndr):
    """Save one NDR from the TMS feed. Returns True if new, False if we already had it."""
    exists = session.scalar(select(Shipment.id).where(Shipment.tenant_id == tenant_id,
                                                      Shipment.awb == ndr["awb"]))
    if exists:
        return False
    customer = ndr.get("customer") or {}
    address = ndr.get("address") or {}
    session.add(Shipment(
        tenant_id=tenant_id,
        awb=ndr["awb"],
        ndr_id=ndr.get("ndr_id"),
        brand=ndr.get("brand"),
        reason_code=ndr.get("reason_code"),
        courier_remark=ndr.get("courier_remark"),
        payment_mode=ndr.get("payment_mode"),
        cod_amount=ndr.get("cod_amount"),
        customer_name=customer.get("name"),
        customer_phone=customer.get("phone"),
        preferred_language=customer.get("preferred_language"),
        address_line1=address.get("line1"),
        landmark=address.get("landmark"),
        city=address.get("city"),
        pincode=address.get("pincode"),
    ))
    add_event(session, tenant_id, ndr["awb"], "NDR_RECEIVED", ndr.get("reason_code"))
    try:
        session.commit()
    except IntegrityError:  # the poller and a demo saved the same NDR at the same moment
        session.rollback()
        return False
    return True


def get_shipment(session, tenant_id, awb):
    return session.scalar(select(Shipment).where(Shipment.tenant_id == tenant_id, Shipment.awb == awb))


# ---------- conversations ----------

def create_conversation(session, tenant_id, awb, language, stop_per_shipment=False, source="pilot"):
    """Create a conversation, its empty draft and its secret chat link."""
    conversation = Conversation(tenant_id=tenant_id, awb=awb, language=language, state="open")
    session.add(conversation)
    session.flush()  # gives the conversation its id
    draft = ChatDraft(conversation_id=conversation.id, details={}, misses=0, needs_desk=False,
                      stop_per_shipment=stop_per_shipment)
    session.add(draft)
    session.add(ChatInfo(conversation_id=conversation.id, token=secrets.token_urlsafe(16), source=source))
    return conversation, draft


def chat_source(session, conversation_id):
    """pilot, demo or eval. Chats from before the chat_info table have no row, and they were all evals."""
    info = session.get(ChatInfo, conversation_id)
    return info.source if info else "eval"


def find_chat_id(session, token):
    """The conversation behind a chat link, or None."""
    return session.scalar(select(ChatInfo.conversation_id).where(ChatInfo.token == token))


def add_message(session, conversation, sender, text, event_detail):
    """Save the full text in `messages`; the timeline gets only the message id and a safe label."""
    message = Message(conversation_id=conversation.id, sender=sender, text=text)
    session.add(message)
    session.flush()
    add_event(session, conversation.tenant_id, conversation.awb, f"{sender.upper()}_MESSAGE",
              f"message_id={message.id} {event_detail}".strip())


def count_customer_messages(session, conversation_id):
    return session.scalar(select(func.count()).select_from(Message)
                          .where(Message.conversation_id == conversation_id, Message.sender == "customer"))


# ---------- opt-outs ----------

def hash_phone(phone, salt):
    """Salted SHA-256 of the last 10 digits, so '+91 98765 43210' and '9876543210' match."""
    digits = re.sub(r"\D", "", phone)[-10:]
    return hashlib.sha256((salt + digits).encode()).hexdigest()


def add_opt_out(session, tenant_id, phone, salt):
    phone_hash = hash_phone(phone, salt)
    if not is_opted_out(session, tenant_id, phone, salt):
        session.add(OptOut(tenant_id=tenant_id, phone_hash=phone_hash))
        session.commit()


def is_opted_out(session, tenant_id, phone, salt):
    phone_hash = hash_phone(phone, salt)
    return session.scalar(select(OptOut.id).where(OptOut.tenant_id == tenant_id,
                                                  OptOut.phone_hash == phone_hash)) is not None


def shipment_opted_out(session, tenant_id, awb):
    """True if the customer said STOP in a chat about this shipment."""
    return session.scalar(select(Event.id).where(Event.tenant_id == tenant_id, Event.awb == awb,
                                                 Event.event == "OPTED_OUT").limit(1)) is not None


def is_blocked(session, shipment, stop_per_shipment, salt):
    """True if nobody may message this customer. Every send checks this: bot, human and reminder."""
    if shipment_opted_out(session, shipment.tenant_id, shipment.awb):
        return True
    if stop_per_shipment or not shipment.customer_phone:
        return False
    return is_opted_out(session, shipment.tenant_id, shipment.customer_phone, salt)


# ---------- TMS writes ----------

def latest_write(session, tenant_id, awb, action):
    """The most recent write for this shipment and action, or None."""
    return session.scalar(
        select(TmsWrite)
        .where(TmsWrite.tenant_id == tenant_id, TmsWrite.awb == awb, TmsWrite.action == action)
        .order_by(TmsWrite.id.desc())
        .limit(1)
    )


def open_writes(session, tenant_id, awb):
    """Writes with no known result: "unknown", or "pending" because the server stopped halfway."""
    return list(session.scalars(
        select(TmsWrite)
        .where(TmsWrite.tenant_id == tenant_id, TmsWrite.awb == awb, TmsWrite.status.in_(("pending", "unknown")))
        .order_by(TmsWrite.id)))


def create_write(session, tenant_id, awb, action, body):
    """Save a new pending write with a fresh key. Committed BEFORE calling the TMS."""
    write = TmsWrite(tenant_id=tenant_id, awb=awb, action=action, body=body,
                     idempotency_key=str(uuid.uuid4()), status="pending")
    session.add(write)
    session.commit()
    return write


def finish_write(session, write, status, error_code=None):
    write.status = status
    write.error_code = error_code
    session.commit()

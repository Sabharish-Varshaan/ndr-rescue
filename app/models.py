"""Database tables."""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utcnow():
    return datetime.now(timezone.utc)


class TmsTenant(Base):
    """One row per TMS API key. `key` is secret: never log or show it."""
    __tablename__ = "tms_tenants"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(Text)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def __repr__(self):
        return f"TmsTenant(id={self.id})"


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (UniqueConstraint("tenant_id", "awb"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tms_tenants.id"))
    awb: Mapped[str] = mapped_column(String(32))
    ndr_id: Mapped[str | None] = mapped_column(String(32))
    brand: Mapped[str | None] = mapped_column(String(100))
    reason_code: Mapped[str | None] = mapped_column(String(50))
    courier_remark: Mapped[str | None] = mapped_column(Text)
    payment_mode: Mapped[str | None] = mapped_column(String(30))
    cod_amount: Mapped[int | None] = mapped_column(Integer)
    customer_name: Mapped[str | None] = mapped_column(String(200))
    customer_phone: Mapped[str | None] = mapped_column(String(20))
    preferred_language: Mapped[str | None] = mapped_column(String(20))
    address_line1: Mapped[str | None] = mapped_column(Text)
    landmark: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    pincode: Mapped[str | None] = mapped_column(String(6))
    status: Mapped[str] = mapped_column(String(30), default="NDR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def __repr__(self):
        return f"Shipment(awb={self.awb!r}, status={self.status!r})"  # no personal data


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tms_tenants.id"))
    awb: Mapped[str] = mapped_column(String(32))
    language: Mapped[str | None] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(30), default="new")
    outcome: Mapped[str | None] = mapped_column(String(30))
    human_takeover: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatDraft(Base):
    """What we are agreeing with the customer right now. One row per conversation.
    A separate table, because create_all adds new tables but never new columns to an old one."""
    __tablename__ = "chat_drafts"
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    action: Mapped[str | None] = mapped_column(String(30))  # reattempt / address / prepaid / rto / opt_out
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    misses: Mapped[int] = mapped_column(Integer, default=0)  # messages in a row we did not understand
    needs_desk: Mapped[bool] = mapped_column(Boolean, default=False)
    # Eval chats check STOP per shipment, because all sandbox test NDRs share one phone number.
    stop_per_shipment: Mapped[bool] = mapped_column(Boolean, default=False)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (CheckConstraint("sender IN ('customer', 'agent', 'human')", name="ck_message_sender"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    sender: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Event(Base):
    """Per-shipment timeline. Append only: code only ever inserts rows here."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tms_tenants.id"))
    awb: Mapped[str] = mapped_column(String(32))
    event: Mapped[str] = mapped_column(String(50))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TmsWrite(Base):
    """One planned TMS write. Saved BEFORE calling the TMS so a restart reuses the key."""
    __tablename__ = "tms_writes"
    __table_args__ = (CheckConstraint("status IN ('pending', 'done', 'failed', 'unknown')", name="ck_write_status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tms_tenants.id"))
    awb: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(30))
    body: Mapped[dict] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    error_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OptOut(Base):
    """STOP list. Unique per tenant, because every sandbox key has a copy of the same customers."""
    __tablename__ = "opt_outs"
    __table_args__ = (UniqueConstraint("tenant_id", "phone_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tms_tenants.id"))
    phone_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatInfo(Base):
    """Chat link and origin. A new table, because create_all never adds columns to `conversations`.
    Chats from before this table have no row here: read them as source "eval"."""
    __tablename__ = "chat_info"
    __table_args__ = (CheckConstraint("source IN ('pilot', 'demo', 'eval')", name="ck_chat_source"),)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)  # secret part of the customer's chat link
    source: Mapped[str] = mapped_column(String(10))


class OutreachStart(Base):
    """Saved once per tenant, after the first complete poll. Shipments up to this id are the old backlog."""
    __tablename__ = "outreach_starts"
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tms_tenants.id"), primary_key=True)
    last_backlog_id: Mapped[int] = mapped_column(Integer)

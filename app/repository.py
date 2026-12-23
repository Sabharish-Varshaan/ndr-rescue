"""Small database helpers. Each function takes a Session and does one job."""

import hashlib
import re
import uuid

from sqlalchemy import select

from app.models import Event, OptOut, Shipment, TmsTenant, TmsWrite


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
    session.commit()
    return True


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


# ---------- TMS writes ----------

def latest_write(session, tenant_id, awb, action):
    """The most recent write for this shipment and action, or None."""
    return session.scalar(
        select(TmsWrite)
        .where(TmsWrite.tenant_id == tenant_id, TmsWrite.awb == awb, TmsWrite.action == action)
        .order_by(TmsWrite.id.desc())
        .limit(1)
    )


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

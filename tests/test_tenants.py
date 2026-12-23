"""Tenant tests: opt-outs are per tenant, keys are stored hashed for lookup and never shown."""

import pytest
from sqlalchemy.exc import IntegrityError

from app import repository
from app.models import OptOut

SALT = "test-salt"


def test_opt_out_is_per_tenant(session_factory):
    with session_factory() as session:
        a = repository.get_or_create_tenant(session, "key-A")
        b = repository.get_or_create_tenant(session, "key-B")
        repository.add_opt_out(session, a.id, "+91 98765 43210", SALT)
        assert repository.is_opted_out(session, a.id, "9876543210", SALT)      # same number, other format
        assert not repository.is_opted_out(session, b.id, "9876543210", SALT)  # other tenant unaffected


def test_opt_out_unique_per_tenant_and_phone(session_factory):
    with session_factory() as session:
        a = repository.get_or_create_tenant(session, "key-A")
        b = repository.get_or_create_tenant(session, "key-B")
        phone_hash = repository.hash_phone("9876543210", SALT)
        session.add_all([OptOut(tenant_id=a.id, phone_hash=phone_hash),
                         OptOut(tenant_id=b.id, phone_hash=phone_hash)])
        session.commit()  # same phone in two tenants is allowed
        session.add(OptOut(tenant_id=a.id, phone_hash=phone_hash))
        with pytest.raises(IntegrityError):
            session.commit()  # same phone twice in one tenant is not


def test_opt_out_stores_no_raw_phone(session_factory):
    with session_factory() as session:
        a = repository.get_or_create_tenant(session, "key-A")
        repository.add_opt_out(session, a.id, "9876543210", SALT)
        row = session.query(OptOut).one()
        assert "9876543210" not in row.phone_hash


def test_get_or_create_tenant_reuses_row_and_hides_key(session_factory):
    with session_factory() as session:
        first = repository.get_or_create_tenant(session, "secret-key-A")
        second = repository.get_or_create_tenant(session, "secret-key-A")
        assert first.id == second.id
        assert "secret-key-A" not in repr(first)

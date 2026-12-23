"""Tests for app/writes.py: which idempotency key is used, and when the TMS is called."""

import pytest
from sqlalchemy import select

from app import repository
from app.db import init_db, make_engine, make_session_factory
from app.models import TmsWrite
from app.tms_client import TmsError
from app.writes import WriteNotSettled, perform_write, send_write, start_write
from tests.fakes import FakeTms
from tests.helpers import make_fake_client

MORNING = {"date": "2026-12-24", "slot": "morning", "note": ""}
EVENING = {"date": "2026-12-24", "slot": "evening", "note": ""}


@pytest.fixture
def tenant_id(session_factory):
    with session_factory() as session:
        return repository.get_or_create_tenant(session, "tenant-key").id


async def test_pending_write_keeps_same_key_after_restart(db_url, tenant_id):
    fake = FakeTms()
    client = make_fake_client(fake)

    # Before the "crash": the write row is saved, but the TMS is never called.
    engine = make_engine(db_url)
    with make_session_factory(engine)() as session:
        write, _ = await start_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
        first_key = write.idempotency_key
    engine.dispose()

    # After the "restart": a brand-new engine and session on the same database file.
    engine = make_engine(db_url)
    init_db(engine)
    with make_session_factory(engine)() as session:
        write, already_done = await perform_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
    engine.dispose()

    assert write.idempotency_key == first_key
    assert not already_done
    assert [r.headers["Idempotency-Key"] for r in fake.posts()] == [first_key]


async def test_pending_same_body_reuses_key_without_calling_tms(session_factory, tenant_id):
    fake = FakeTms()
    client = make_fake_client(fake)
    with session_factory() as session:
        first, _ = await start_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
        second, _ = await start_write(session, client, tenant_id, "AWB1", "reattempt", dict(MORNING))
    assert first.idempotency_key == second.idempotency_key
    assert fake.requests == []


async def test_pending_different_body_settles_old_write_first(session_factory, tenant_id):
    fake = FakeTms()
    client = make_fake_client(fake)
    with session_factory() as session:
        old, _ = await start_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
        new, _ = await perform_write(session, client, tenant_id, "AWB1", "reattempt", EVENING)
        assert old.status == "done"  # settled with its own key
        assert new.status == "done"
    assert new.idempotency_key != old.idempotency_key
    assert [r.headers["Idempotency-Key"] for r in fake.posts()] == [old.idempotency_key, new.idempotency_key]
    assert fake.shipments["AWB1"]["next_attempt"]["slot"] == "evening"


async def test_unknown_old_write_that_stays_unknown_blocks_new_write(session_factory, tenant_id):
    fake = FakeTms(default="500")  # TMS fully down: write and read-back both fail
    client = make_fake_client(fake)
    with session_factory() as session:
        old = repository.create_write(session, tenant_id, "AWB1", "reattempt", MORNING)
        repository.finish_write(session, old, "unknown")
        with pytest.raises(WriteNotSettled):
            await start_write(session, client, tenant_id, "AWB1", "reattempt", EVENING)
        rows = session.scalars(select(TmsWrite)).all()
    assert len(rows) == 1  # no new write was started
    assert rows[0].status == "unknown"


async def test_done_same_body_is_already_done_and_skips_tms(session_factory, tenant_id):
    fake = FakeTms()
    client = make_fake_client(fake)
    with session_factory() as session:
        first, _ = await perform_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
        again, already_done = await perform_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
    assert already_done
    assert again.id == first.id
    assert len(fake.posts()) == 1


async def test_done_different_body_gets_new_key(session_factory, tenant_id):
    fake = FakeTms()
    client = make_fake_client(fake)
    with session_factory() as session:
        first, _ = await perform_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
        second, already_done = await perform_write(session, client, tenant_id, "AWB1", "reattempt", EVENING)
    assert not already_done
    assert second.idempotency_key != first.idempotency_key
    assert len(fake.posts()) == 2


async def test_failed_write_is_recorded_and_retry_gets_new_key(session_factory, tenant_id):
    fake = FakeTms(script=["500"] * 4)  # POST fails 4 times; read-back shows not saved
    client = make_fake_client(fake)
    with session_factory() as session:
        with pytest.raises(TmsError):
            await perform_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
        failed = repository.latest_write(session, tenant_id, "AWB1", "reattempt")
        assert failed.status == "failed"
        retry, _ = await perform_write(session, client, tenant_id, "AWB1", "reattempt", MORNING)
    assert retry.idempotency_key != failed.idempotency_key


async def test_unknown_outcome_is_recorded(session_factory, tenant_id):
    fake = FakeTms(default="500")
    client = make_fake_client(fake)
    with session_factory() as session:
        write = repository.create_write(session, tenant_id, "AWB1", "reattempt", MORNING)
        with pytest.raises(TmsError):
            await send_write(session, client, write)
        assert write.status == "unknown"

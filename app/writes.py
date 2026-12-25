"""Safe TMS writes: decide which idempotency key to use, then send and record the result.

Rules in start_write (latest write for the same tenant + awb + action):
- pending/unknown, same body      -> reuse that row and its key
- pending/unknown, different body -> settle the old write with its own key first, then a new key
- done, same body                 -> already done, do not call the TMS
- anything else                   -> new row, new key
"""

from app import repository
from app.tms_client import TmsError, TmsUnknownOutcome

OPEN_STATUSES = ("pending", "unknown")


class WriteNotSettled(Exception):
    """An older write for this shipment and action is still unknown, so we must not start a new one."""


def _call_tms(client, write):
    """Return the coroutine for this write's TMS call."""
    body, key, awb = write.body, write.idempotency_key, write.awb
    if write.action == "reattempt":
        return client.book_reattempt(awb, body["date"], body["slot"], body.get("note", ""), idempotency_key=key)
    if write.action == "address":
        return client.update_address(awb, body["line1"], body.get("landmark", ""), body["city"], body["pincode"],
                                     idempotency_key=key)
    if write.action == "prepaid":
        return client.switch_to_prepaid(awb, idempotency_key=key)
    if write.action == "rto":
        return client.mark_rto(awb, body["reason"], idempotency_key=key)
    if write.action == "opt_out":
        return client.opt_out(awb, idempotency_key=key)
    raise ValueError(f"unknown action {write.action!r}")


async def send_write(session, client, write):
    """Call the TMS with the write's own key and record done / failed / unknown."""
    try:
        await _call_tms(client, write)
    except TmsUnknownOutcome:
        repository.finish_write(session, write, "unknown", "UNKNOWN_OUTCOME")
        raise
    except TmsError as error:
        # Retries ran out but the read-back said "not saved", or the TMS rejected it (4xx).
        repository.finish_write(session, write, "failed", error.code)
        raise
    repository.finish_write(session, write, "done")
    return write


async def start_write(session, client, tenant_id, awb, action, body):
    """Return (write, already_done). The write row is committed before any new TMS call."""
    latest = repository.latest_write(session, tenant_id, awb, action)

    if latest is not None and latest.status in OPEN_STATUSES:
        if latest.body == body:
            return latest, False
        # Different body: settle the old one with ITS key, so we know what the TMS holds.
        try:
            await send_write(session, client, latest)
        except TmsUnknownOutcome as error:
            raise WriteNotSettled(f"earlier {action} write for {awb} is still unknown") from error
        except TmsError:
            pass  # the old write failed cleanly; nothing saved, safe to move on
        # Its own timeline event. create_write below commits it together with the new write.
        repository.add_event(session, tenant_id, awb, "OLD_WRITE_SETTLED", f"action={action} status={latest.status}")

    elif latest is not None and latest.status == "done" and latest.body == body:
        return latest, True

    return repository.create_write(session, tenant_id, awb, action, body), False


async def perform_write(session, client, tenant_id, awb, action, body):
    """start_write + send_write. Returns (write, already_done)."""
    write, already_done = await start_write(session, client, tenant_id, awb, action, body)
    if already_done:
        return write, True
    await send_write(session, client, write)
    return write, False

"""Takeover, human replies, hand back, and checking an unknown TMS write."""

import asyncio

import pytest
from sqlalchemy import select

from app import desk, repository
from app.models import ChatDraft, Conversation, Event
from tests.test_agent import Chat


async def test_bot_is_silent_during_takeover_and_answers_after(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    await desk.take_over(chat.agent, chat.id)
    assert await chat.say("tomorrow evening", "yes") == ""
    assert chat.writes() == []
    await desk.human_reply(chat.agent, chat.id, "Hi, this is Fatima")
    await desk.hand_back(chat.agent, chat.id)
    assert await chat.say("tomorrow evening") != ""
    names = [event.event for event in timeline(chat)]
    assert [n for n in names if n in ("HUMAN_TAKEOVER", "HUMAN_MESSAGE", "HANDED_BACK")] == [
        "HUMAN_TAKEOVER", "HUMAN_MESSAGE", "HANDED_BACK"]


def timeline(chat):
    with chat.session_factory() as session:
        return session.scalars(select(Event).where(Event.awb == chat.awb).order_by(Event.id)).all()


async def test_takeover_waits_for_the_bot_to_finish(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    await chat.say("tomorrow evening")
    answer, _ = await asyncio.gather(chat.say("yes"), desk.take_over(chat.agent, chat.id))
    assert answer and len(chat.writes()) == 1  # the answer was complete before the takeover
    names = [event.event for event in timeline(chat)]
    assert names[-1] == "HUMAN_TAKEOVER"


async def test_takeover_clears_the_desk_flag(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    await chat.say("blorp", "blorp blorp")
    assert chat.row(ChatDraft).needs_desk
    await desk.take_over(chat.agent, chat.id)
    assert not chat.row(ChatDraft).needs_desk


async def test_old_draft_is_not_confirmed_after_hand_back(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    await chat.say("tomorrow evening")  # the bot now waits for a yes
    await desk.take_over(chat.agent, chat.id)
    await desk.hand_back(chat.agent, chat.id)
    await chat.say("yes")
    assert chat.writes() == []


async def test_human_reply_needs_takeover_and_text(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    with pytest.raises(desk.DeskError):
        await desk.human_reply(chat.agent, chat.id, "hello")
    await desk.take_over(chat.agent, chat.id)
    with pytest.raises(desk.DeskError):
        await desk.human_reply(chat.agent, chat.id, "   ")


async def test_stop_works_during_takeover_and_blocks_the_human(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    await desk.take_over(chat.agent, chat.id)
    await chat.say("STOP")
    assert chat.row(Conversation).state == "opted_out"
    with pytest.raises(desk.DeskError, match="opted out"):
        await desk.human_reply(chat.agent, chat.id, "wait, please")
    assert "HUMAN_MESSAGE" not in [event.event for event in timeline(chat)]


async def test_stop_in_another_chat_blocks_the_human_too(session_factory):
    first, second = Chat(session_factory, awb="AWB1"), Chat(session_factory, awb="AWB2")
    await first.start()
    await second.start()
    await desk.take_over(second.agent, second.id)
    await first.say("STOP")  # same phone number
    with pytest.raises(desk.DeskError, match="opted out"):
        await desk.human_reply(second.agent, second.id, "hello")


# ---------- unknown writes ----------

async def unknown_booking(session_factory):
    """A booking that was saved by the TMS, but we lost the answer and could not read it back."""
    chat = Chat(session_factory)
    await chat.start()
    await chat.say("tomorrow evening")
    chat.fake.script = ["lose-response"] + ["500"] * 7
    await chat.say("yes")
    assert the_write(chat).status == "unknown"
    return chat


def the_write(chat):
    with chat.session_factory() as session:
        return repository.latest_write(session, chat.tenant_id, chat.awb, "reattempt")


async def test_check_again_uses_the_same_key_and_books_once(session_factory):
    chat = await unknown_booking(session_factory)
    message = await desk.check_writes(chat.agent, chat.id)
    assert "confirmed" in message
    assert {r.headers["Idempotency-Key"] for r in chat.fake.posts()} == {the_write(chat).idempotency_key}
    assert len(chat.fake.bookings("AWB1")) == 1
    assert the_write(chat).status == "done" and chat.row(Conversation).state == "done"
    assert await desk.check_writes(chat.agent, chat.id) == "Nothing left to check."


async def test_check_again_while_the_tms_is_still_down(session_factory):
    chat = await unknown_booking(session_factory)
    chat.fake.default = "500"
    assert "still unknown" in await desk.check_writes(chat.agent, chat.id)
    assert the_write(chat).status == "unknown"


async def test_an_old_booking_is_not_sent_after_a_later_return(session_factory):
    chat = await unknown_booking(session_factory)
    with session_factory() as session:
        newer = repository.create_write(session, chat.tenant_id, "AWB1", "rto", {"reason": "x"})
        repository.finish_write(session, newer, "done")
    before = len(chat.fake.posts())
    assert "newer choice" in await desk.check_writes(chat.agent, chat.id)
    assert len(chat.fake.posts()) == before and the_write(chat).status == "failed"

"""One reminder, then the desk. Never twice, and never to someone who should not get it."""

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import desk
from app.agent import ChatAgent
from app.models import ChatDraft, ChatInfo, Conversation, Event, Message
from app.reminders import check_reminders
from tests.test_agent import Chat

WAIT = 120


def pass_time(chat, minutes):
    """Make every saved message older."""
    with chat.session_factory() as session:
        for message in session.scalars(select(Message)):
            message.created_at -= timedelta(minutes=minutes)
        session.commit()


async def check(chat, agent=None):
    await check_reminders(chat.session_factory, agent or chat.agent, WAIT)


def reminders(chat):
    with chat.session_factory() as session:
        return len(session.scalars(select(Event).where(Event.awb == chat.awb,
                                                       Event.detail.contains("template=reminder"))).all())


@pytest.fixture
async def chat(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    return chat


async def test_one_reminder_then_the_desk(chat):
    pass_time(chat, WAIT - 1)
    await check(chat)
    assert reminders(chat) == 0
    pass_time(chat, 2)
    await check(chat)
    await check(chat)
    assert reminders(chat) == 1 and not chat.row(ChatDraft).needs_desk
    pass_time(chat, WAIT + 1)
    for _ in range(3):
        await check(chat)
    assert reminders(chat) == 1 and chat.row(ChatDraft).needs_desk


async def test_restart_does_not_send_twice(chat):
    pass_time(chat, WAIT + 1)
    await check(chat)
    restarted = ChatAgent(chat.session_factory, chat.clients, "salt")  # empty memory, same database
    await check(chat, restarted)
    pass_time(chat, WAIT + 1)
    await check(chat, restarted)
    assert reminders(chat) == 1


async def test_no_second_reminder_after_the_customer_answered(chat):
    pass_time(chat, WAIT + 1)
    await check(chat)
    await chat.say("tomorrow")
    pass_time(chat, WAIT + 1)
    await check(chat)
    assert reminders(chat) == 1 and chat.row(ChatDraft).needs_desk


@pytest.mark.parametrize("message", ["STOP", "you idiot, stop wasting my time"])
async def test_not_for_opted_out_or_closed(chat, message):
    await chat.say(message)
    assert chat.row(Conversation).state in ("opted_out", "closed")
    pass_time(chat, 9 * WAIT)
    await check(chat)
    assert reminders(chat) == 0


async def test_not_during_takeover(chat):
    await desk.take_over(chat.agent, chat.id)
    await desk.human_reply(chat.agent, chat.id, "Hello")
    pass_time(chat, 9 * WAIT)
    await check(chat)
    assert reminders(chat) == 0 and not chat.row(ChatDraft).needs_desk


async def test_not_after_a_saved_fix(chat):
    await chat.say("tomorrow evening", "yes")
    pass_time(chat, 9 * WAIT)
    await check(chat)
    assert reminders(chat) == 0


async def test_not_after_stop_in_another_chat(session_factory, chat):
    other = Chat(session_factory, awb="AWB2")
    await other.start()
    await other.say("STOP")
    pass_time(chat, 9 * WAIT)
    await check(chat)
    assert reminders(chat) == 0 and chat.row(Conversation).state == "opted_out"


@pytest.mark.parametrize("row", ["eval", "missing"])
async def test_never_for_eval_chats(chat, row):
    with chat.session_factory() as session:
        if row == "eval":
            session.execute(update(ChatInfo).values(source="eval"))
        else:
            session.delete(session.get(ChatInfo, chat.id))
        session.commit()
    pass_time(chat, 9 * WAIT)
    await check(chat)
    assert reminders(chat) == 0 and not chat.row(ChatDraft).needs_desk


async def test_not_while_we_ask_if_messages_should_stop(chat):
    with chat.session_factory() as session:
        session.get(Conversation, chat.id).state = "confirming"
        session.get(ChatDraft, chat.id).action = "opt_out"  # the AI guessed an opt-out, and we asked
        session.commit()
    pass_time(chat, 9 * WAIT)
    await check(chat)
    assert reminders(chat) == 0

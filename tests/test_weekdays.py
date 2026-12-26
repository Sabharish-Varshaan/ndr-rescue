"""The five live_check chats and awkward dates on every day of the week. Today can be a Sunday, and so can tomorrow."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import ChatDraft, Message
from app.slots import IST, check_slot, pick_offered_day
from scripts.live_check import make_chats
from tests.fakes import FakeTms
from tests.test_agent import Chat

MONDAY = datetime(2026, 12, 28, 9, 0, tzinfo=IST)
WEEK = [MONDAY + timedelta(days=n) for n in range(7)]
SATURDAY, SUNDAY = WEEK[5], WEEK[6]


def weekday(value):
    return value.strftime("%a") if isinstance(value, datetime) else None


async def start(session_factory, now, reason="CUSTOMER_NOT_REACHABLE"):
    chat = Chat(session_factory, reason=reason, fake=FakeTms())
    chat.now = now
    await chat.start()
    return chat


@pytest.mark.parametrize("number", range(5))
@pytest.mark.parametrize("now", WEEK, ids=weekday)
async def test_live_check_chats(session_factory, now, number):
    _, reason, _, turns, is_right = make_chats(now.date())[number]
    chat = await start(session_factory, now, reason)
    for text in turns[:-1]:
        assert await chat.say(text) != ""
        assert chat.writes() == []
    assert await chat.say(turns[-1]) != ""
    assert len(chat.writes()) == 1 and is_right(chat.fake.shipments["AWB1"])


ASKS = [("today evening", 0), ("aaj shaam ko", 0), ("आज शाम को", 0), ("இன்று மாலை", 0),
        ("tomorrow evening", 1), ("kal shaam ko", 1), ("कल शाम को", 1), ("நாளை மாலை", 1)]


@pytest.mark.parametrize("text, days", ASKS)
@pytest.mark.parametrize("hour", [9, 22])
@pytest.mark.parametrize("now", WEEK, ids=weekday)
async def test_today_and_tomorrow_always_lead_to_a_valid_booking(session_factory, now, hour, text, days):
    now = now.replace(hour=hour)
    wanted = now.date() + timedelta(days=days)
    chat = await start(session_factory, now)
    await chat.say(text)
    if check_slot(wanted, "evening", now):  # refused: only valid days are offered
        offered = [date.fromisoformat(day) for day in chat.row(ChatDraft).details["offered"]]
        assert offered and all(check_slot(day, "evening", now) is None for day in offered)
        wanted = offered[0]
        await chat.say("ok")  # takes the first one, and we ask to confirm it
        assert chat.writes() == []
    await chat.say("ok")
    assert chat.slots() == [(wanted.isoformat(), "evening")]


@pytest.mark.parametrize("now, ask, answer, day", [
    (SATURDAY, "tomorrow evening", "the first one", 2), (SATURDAY, "tomorrow evening", "second one", 4),
    (SATURDAY, "tomorrow evening", "any day is fine", 2), (SATURDAY, "tomorrow evening", "4", 4),
    (SATURDAY, "tomorrow evening", "Monday", 4), (SATURDAY, "tomorrow evening", "the last one", 4),
    (SATURDAY, "kal shaam ko", "dusra wala", 4), (SATURDAY, "kal shaam ko", "koi bhi", 2),
    (SATURDAY, "कल शाम को", "दूसरा", 4), (SATURDAY, "कल शाम को", "कोई भी", 2),
    (SATURDAY, "நாளை மாலை", "இரண்டாவது", 4), (SATURDAY, "நாளை மாலை", "ஏதாவது", 2),
    (SUNDAY, "today evening", "either", 4), (SUNDAY, "aaj shaam ko", "pehla", 4),
    (SUNDAY, "आज शाम को", "पहला", 4), (SUNDAY, "இன்று மாலை", "முதல்", 4),
])
async def test_picking_one_of_the_offered_days(session_factory, now, ask, answer, day):
    chat = await start(session_factory, now)
    await chat.say(ask, answer)
    assert chat.writes() == []  # we still ask for a yes
    await chat.say("ok")
    [(name, body)] = chat.writes()
    assert body == {"date": f"2027-01-0{day}", "slot": "evening", "note": ""}  # nothing extra reaches the TMS


async def test_day_first_then_slot(session_factory):
    chat = await start(session_factory, SATURDAY)
    assert "What time on Monday 4 Jan" in await chat.say("tomorrow", "the second one")
    await chat.say("morning", "yes")
    assert chat.slots() == [("2027-01-04", "morning")]


async def test_the_same_impossible_day_again_and_again_reaches_the_desk(session_factory):
    chat = await start(session_factory, SATURDAY)
    await chat.say("tomorrow evening", "tomorrow evening")
    assert not chat.row(ChatDraft).needs_desk
    assert "asked our team" in await chat.say("I want it tomorrow evening")
    assert chat.row(ChatDraft).needs_desk
    await chat.say("ok Monday", "yes")  # and the bot can still finish it
    assert chat.slots() == [("2027-01-04", "evening")]
    with session_factory() as session:
        assert sum("asked our team" in text for text in session.scalars(select(Message.text))) == 1


@pytest.mark.parametrize("text", ["none of them", "not any day", "koi bhi nahi", "कोई भी नहीं", "any day?", "what",
                                  "I must ask my wife about it first", "9"])
def test_what_does_not_pick_a_day(text):
    assert pick_offered_day(text, [date(2027, 1, 2), date(2027, 1, 4)]) is None

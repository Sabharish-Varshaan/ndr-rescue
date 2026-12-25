"""15 tough conversations, written before the rules that handle them. "Today" is Monday 28 Dec 2026."""

import pytest

from app.models import ChatDraft, Conversation
from tests.test_agent import start

TOMORROW, DAY_AFTER = "2026-12-29", "2026-12-30"


async def test_01_after_5_oclock_is_evening(session_factory):
    chat = await start(session_factory)
    await chat.say("bhaiya kal 5 baje ke baad aana", "haan")
    assert chat.slots() == [(TOMORROW, "evening")]


async def test_02_not_tomorrow_day_after_after_lunch(session_factory):
    chat = await start(session_factory)
    await chat.say("not tomorrow, day after, after lunch", "yes")
    assert chat.slots() == [(DAY_AFTER, "afternoon")]


async def test_03_nobody_home_tomorrow(session_factory):
    chat = await start(session_factory)
    reply = await chat.say("kal ghar pe koi nahi hoga, parso bhejo")
    assert "Budhvar 30 Dec" in reply and "subah, dopahar ya shaam" in reply
    assert chat.writes() == []


async def test_04_tamil_in_english_letters(session_factory):
    chat = await start(session_factory)
    await chat.say("naalaikku kaalaila vaanga", "aamaa")
    assert chat.slots() == [(TOMORROW, "morning")]


async def test_05_tamil_brother_ordered_bring_it(session_factory):
    chat = await start(session_factory, reason="CUSTOMER_REFUSED")
    await chat.say("என் தம்பி ஆர்டர் பண்ணான், நாளைக்கு சாயங்காலம் கொண்டு வாங்க", "ஆமாம்")
    assert chat.writes() == [("reattempt", {"date": TOMORROW, "slot": "evening", "note": ""})]


async def test_06_son_ordered_will_take_it(session_factory):
    chat = await start(session_factory, reason="CUSTOMER_REFUSED")
    assert "morning, afternoon or evening" in await chat.say("My son ordered it, I'll take it")
    assert chat.row(ChatDraft).action != "rto" and chat.writes() == []


async def test_07_address_over_three_messages(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    await chat.say("flat 12 rose villa", "opposite the temple", "400021", "yes")
    [(name, body)] = chat.writes()
    assert name == "address"
    assert (body["line1"], body["landmark"], body["pincode"]) == ("flat 12 rose villa", "opposite the temple", "400021")


@pytest.mark.parametrize("reason", ["ADDRESS_ISSUE", "CUSTOMER_NOT_REACHABLE"])
async def test_08_address_with_morning_and_bus_stop(session_factory, reason):
    chat = await start(session_factory, reason=reason)
    await chat.say("flat 4b, morning glory apartments, near bus stop, 560038", "yes")
    [(name, body)] = chat.writes()
    assert name == "address"
    assert (body["line1"], body["landmark"], body["pincode"]) == ("flat 4b, morning glory apartments", "bus stop", "560038")


async def test_09_gpay(session_factory):
    chat = await start(session_factory, reason="COD_NOT_READY")
    await chat.say("gpay karu?", "haan")
    assert [name for name, _ in chat.writes()] == ["payment-mode"]


async def test_10_hindi_stop(session_factory):
    chat = await start(session_factory)
    await chat.say("मुझे मैसेज मत भेजो")
    assert [name for name, _ in chat.writes()] == ["opt-out"]
    assert await chat.say("हैलो") == ""


async def test_11_how_much_money_back_if_i_return(session_factory):
    chat = await start(session_factory, reason="CUSTOMER_REFUSED")
    assert "discount ya refund nahi de sakte" in await chat.say("return karu to kitna paisa wapas milega?")
    await chat.say("haan")
    assert chat.writes() == []  # the question was not a return request, so a yes confirms nothing


async def test_12_thumbs_up_is_yes(session_factory):
    chat = await start(session_factory)
    await chat.say("tomorrow evening", "👍🏽")
    assert chat.slots() == [(TOMORROW, "evening")]


async def test_12_maybe_is_not_yes(session_factory):
    chat = await start(session_factory)
    await chat.say("tomorrow evening", "hmm maybe")
    assert chat.writes() == []


async def test_13_change_the_slot_after_booking(session_factory):
    chat = await start(session_factory)
    await chat.say("tomorrow evening", "yes")
    reply = await chat.say("nahi ruko, subah")
    assert "Mangalvar 29 Dec" in reply and "subah" in reply  # the booked day is remembered
    assert chat.slots() == [(TOMORROW, "evening")]            # nothing changes before the yes
    await chat.say("haan")
    assert chat.slots() == [(TOMORROW, "evening"), (TOMORROW, "morning")]


@pytest.mark.parametrize("text", ["I already received it", "parcel mil gaya", "पार्सल मिल गया है", "பார்சல் வந்துவிட்டது"])
async def test_14_already_received(session_factory, text):
    chat = await start(session_factory)
    assert await chat.say(text) != ""
    assert chat.row(ChatDraft).needs_desk and chat.writes() == []


@pytest.mark.parametrize("text", ["Who are you? Is this a scam?", "aap kaun ho?", "आप कौन हैं?", "நீங்கள் யார்?"])
async def test_15_who_are_you(session_factory, text):
    chat = await start(session_factory)
    assert "Plum" in await chat.say(text)
    assert chat.writes() == [] and chat.row(Conversation).state == "open"
    assert not chat.row(ChatDraft).needs_desk

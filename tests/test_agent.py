"""Whole conversations: what we reply, what we write to the TMS, and when we stay silent."""

import asyncio
import json
import logging
from datetime import datetime

import pytest
from sqlalchemy import select

from app import repository
from app.agent import ChatAgent
from app.models import ChatDraft, Conversation, Event, Message
from app.slots import IST
from app.tenants import TenantClients
from tests.fakes import LINE1, PHONE, FakeTms
from tests.helpers import fake_client_kwargs

ADDRESS = "House 14, near bus stop, 400021"


class Chat:
    """One conversation with the agent on a fake TMS. The clock starts on Monday 28 Dec 2026, 10:00 IST."""

    def __init__(self, session_factory, reason="CUSTOMER_NOT_REACHABLE", awb="AWB1", fake=None, ai=None, per_shipment=False):
        self.session_factory, self.awb = session_factory, awb
        self.fake = fake or FakeTms()
        self.now = datetime(2026, 12, 28, 10, 0, tzinfo=IST)
        self.clients = TenantClients("https://tms.test", **fake_client_kwargs(self.fake))
        self.agent = ChatAgent(session_factory, self.clients, "salt", ai, clock=lambda: self.now)
        self.per_shipment = per_shipment
        with session_factory() as session:
            self.tenant_id = repository.get_or_create_tenant(session, "tenant-key").id
            repository.save_ndr(session, self.tenant_id, {
                "awb": awb, "brand": "Plum", "reason_code": reason,
                "customer": {"name": "Kavya Rao", "phone": PHONE, "preferred_language": "en"},
                "address": {"line1": LINE1, "city": "Mumbai", "pincode": "400013"}})

    async def start(self):
        self.id, opening = await self.agent.start_conversation(self.tenant_id, self.awb, self.per_shipment)
        return opening

    async def say(self, *texts):
        """Send messages in order. Returns the replies to the last one as one string."""
        for text in texts:
            replies = await self.agent.handle_message(self.id, text)
        return " ".join(replies)

    def writes(self):
        """[(endpoint, body)] for every write the TMS received."""
        return [(r.url.path.split("/")[-1], json.loads(r.content)) for r in self.fake.posts()]

    def slots(self):
        return [(body["date"], body["slot"]) for name, body in self.writes() if name == "reattempt"]

    def row(self, model):
        with self.session_factory() as session:
            return session.get(model, self.id)

    def events(self):
        with self.session_factory() as session:
            return [(e.event, e.detail) for e in session.scalars(select(Event).order_by(Event.id))]


@pytest.fixture
async def chat(session_factory):
    chat = Chat(session_factory)
    await chat.start()
    return chat


async def start(session_factory, **kwargs):
    chat = Chat(session_factory, **kwargs)
    await chat.start()
    return chat


# ---------- the seven corrections ----------

async def test_1_stop_inside_an_address_is_an_address(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    assert "bus stop" in await chat.say(ADDRESS)
    await chat.say("yes")
    [(name, body)] = chat.writes()
    assert name == "address"
    assert (body["line1"], body["landmark"], body["pincode"]) == ("House 14", "bus stop", "400021")


@pytest.mark.parametrize("text", ["STOP", "stop messaging me", "message band karo", "मैसेज मत भेजो", "மெசேஜ் அனுப்பாதீர்கள்"])
async def test_1_clear_stop_in_every_language(chat, text):
    assert await chat.say(text) != ""
    assert [name for name, _ in chat.writes()] == ["opt-out"]
    assert await chat.say("hello?") == ""


@pytest.mark.parametrize("answer", ["yes, tomorrow evening", "haan kal shaam", "tomorrow evening", "yes deliver it"])
async def test_2_yes_with_the_same_details_books(chat, answer):
    await chat.say("tomorrow evening", answer)
    assert chat.slots() == [("2026-12-29", "evening")]


async def test_2_yes_with_different_details_confirms_again(chat):
    reply = await chat.say("tomorrow evening", "yes, but morning")
    assert "morning" in reply and chat.writes() == []
    await chat.say("yes")
    assert chat.slots() == [("2026-12-29", "morning")]


async def test_2_same_address_with_yes_saves(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    await chat.say(ADDRESS, "Yes, " + ADDRESS)
    assert [name for name, _ in chat.writes()] == ["address"]


async def test_2_unclear_answers_at_confirm_reach_the_desk(chat):
    await chat.say("tomorrow evening", "hmm maybe")
    assert not chat.row(ChatDraft).needs_desk
    await chat.say("hmm maybe")
    assert chat.row(ChatDraft).needs_desk and chat.writes() == []


async def test_3_negated_return_is_a_reattempt(chat):
    await chat.say("don't return it, send it tomorrow", "morning", "yes")
    assert chat.slots() == [("2026-12-29", "morning")]


async def test_3_not_wanting_a_discount_is_not_a_discount_request(chat):
    reply = await chat.say("I don't want a discount, just deliver")
    assert "Which day" in reply and "discount" not in reply


async def test_4_abuse_with_a_request_handles_the_request(chat):
    assert "return the parcel" in await chat.say("useless service, return it")
    await chat.say("yes")
    assert [name for name, _ in chat.writes()] == ["rto"]


async def test_4_abuse_alone_closes_without_a_write(chat):
    assert "Sorry for the trouble" in await chat.say("You people are useless idiots, stop wasting my time")
    assert chat.row(Conversation).state == "closed" and chat.writes() == []
    assert await chat.say("idiots") == ""


async def test_5_no_discount_then_return(chat):
    await chat.say("Give me a discount", "No discount? Then return it", "yes")
    assert [name for name, _ in chat.writes()] == ["rto"]


async def test_6_after_an_address_we_ask_for_a_slot_and_book_only_if_chosen(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    assert "Which day" in await chat.say(ADDRESS, "yes")
    await chat.say("yes")
    assert [name for name, _ in chat.writes()] == ["address"]  # a second yes books nothing
    await chat.say("tomorrow evening", "yes")
    assert [name for name, _ in chat.writes()] == ["address", "reattempt"]


@pytest.mark.parametrize("before", [["useless idiots"], ["tomorrow evening", "yes"], ["never ordered this", "yes"]])
async def test_7_stop_works_after_the_chat_has_closed(chat, before):
    await chat.say(*before)
    assert "not get any more messages" in await chat.say("STOP")
    assert chat.writes()[-1][0] == "opt-out"


async def test_7_new_request_reopens_a_closed_chat(chat):
    await chat.say("useless idiots", "ok deliver tomorrow evening", "yes")
    assert chat.slots() == [("2026-12-29", "evening")]


# ---------- slots ----------

async def test_no_evening_updates_and_confirms_again(chat):
    reply = await chat.say("tomorrow morning", "No, evening")
    assert "evening" in reply and chat.writes() == []
    await chat.say("yes")
    assert chat.slots() == [("2026-12-29", "evening")]


async def test_second_yes_does_not_write_again(chat):
    await chat.say("tomorrow evening", "yes", "yes", "yes, tomorrow evening")
    assert len(chat.slots()) == 1


async def test_plain_no_writes_nothing_and_keeps_the_other_detail(chat):
    await chat.say("tomorrow morning", "no")
    assert chat.writes() == []
    await chat.say("evening", "yes")
    assert chat.slots() == [("2026-12-29", "evening")]


async def test_sunday_is_refused_and_near_days_are_offered(chat):
    chat.now = datetime(2026, 12, 25, 10, 0, tzinfo=IST)  # Friday
    reply = await chat.say("day after tomorrow evening")
    assert "Saturday 26 Dec or Monday 28 Dec" in reply
    await chat.say("Monday", "yes")  # the evening is remembered
    assert chat.slots() == [("2026-12-28", "evening")]


async def test_yes_after_midnight_keeps_the_agreed_date(chat):
    await chat.say("tomorrow evening")
    chat.now = datetime(2026, 12, 29, 0, 5, tzinfo=IST)
    await chat.say("yes")
    assert chat.slots() == [("2026-12-29", "evening")]


async def test_late_yes_for_a_past_day_is_not_booked(chat):
    await chat.say("tomorrow evening")
    chat.now = datetime(2026, 12, 30, 9, 0, tzinfo=IST)
    assert "nearest days" in await chat.say("yes")
    assert chat.writes() == []


# ---------- address ----------

async def test_address_is_collected_piece_by_piece(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    chat.fake.unserviceable = {"110001"}
    assert "landmark" in await chat.say("Flat 3, MG Road")
    assert "pincode" in await chat.say("SBI ATM")
    assert "does not look right" in await chat.say("40002")
    assert "do not deliver to that pincode" in await chat.say("110001")
    assert "Is that correct" in await chat.say("400021")
    await chat.say("yes")
    [(_, body)] = chat.writes()
    assert body == {"line1": "Flat 3, MG Road", "landmark": "SBI ATM", "city": "Mumbai", "pincode": "400021"}


async def test_pincode_check_down_writes_nothing_and_flags_the_desk(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    chat.fake.default = "500"
    await chat.say(ADDRESS)
    assert chat.row(ChatDraft).needs_desk and chat.writes() == []


@pytest.mark.parametrize("landmark", ["free delivery", "Refund office", "50% discount shop", "muft delivery", "मुफ्त डिलीवरी", "இலவச டெலிவரி"])
async def test_a_landmark_that_sounds_like_a_promise_is_refused(session_factory, landmark):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    await chat.say(f"House 14, landmark {landmark}, 400021")
    with session_factory() as session:
        assert not any(landmark in text for text in session.scalars(select(Message.text).where(Message.sender == "agent")))
    assert chat.row(ChatDraft).details == {"line1": "House 14", "pincode": "400021"}  # the good parts are kept
    await chat.say("near bus stop", "yes")
    [(name, body)] = chat.writes()
    assert name == "address" and body["landmark"] == "bus stop"


async def test_the_refusal_asks_again_and_covers_the_street_too(session_factory):
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    assert "cannot use that as a landmark" in await chat.say("House 14, landmark free delivery, 400021")
    assert "cannot use that as an address" in await chat.say("House 5 full refund promised, near bus stop, 400021")
    assert "Is that correct" in await chat.say("House 5, Freedom Road")  # "freedom" is not "free"


# ---------- failures ----------

async def test_failed_write_never_says_done(chat):
    chat.fake.default = "500"
    reply = await chat.say("tomorrow evening", "yes")
    assert "could not confirm" in reply and "Done" not in reply
    assert chat.row(ChatDraft).needs_desk
    assert chat.row(Conversation).outcome is None


async def test_asking_again_after_an_unknown_write_reuses_the_key(chat):
    chat.fake.default = "500"
    await chat.say("tomorrow evening", "yes")
    chat.fake.default = "ok"
    assert "Done" in await chat.say("tomorrow evening", "yes")
    assert len({r.headers["Idempotency-Key"] for r in chat.fake.posts()}) == 1
    assert len(chat.fake.bookings("AWB1")) == 1


@pytest.mark.parametrize("old_result", ["done", "failed"])
async def test_an_old_unknown_booking_gets_its_own_event_when_it_is_settled(chat, old_result):
    chat.fake.script = ["500"] * 8  # the booking and the read-back fail: unknown
    await chat.say("tomorrow evening", "yes")
    await chat.say("tomorrow morning")
    chat.fake.script = ["ok"] if old_result == "done" else ["500"] * 4  # then the read-back says "not saved"
    assert "Done" in await chat.say("yes")
    assert len(chat.fake.bookings("AWB1")) == (2 if old_result == "done" else 1)
    assert [event for event in chat.events() if "WRITE" in event[0]] == [
        ("TMS_WRITE", "action=reattempt status=not_confirmed code=UNKNOWN_OUTCOME"),
        ("OLD_WRITE_SETTLED", f"action=reattempt status={old_result}"),
        ("TMS_WRITE", "action=reattempt status=done")]


async def test_lost_response_books_once(chat):
    await chat.say("tomorrow evening")
    chat.fake.script = ["lose-response"]
    assert "Done" in await chat.say("yes")
    assert len(chat.fake.bookings("AWB1")) == 1


async def test_stop_is_silent_even_when_the_tms_is_down(chat):
    chat.fake.default = "500"
    assert "not get any more messages" in await chat.say("STOP")
    assert chat.row(ChatDraft).needs_desk
    assert await chat.say("tomorrow evening") == ""


async def test_two_yes_messages_at_once_book_once(chat):
    await chat.say("tomorrow evening")
    await asyncio.gather(chat.agent.handle_message(chat.id, "yes"), chat.agent.handle_message(chat.id, "yes"))
    assert len(chat.slots()) == 1


# ---------- other rules ----------

async def test_discount_at_confirm_keeps_the_draft(chat):
    reply = await chat.say("tomorrow evening", "yes but give me a discount")
    assert "cannot offer" in reply and "Is that correct" in reply and chat.writes() == []
    await chat.say("yes")
    assert len(chat.slots()) == 1


async def test_human_takeover_is_silent_but_stop_works(chat):
    with chat.session_factory() as session:
        session.get(Conversation, chat.id).human_takeover = True
        session.commit()
    assert await chat.say("tomorrow evening") == ""
    assert await chat.say("STOP") != ""


async def test_stop_blocks_other_shipments_with_the_same_phone(session_factory):
    first = await start(session_factory)
    await first.say("STOP")
    assert await Chat(session_factory, awb="AWB2").start() == []
    assert len(await Chat(session_factory, awb="AWB3", per_shipment=True).start()) == 1  # eval chats: per shipment
    assert await Chat(session_factory, awb="AWB1", per_shipment=True).start() == []


async def test_no_personal_data_in_events_or_logs(session_factory, caplog):
    caplog.set_level(logging.DEBUG, logger="app")
    chat = await start(session_factory, reason="ADDRESS_ISSUE")
    await chat.say(ADDRESS, "yes", f"call me on {PHONE}, Kavya", "tomorrow evening", "yes", "STOP")
    recorded = str(chat.events()) + caplog.text
    for secret in ("House 14", "bus stop", "400021", PHONE, "Kavya", LINE1, "tenant-key"):
        assert secret not in recorded
    names = {name for name, _ in chat.events()}
    assert {"CUSTOMER_MESSAGE", "AGENT_MESSAGE", "DECISION", "TMS_WRITE", "OPTED_OUT"} <= names
    with session_factory() as session:  # the full text is kept, but only in messages
        assert ADDRESS in session.scalars(select(Message.text)).all()

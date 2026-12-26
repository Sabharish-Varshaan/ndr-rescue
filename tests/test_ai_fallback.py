"""The AI fallback: masked input, only known labels, and never a write by itself."""

import asyncio
import json
from datetime import date, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.address import may_hold_address
from app.ai_fallback import AI_INTENTS, PROMPT, AiFallback, mask_text
from app.main import app
from app.models import ChatDraft, Conversation, Event
from app.safe_words import SAFE_WORDS
from app.understand import understand
from scripts.run_ai_eval import should_turn_on
from tests.test_agent import start

SHIPMENT = SimpleNamespace(customer_name="Kavya Rao", customer_phone="9876543210", address_line1="Flat 7, Secret Street",
                           landmark="Old Temple", pincode="400013")


def make_ai(answer, seen=None, status=200, headers=None, **kwargs):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(status, headers=headers, json={"choices": [{"message": {"content": answer}}]})
    return AiFallback("llm-key", "https://llm.test/v1", "some-model", transport=httpx.MockTransport(handler), **kwargs)


def test_mask_text_removes_personal_data():
    masked = mask_text("I am kavya at flat 7, Secret Street near Old Temple 400 013, call +91 98765 43210 or ४०००१३", SHIPMENT)
    for secret in ("kavya", "Secret", "Temple", "400", "98765", "43210"):
        assert secret not in masked


@pytest.mark.parametrize("answer, expected", [
    ('{"intent": "slot"}', "slot"), ('{"intent": "unsure"}', None), ('{"intent": "yes"}', None), ("not json", None), ("[]", None)])
async def test_only_known_labels_are_accepted(answer, expected):
    assert await make_ai(answer).find_intent("blah", SHIPMENT) == expected


async def test_error_counts_as_unsure():
    assert await make_ai("{}", status=500).find_intent("blah", SHIPMENT) is None


def test_ai_can_never_say_yes():
    assert set(AI_INTENTS) == {"slot", "prepaid", "rto", "discount", "received", "wait", "unsure"}


async def test_ai_is_asked_only_when_rules_are_unsure(session_factory):
    seen = []
    chat = await start(session_factory, ai=make_ai('{"intent": "rto"}', seen))
    await chat.say("tomorrow evening")
    assert seen == []
    assert "return the parcel" in await chat.say("blorp blorp Kavya")
    assert len(seen) == 1 and "Kavya" not in str(seen)
    assert chat.writes() == []  # still needs the customer's own yes


async def test_ai_never_sees_messages_while_collecting_an_address(session_factory):
    seen = []
    chat = await start(session_factory, reason="ADDRESS_ISSUE", ai=make_ai('{"intent": "slot"}', seen))
    await chat.say("Rose Garden opposite side", "blorp blorp")
    assert seen == []


async def test_without_ai_two_failures_go_to_the_desk(session_factory):
    chat = await start(session_factory)
    assert "did not understand" in await chat.say("blorp")
    assert "asked our team" in await chat.say("blorp blorp")
    assert chat.row(ChatDraft).needs_desk


@pytest.mark.parametrize("text", ["98  76  54  32  10", "98.76.54.32.10", "(987) 654-3210", "+91 98765-43210",
                                  "९८७६५४३२१०", "kavya.rao@example.com"])
def test_phone_and_email_are_masked_however_they_are_written(text):
    assert set(mask_text(f"call {text} please", SHIPMENT).split()) <= {"call", "please", "[hidden]", "."}


# ---------- the exact text sent to the AI ----------

@pytest.mark.parametrize("text, sent", [
    ("I am Ramesh Kumar and I am confused", "i am [hidden] and i am confused"),
    ("I'm ramesh from the office", "i'm [hidden] from the office"),
    ("My name is Ramesh, what happened", "my name is [hidden] , what happened"),
    ("My name is Good, what happened", "my name is [hidden] , what happened"),  # a name that is also a normal word
    ("mera naam Sunita hai, samajh nahi aaya", "mera naam [hidden] hai , samajh nahi aaya"),
    ("मेरा नाम सुनीता है, समझ नहीं आया", "मेरा नाम [hidden] है , समझ नहीं आया"),
    ("என் பெயர் முருகன், எனக்கு புரியவில்லை", "என் பெயர் [hidden] , எனக்கு புரியவில்லை"),
    ("ramesh yahan nahi hai", "[hidden] yahan nahi hai"),  # no "my name is" at all
    ("blorp blorp Kavya", "[hidden]"),
])
async def test_exact_text_sent_to_the_ai(session_factory, text, sent):
    seen = []
    chat = await start(session_factory, ai=make_ai('{"intent": "unsure"}', seen))
    await chat.say(text)
    assert [request["messages"] for request in seen] == [[{"role": "system", "content": PROMPT},
                                                          {"role": "user", "content": sent}]]


@pytest.mark.parametrize("text", [
    "Rose Garden opposite side", "behind the big temple", "MG Road wala", "14 it is", "sundar nagar mein",
    "mandir ke peeche", "शिव मंदिर के पीछे", "नेहरू नगर में", "கோவில் எதிரில்", "நேரு தெரு", "sundaram theru"])
async def test_what_looks_like_an_address_gets_a_question_not_the_ai(session_factory, text):
    seen = []
    chat = await start(session_factory, ai=make_ai('{"intent": "slot"}', seen))
    assert await chat.say(text) != ""
    assert seen == [] and chat.writes() == []


async def test_ai_is_never_used_in_an_address_issue_chat(session_factory):
    seen = []
    chat = await start(session_factory, reason="ADDRESS_ISSUE", ai=make_ai('{"intent": "slot"}', seen))
    await chat.say("ramesh wala", "House 14, near bus stop, 400021", "hmm ramesh", "no", "hmm ramesh")
    assert seen == []


async def test_ai_is_not_used_while_an_address_is_confirmed(session_factory):
    seen = []
    chat = await start(session_factory, ai=make_ai('{"intent": "slot"}', seen))  # not an address problem at first
    assert "Is that correct" in await chat.say("House 14, near bus stop, 400021")
    await chat.say("hmm ramesh")
    assert seen == []


def test_only_listed_words_can_get_through():
    lines = [json.loads(line) for line in open("tests/new_phrasings.jsonl", encoding="utf-8")]
    for text in [text for line in lines for text in line["customer_turns"]]:
        assert set(mask_text(text, SHIPMENT).split()) <= SAFE_WORDS | {"[hidden]", *".,;:!?"}


def test_words_that_are_names_or_places_are_not_listed():
    for word in ("jeeta", "asha", "jyoti", "kiran", "mani", "மணி", "magan", "bina", "anna", "bank", "rose", "garden", "road", "nagar", "house", "gali", "temple", "मंदिर", "நகர்"):
        assert word not in SAFE_WORDS


# ---------- limits and failures ----------

async def test_the_request_we_send():
    seen = []
    await make_ai('{"intent": "slot"}', seen).find_intent("blah", SHIPMENT)
    [body] = seen
    assert body["model"] == "some-model" and body["reasoning_effort"] == "low"
    assert body["response_format"]["json_schema"]["strict"] is True


async def test_429_pauses_the_ai(session_factory):
    now, seen = [0], []
    ai = make_ai("{}", seen, status=429, headers={"retry-after": "300"}, clock=lambda: now[0])
    chat = await start(session_factory, ai=ai)
    assert "did not understand" in await chat.say("blorp")
    await chat.say("blorp blorp")
    assert len(seen) == 1  # no retry, and no second call
    now[0] = 299
    assert ai.is_paused()
    now[0] = 300
    assert not ai.is_paused()


async def test_429_without_retry_after_pauses_a_minute():
    now = [0]
    ai = make_ai("{}", status=429, clock=lambda: now[0])
    await ai.find_intent("blah", SHIPMENT)
    now[0] = 59
    assert ai.is_paused()
    now[0] = 60
    assert not ai.is_paused()


async def test_daily_limit_counts_all_chats_and_survives_a_restart(session_factory):
    seen = []
    chat = await start(session_factory, ai=make_ai('{"intent": "unsure"}', seen, daily_limit=2))
    await chat.say("blorp", "blorp", "blorp")
    assert len(seen) == 2
    other = await start(session_factory, awb="AWB2", ai=make_ai('{"intent": "unsure"}', seen, daily_limit=2))
    assert "did not understand" in await other.say("blorp")
    assert len(seen) == 2
    with session_factory() as session:
        for event in session.scalars(select(Event).where(Event.event == "AI_CALL")):
            event.created_at -= timedelta(hours=25)
        session.commit()
    await other.say("blorp")
    assert len(seen) == 3


async def test_a_slow_ai_is_not_waited_for(session_factory):
    async def slow(request):
        await asyncio.sleep(30)
    ai = AiFallback("k", "https://llm.test/v1", "m", transport=httpx.MockTransport(slow), timeout=0.01)
    chat = await start(session_factory, ai=ai)
    assert "did not understand" in await chat.say("blorp")
    assert "Is that correct" in await chat.say("tomorrow evening")


@pytest.mark.parametrize("kwargs", [{"answer": "{}", "status": 401}, {"answer": "{}", "status": 500}, {"answer": "not json"},
                                    {"answer": '{"intent": "refund_now"}'}])
async def test_any_ai_problem_becomes_the_clarifying_question(session_factory, kwargs, caplog):
    chat = await start(session_factory, ai=make_ai(**kwargs))
    assert "did not understand" in await chat.say("blorp")
    assert "llm-key" not in caplog.text and "blorp" not in caplog.text


# ---------- a guess is never a yes ----------

@pytest.mark.parametrize("request_text, guess", [("tomorrow evening", "slot"), ("return it", "rto"), ("I want to pay online", "prepaid")])
async def test_a_guess_at_the_confirm_step_writes_nothing(session_factory, request_text, guess):
    chat = await start(session_factory, ai=make_ai(f'{{"intent": "{guess}"}}'))
    await chat.say(request_text)
    assert "YES" in await chat.say("blorp blorp")  # asks again
    assert chat.writes() == []
    await chat.say("yes")
    assert len(chat.writes()) == 1


@pytest.mark.parametrize("label", ["opt_out", "abuse", "yes", "no", "address", "who"])
async def test_a_label_the_ai_may_not_use_is_ignored(session_factory, label):
    chat = await start(session_factory, ai=make_ai(f'{{"intent": "{label}"}}'))
    await chat.say("tomorrow evening")
    await chat.say("blorp")
    assert chat.writes() == [] and chat.row(Conversation).state == "confirming"  # no yes, no STOP, not closed


async def test_received_and_wait_guesses_write_nothing(session_factory):
    chat = await start(session_factory, ai=make_ai('{"intent": "wait"}'))
    assert "take your time" in await chat.say("blorp") and chat.row(Conversation).state == "open"
    other = await start(session_factory, awb="AWB2", ai=make_ai('{"intent": "received"}'))
    await other.say("blorp")
    assert other.row(ChatDraft).needs_desk and other.writes() == [] and chat.writes() == []


async def test_a_real_stop_still_works_at_once(session_factory):
    seen = []
    chat = await start(session_factory, ai=make_ai('{"intent": "unsure"}', seen))
    await chat.say("STOP")
    assert seen == [] and chat.row(Conversation).state == "opted_out"


@pytest.mark.parametrize("enabled, key, is_on", [(False, "a-key", False), (True, "", False), (True, "a-key", True)])
def test_the_ai_needs_the_switch_and_a_key(open_app, enabled, key, is_on):
    open_app(llm_enabled=enabled, llm_api_key=key)
    assert (app.state.ai is not None) is is_on


def test_the_round_2_messages_are_unclear_to_the_rules():
    lines = [json.loads(line) for line in open("tests/unclear_messages_round2.jsonl", encoding="utf-8")]
    old = {json.loads(line)["text"] for line in open("tests/unclear_messages.jsonl", encoding="utf-8")}
    assert len(lines) == 25 and {line["expected"] for line in lines} == set(AI_INTENTS)
    for line in lines:
        assert understand(line["text"], date(2026, 12, 28)).intent == "unsure" and not may_hold_address(line["text"])
        assert line["text"] not in old


@pytest.mark.parametrize("correct, wrong, on", [(20, 2, True), (20, 3, False), (4, 0, False), (5, 0, True)])
def test_the_decision_rule(correct, wrong, on):
    assert should_turn_on({"correct": 4, "wrong": 0}, {"correct": correct, "wrong": wrong}) is on

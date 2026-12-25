"""The AI fallback: masked input, only known labels, and never a write by itself."""

import json
from types import SimpleNamespace

import httpx
import pytest

from app.ai_fallback import AI_INTENTS, PROMPT, AiFallback, mask_text
from app.models import ChatDraft
from app.safe_words import SAFE_WORDS
from tests.test_agent import start

SHIPMENT = SimpleNamespace(customer_name="Kavya Rao", customer_phone="9876543210", address_line1="Flat 7, Secret Street",
                           landmark="Old Temple", pincode="400013")


def make_ai(answer, seen=None, status=200):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(status, json={"choices": [{"message": {"content": answer}}]})
    return AiFallback("llm-key", "https://llm.test/v1", "some-model", transport=httpx.MockTransport(handler))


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
    assert "yes" not in AI_INTENTS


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
    ("I am Ramesh Kumar and I will think about it", "i am [hidden] and i will think about it"),
    ("I'm ramesh from the office", "i'm [hidden] from the office"),
    ("My name is Ramesh, not sure what happened", "my name is [hidden] , not sure what happened"),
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
    for word in ("jeeta", "asha", "rose", "garden", "road", "nagar", "house", "gali", "temple", "मंदिर", "நகர்"):
        assert word not in SAFE_WORDS

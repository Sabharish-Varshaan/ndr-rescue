"""The AI fallback: masked input, only known labels, and never a write by itself."""

import json
from types import SimpleNamespace

import httpx
import pytest

from app.ai_fallback import AI_INTENTS, AiFallback, mask_text
from app.models import ChatDraft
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
    masked = mask_text(f"call {text} please", SHIPMENT)
    assert masked.startswith("call ") and masked.endswith(" please")
    assert sum(letter.isdigit() for letter in masked) <= 2  # at most the 91 of +91
    assert "example" not in masked

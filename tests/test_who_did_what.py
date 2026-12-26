"""Two general causes: someone else already took the parcel, and the customer needs time to decide."""

from datetime import date

import pytest

from app.models import ChatDraft, Conversation
from app.understand import understand
from tests.test_agent import start

MONDAY = date(2026, 12, 28)


def intents(texts):
    return {text: understand(text, MONDAY).intent for text in texts}


def test_someone_else_took_it():
    texts = ["My neighbour took it for me last night", "my son collected it yesterday", "the watchman has it", "security guard received it",
             "my wife already took the parcel", "It was handed to my brother", "they gave it to my neighbour", "my sister picked it up" ,
             "biwi ne us din le liya tha", "padosi ne le liya", "bhai ne parcel le liya hai kal", "mummy ko de diya tha",
             "सामान तो मेरे पति ने ले लिया था", "पड़ोसी ने ले लिया", "भाई को दे दिया था",
             "என் கணவர் ஏற்கனவே வாங்கி வைத்தார்", "பக்கத்து வீட்டுக்காரர் வாங்கிட்டார்", "அம்மா வாங்கிக்கிட்டாங்க", "enga amma vaangitanga"]
    assert {t: i for t, i in intents(texts).items() if i != "received"} == {}


def test_someone_else_did_not_take_it():
    texts = ["my neighbour will take it", "my son will take it tomorrow", "can my neighbour take it?", "has my neighbour taken it?", "padosi le lega",
             "meri biwi le legi kal", "My neighbour took my cash, come tomorrow", "my brother ordered it, he will take it", "nobody took it",
             "kisi ne nahi liya", "padosi ne nahi liya", "neighbour ko de dena", "give it to my neighbour", "leave it with the guard",
             "it can be left with the guard", "पड़ोसी को दे देना", "पड़ोसी ने नहीं लिया", "भाई को पैसे दे दिया था", "என் தம்பி வாங்கிப்பான்",
             "அம்மா வாங்கினால் பரவாயில்லை", "someone else took it, not me", "The driver took it back", "my brother took it back",
             "if my wife took it then ok", "security ko de diya karo"]
    assert {t: i for t, i in intents(texts).items() if i == "received"} == {}


def test_needs_time():
    texts = ["Hmm let me think about it", "I'll think and tell you", "I will let you know", "need some time to decide", "give me some time",
             "ask me later", "I'll ask my husband and tell you", "I will tell you tomorrow", "not sure yet", "not now", "I haven't decided",
             "soch ke batata hoon", "baad mein batati hoon", "kal bataunga", "thoda time do", "thoda time chahiye", "pati se puch ke bataungi",
             "सोचकर बताता हूँ", "बाद में बताऊंगी", "कल बताऊँगा", "देखते हैं, अभी कुछ कह नहीं सकते", "थोड़ा समय दीजिए",
             "யோசித்து சொல்கிறேன்", "பிறகு சொல்கிறேன்", "நாளைக்கு சொல்கிறேன்", "கொஞ்சம் நேரம் கொடுங்கள்", "yosichu solren"]
    assert {t: i for t, i in intents(texts).items() if i != "wait"} == {}


@pytest.mark.parametrize("text, intent", [
    ("deliver later", "slot"), ("baad mein bhejo", "slot"), ("call me later", "slot"), ("let me know when you come", "slot"),
    ("I think tomorrow evening is ok", "slot"), ("give me time till Monday evening", "slot"), ("let me think... ok send it tomorrow", "slot"),
    ("not now, tomorrow", "slot"), ("I'll ask my son to take it on Tuesday", "slot"), ("abhi nahi, kal bhejo", "slot"),
    ("main soch raha tha ki kal bhej do", "slot"), ("I'll tell you the address: House 14, near bus stop, 400021", "address"),
    ("I thought about it, return it", "rto"), ("let me think, any discount?", "discount"), ("time batao", "unsure"),
    # the wrong matches behind the misreads
    ("Where did this message come from?", "who"), ("how did this come to me", "who"), ("ye message kahan se aaya", "who"),
    ("please come", "slot"), ("வாங்க", "slot"), ("நாளைக்கு வாங்க", "slot"), ("நான் வாங்கிக்கிறேன்", "slot"), ("naan vaangikaren", "slot"),
    ("நான் ஊரில் இல்லை, வந்த பிறகு கொடுங்கள்", "slot"),  # really a delivery request
])
def test_a_real_request_wins(text, intent):
    assert understand(text, MONDAY).intent == intent


@pytest.mark.parametrize("text", ["My neighbour took it last night", "padosi ne le liya", "पड़ोसी ने ले लिया", "அம்மா வாங்கிக்கிட்டாங்க"])
async def test_taken_by_someone_else_flags_the_desk_and_writes_nothing(session_factory, text):
    chat = await start(session_factory)
    assert await chat.say(text) != ""
    assert chat.row(ChatDraft).needs_desk and chat.row(Conversation).outcome == "received" and chat.writes() == []


async def test_needs_time_keeps_the_chat_open(session_factory):
    chat = await start(session_factory)
    for _ in range(3):  # never "not understood twice"
        assert "take your time" in await chat.say("I'll think and tell you")
    assert chat.row(Conversation).state == "open" and not chat.row(ChatDraft).needs_desk and chat.writes() == []


async def test_needs_time_at_the_confirm_step_saves_nothing_until_a_yes(session_factory):
    chat = await start(session_factory)
    await chat.say("tomorrow evening")
    assert "take your time" in await chat.say("let me think")
    assert chat.writes() == [] and chat.row(Conversation).state == "confirming"
    await chat.say("yes")
    assert chat.slots() == [("2026-12-29", "evening")]


async def test_needs_time_after_a_saved_change_says_it_is_done(session_factory):
    chat = await start(session_factory)
    await chat.say("tomorrow evening", "yes")
    assert "take your time" not in await chat.say("let me think")
    assert len(chat.writes()) == 1

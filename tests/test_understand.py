"""One message in, one intent out."""

from datetime import date

import pytest

from app.understand import understand

MONDAY = date(2026, 12, 28)


@pytest.mark.parametrize("text, intent", [
    # correction 1: "stop" inside an address
    ("House 14, near bus stop, 400021", "address"), ("Flat 3, opposite bus stop, pincode 560038", "address"),
    ("STOP", "opt_out"), ("stop!!", "opt_out"), ("Please stop", "opt_out"), ("Stop messaging, idiots", "opt_out"),
    ("Don't send me any more messages", "opt_out"), ("stop bhejna band karo", "opt_out"), ("message mat bhejo", "opt_out"),
    ("मैसेज मत भेजो", "opt_out"), ("மெசேஜ் அனுப்ப வேண்டாம்", "opt_out"),
    ("You people are useless idiots, stop wasting my time", "abuse"), ("don't stop the delivery, come tomorrow", "slot"),
    # correction 3: negation
    ("don't return it, send it tomorrow", "slot"), ("I don't want a discount, just deliver", "slot"),
    ("don't cancel", "slot"), ("cancel mat karo, kal bhejo", "slot"), ("रद्द मत करो, कल भेजो", "slot"),
    ("ரத்து செய்ய வேண்டாம், நாளை அனுப்புங்கள்", "slot"), ("discount nahi chahiye, bas bhej do", "slot"),
    ("I can't pay online, come tomorrow evening", "slot"), ("nahi chahiye kal, parso bhejo", "slot"),
    # correction 4: abuse plus a request
    ("useless service, return it", "rto"), ("bekaar log ho, kal shaam ko bhejo", "slot"), ("idiots! send me the UPI link", "prepaid"),
    ("बेकार सर्विस, वापस ले जाओ", "rto"), ("This is the worst company, go to hell", "abuse"),
    # correction 5
    ("No discount? Then return it", "rto"), ("discount nahi to wapas le jao", "rto"), ("Any discount? If not, cancel it", "rto"),
    ("Give me 20% discount and I will accept it", "discount"), ("refund do", "discount"), ("छूट दो", "discount"),
    ("I'm free tomorrow evening", "slot"), ("Discount Store ke paas, House 14, 400021", "address"),
    ("I will return on Wednesday, deliver then", "slot"), ("main parso wapas aaunga, tab bhejna", "slot"),
    ("What is the cricket score today?", "off_topic"), ("आज मैच कौन जीता?", "off_topic"),
    # someone else ordered it, but they accept it
    ("My brother ordered it, we will accept it", "slot"), ("bete ne order kiya tha, main le lunga", "slot"), ("I won't take it", "rto"),
    ("nahi lunga", "rto"), ("Discount do toh le lunga", "discount"),
    # already received
    ("parcel deliver ho gaya", "received"), ("I haven't received it yet", "slot"), ("I received your message, come tomorrow", "slot"),
    ("I got it yesterday", "received"), ("parcel nahi mila", "slot"), ("पार्सल अभी नहीं मिला", "slot"), ("பார்சல் வரவில்லை", "slot"),
    ("got my parcel yesterday", "received"), ("message mil gaya, kal aana", "slot"),
    # who are you
    ("is this fraud?", "who"), ("Is this message genuine?", "who"), ("fraud company", "abuse"), ("Who are you? I never ordered this", "rto"), ("Aaj match kaun jeeta?", "off_topic"),
    # Tamil in English letters
    ("enakku vendaam, thiruppi anuppunga", "rto"), ("cancel panna vendaam, naalaikku vaanga", "slot"), ("message anuppadheenga", "opt_out"),
    # found by a second batch of new messages
    ("ye maine nahi mangwaya", "rto"), ("कुछ कम करो दाम", "discount"), ("மெசேஜ் பண்ணாதீங்க", "opt_out"),
    ("Stop, wait. Deliver on Wednesday", "slot"), ("STOP. Leave me alone", "opt_out"), ("Please return my call tomorrow", "slot"),
    ("I have cash now, no need of online payment, come tomorrow", "slot"),
    ("I never ordered this", "rto"), ("இனி வேண்டாம்", "rto"), ("hello", "greeting"), ("asdf qwerty", "unsure"), ("", "unsure"),
])
def test_intent(text, intent):
    assert understand(text, MONDAY).intent == intent


@pytest.mark.parametrize("text, intent", [
    ("Yes, correct", "yes"), ("Haan sahi hai", "yes"), ("हाँ, सही है", "yes"), ("ஆம், சரி", "yes"), ("👍", "yes"), ("ok thanks", "yes"),
    ("Yes, idiots", "yes"), ("Yes?", "unsure"), ("No", "no"), ("galat hai", "no"), ("not correct", "no"), ("வேண்டாம்", "no"),
    ("yes but give discount", "discount"), ("No, evening", "slot"), ("yes, tomorrow evening", "slot"),
])
def test_answers_at_the_confirm_step(text, intent):
    assert understand(text, MONDAY, confirming=True).intent == intent

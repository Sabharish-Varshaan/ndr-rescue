"""Every template exists in 4 languages, reads as that language, and promises nothing."""

from datetime import date

import pytest

from app.language import detect_language
from app.replies import _TEMPLATES, LANGUAGES, day_name, render, slot_name

VALUES = {"brand": "Plum", "line1": "Flat 3", "landmark": "ATM", "pincode": "400021"}


@pytest.mark.parametrize("name", _TEMPLATES)
def test_template_in_every_language(name):
    assert len(_TEMPLATES[name]) == len(LANGUAGES)
    for language in LANGUAGES:
        day = day_name(date(2026, 12, 30), language)
        text = render(name, language, **VALUES, day=day, days=day, slot=slot_name("morning", language))
        assert "{" not in text
        assert detect_language(text) == language


PROMISES = ("discount", "refund", "free", "cashback", "money back", "coupon", "offer", "waive", "compensat", "%", "₹", "rs.",
            "chhoot", "muft", "paise wapas", "paisa wapas", "sasta",
            "छूट", "रिफंड", "मुफ्त", "मुफ़्त", "फ्री", "फ़्री", "पैसे वापस", "कैशबैक",
            "தள்ளுபடி", "இலவச", "பணம் திரும்ப", "ரீஃபண்ட்", "கேஷ்பேக்")


def test_only_the_refusals_mention_money_back():
    for name, texts in _TEMPLATES.items():
        found = [word for text in texts for word in PROMISES if word in text.lower()]
        assert name.startswith("refuse_discount") or not found, (name, found)


def test_the_refusals_say_no():
    for name in ("refuse_discount", "refuse_discount_short"):
        for text, no in zip(_TEMPLATES[name], ("cannot offer", "nahi de sakte", "नहीं दे सकते", "வழங்க முடியாது")):
            assert no in text

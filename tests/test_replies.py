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


@pytest.mark.parametrize("words", [("discount", "refund", "free", "%", "₹"), ("छूट", "रिफंड", "मुफ्त"), ("தள்ளுபடி", "இலவச")])
def test_only_the_refusals_mention_money_back(words):
    for name, texts in _TEMPLATES.items():
        if not name.startswith("refuse_discount"):
            assert not any(word in text.lower() for text in texts for word in words)

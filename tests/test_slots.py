"""Language detection, reading days and slots, and the date rules."""

from datetime import date, datetime

import pytest

from app.language import detect_language, guess_language
from app.slots import IST, check_slot, nearest_valid_days, read_slot

MONDAY = date(2026, 12, 28)


def at(day, hour=10):
    return datetime(2026, 12, day, hour, tzinfo=IST)


@pytest.mark.parametrize("text, expected", [
    ("Please come tomorrow", "en"), ("kal aa jao bhaiya", "hinglish"), ("कल आ जाइए", "hi"), ("நாளை வாருங்கள்", "ta"),
    ("Paytm chalega?", "hinglish"), ("naalaikku vaanga", "ta"), ("order cancel pannunga", "ta"), ("OK", "hi"), ("STOP", "hi"), ("400021", "hi"), ("Sorry, 411021 hai", "hinglish"),
])
def test_detect_language_keeps_current_when_no_clue(text, expected):
    assert detect_language(text, "hi") == expected


def test_guess_language():
    assert guess_language("hi", "Chennai") == "hi"
    assert guess_language(None, "Chennai") == "ta"
    assert guess_language(None, "Patna") == "hi"
    assert guess_language(None, "Pune") == "en"
    assert guess_language(None, None) == "en"


@pytest.mark.parametrize("text, days, slots", [
    ("day after tomorrow evening", [30], ["evening"]),
    ("நாளை மறுநாள் மாலை", [30], ["evening"]),
    ("நாளைக்கு காலையில்", [29], ["morning"]),
    ("kal nahi, parso shaam", [30], ["evening"]),
    ("kal nahi parso subah", [30], ["morning"]),
    ("kal ghar pe nahi tha, parso subah bhejo", [30], ["morning"]),
    ("not tomorrow, Wednesday afternoon", [30], ["afternoon"]),
    ("tomorrow, not in the morning, evening", [29], ["evening"]),
    ("kal subah nahi, shaam ko", [29], ["evening"]),
    ("kal shaam ko nahi, parso subah", [30], ["morning"]),
    ("I have no cash today, come tomorrow evening", [29], ["evening"]),
    ("Good morning, tomorrow evening please", [29], ["evening"]),
    ("30 Dec morning", [30], ["morning"]), ("30/12 morning", [30], ["morning"]), ("on the 30th", [30], []),
    ("30 तारीख दोपहर", [30], ["afternoon"]), ("30 தேதி மதியம்", [30], ["afternoon"]),
    ("बुधवार शाम", [30], ["evening"]), ("வியாழக்கிழமை காலை", [31], ["morning"]), ("budhwar subah", [30], ["morning"]),
    ("tomorrow or Wednesday", [29, 30], []), ("today evening", [28], ["evening"]), ("this evening", [28], ["evening"]),
    # clock times
    ("tomorrow 5 pm", [29], ["evening"]), ("kal 10 baje", [29], ["morning"]), ("कल 2 बजे के बाद", [29], ["afternoon"]),
    ("tomorrow after 6", [29], ["evening"]), ("kal shaam 8 baje", [29], ["evening"]), ("kal raat 8 baje", [29], []),
    ("tomorrow before 5 pm", [29], []), ("kal subah nahi, 5 baje", [29], ["evening"]), ("tomorrow 4-6 pm", [29], ["evening"]),
    ("after 2 days", [30], []), ("நாளை 5 மணிக்கு", [29], ["evening"]), ("tomorrow 11 pm", [29], []),
    ("the day after, evening", [30], ["evening"]), ("Wednesday before lunch", [30], ["morning"]),
    # Tamil in English letters
    ("nalaiku maalaila", [29], ["evening"]), ("naalai marunaal madhiyam", [30], ["afternoon"]),
    ("naalaikku vendaam, budhan kizhamai kaalai", [30], ["morning"]), ("the day after tomorrow morning", [30], ["morning"]),
])
def test_read_slot(text, days, slots):
    request = read_slot(text, MONDAY)
    assert ([day.day for day in request.days], request.slots) == (days, slots)


def test_date_without_month_rolls_into_next_month():
    assert read_slot("2nd evening", MONDAY).days == [date(2027, 1, 2)]
    assert read_slot("2 January", MONDAY).days == [date(2027, 1, 2)]


def test_date_rules():
    friday = at(25)
    assert check_slot(date(2026, 12, 27), "morning", friday) == "sunday"
    assert check_slot(date(2026, 12, 28), "morning", friday) is None
    assert check_slot(date(2026, 12, 29), "morning", friday) == "too_far"
    assert check_slot(date(2026, 12, 24), "morning", friday) == "past"
    assert check_slot(date(2026, 12, 25), "morning", at(25, 13)) == "slot_over"
    assert check_slot(date(2026, 12, 25), "evening", at(25, 13)) is None


def test_sunday_offers_saturday_and_monday():
    assert nearest_valid_days(date(2026, 12, 27), "evening", at(25)) == [date(2026, 12, 26), date(2026, 12, 28)]


def test_today_is_ist_not_utc():
    from datetime import timezone
    from app.slots import today_ist
    assert today_ist(datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc)) == MONDAY  # 01:30 IST, next day

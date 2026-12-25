"""Read a delivery day and slot from a message, and check them against the TMS rules.

TMS rules: today to 3 days ahead (IST), never Sunday, slot = morning / afternoon / evening.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta, timezone

from app.language import has_word, normalize, word_pattern

IST = timezone(timedelta(hours=5, minutes=30))
MAX_DAYS_AHEAD = 3
SUNDAY = 6
# Assumption: the hour (IST) when each slot is over, so we do not book "this morning" at 6 pm.
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}

# Longest phrases first: "day after tomorrow" contains "tomorrow".
RELATIVE_DAYS = (
    (2, ("day after tomorrow", "day after tmrw", "day after tmr", "the day after(?! t)", "parson?", "parso+n?", "परसों", "परसो",
         "நாளை ?மறுநாள்", "நாளை மறுநாள்", "நாளன்னைக்கு", "மறுநாள்")),
    (1, ("tomorrow", "tomorow", "tommorow", "tommorrow", "tmrw", "tmr", "tmw", "2moro", "kal", "कल", "நாளை", "நாளைக்கு")),
    (0, ("today", "tonight", "aaj", "आज", "இன்று", "இன்றைக்கு", "இன்னைக்கு", "இன்னிக்கு",
         "this(?= (?:morning|afternoon|evening))")),
)
WEEKDAYS = (
    (0, ("monday", "mon", "som[vw]aa?r", "सोमवार", "मंडे", "திங்கள்", "திங்கட்")),
    (1, ("tuesday", "tues?", "mangal[vw]aa?r", "मंगलवार", "செவ்வாய்")),
    (2, ("wednesday", "wed", "budh[vw]aa?r", "बुधवार", "புதன்")),
    (3, ("thursday", "thurs?", "guru[vw]aa?r", "veer[vw]aa?r", "गुरुवार", "गुरूवार", "वीरवार", "बृहस्पतिवार", "வியாழ")),
    (4, ("friday", "fri", "shukr[vw]aa?r", "shukra[vw]aa?r", "शुक्रवार", "வெள்ளி")),
    (5, ("saturday", "sat", "shani[vw]aa?r", "शनिवार", "சனி")),
    (6, ("sunday", "sun", "ra[vw]i[vw]aa?r", "it[vw]aa?r", "रविवार", "इतवार", "संडे", "ஞாயி")),
)
MONTHS = (
    ("jan(?:uary)?", "जनवरी", "ஜனவரி"), ("feb(?:ruary)?", "फरवरी", "பிப்ரவரி"), ("mar(?:ch)?", "मार्च", "மார்ச்"),
    ("apr(?:il)?", "अप्रैल", "ஏப்ரல்"), ("may", "मई", "மே"), ("june?", "जून", "ஜூன்"),
    ("july?", "जुलाई", "ஜூலை"), ("aug(?:ust)?", "अगस्त", "ஆகஸ்ட்"), ("sep(?:t|tember)?", "सितंबर", "செப்டம்பர்"),
    ("oct(?:ober)?", "अक्टूबर", "அக்டோபர்"), ("nov(?:ember)?", "नवंबर", "நவம்பர்"), ("dec(?:ember)?", "दिसंबर", "டிசம்பர்"),
)
SLOT_WORDS = (
    ("morning", ("morning", "forenoon", "subah", "subha", "savere", "सुबह", "सवेरे", "காலை")),
    ("afternoon", ("afternoon", "noon", "dopahar", "dopaher", "dopehar", "dupahar", "दोपहर", "மதிய", "பிற்பகல்")),
    ("evening", ("evening", "eve", "shaam", "sham", "शाम", "மாலை", "சாயங்கால", "சாயந்திர")),
)
GREETINGS = re.compile(r"good (morning|afternoon|evening)|(காலை|மதிய|மாலை) வணக்கம்")
# A time that is not one of the three slots, so we must ask.
VAGUE_TIME = (r"\d{1,2}(?::\d\d)? ?(?:am|pm|baje|o'clock)", r"\d{1,2} ?बजे", r"\d{1,2} ?மணி", "night", "tonight", "raat",
              "रात", "இரவு", "later", "any ?time", "kabhi bhi", "baad mein", "बाद में", "कभी भी", "பிறகு", "எப்போது வேண்டுமானாலும்")

CLAUSE_SPLIT = re.compile(r"[,.!?;।\n]+|(?<![a-z])(?:but|lekin|magar)(?![a-z])|लेकिन|मगर|ஆனால்")
# In these clauses a day is not a request: "kal ghar pe nahi tha", "I'm busy tomorrow".
NOT_AVAILABLE = ("tha", "thi", "था", "थी", "थे", "was", "were", "wasn't", "yesterday", "busy", "out", "travell?ing", "away",
                 "bahar", "बाहर", "व्यस्त", "வெளியூர்", "வெளியே", "நேற்று")
NEGATIVE_BEFORE = re.compile(
    r"(?:(?<![a-z])(?:not|don't|dont|do not|can't|cannot|won't|never|no(?= (?:cash|money|one)))"
    r"(?: (?:be|come|send|deliver|bring|it|home|available|free|there|at|on|in|the|me|this|do|want|cash|money|one|by|for))*"
    r"|(?<![a-z])nahin? chahiye|नहीं चाहिए) ?$")
_VERB = r"(?!bhej|aana|aao|send|come|deliver|भेज|आइए|आना|வா|அனுப்பு)"
NEGATIVE_AFTER = re.compile(
    rf"^ ?(?:{_VERB}[^ ]+ ){{0,4}}(?:(?:nahin?|mat|not|won't|can't|cannot|isn't|doesn't|no good)(?![a-z])(?! to(?:h)?(?![a-z]))"
    r"|नहीं(?! तो)|मत(?= |$)|வேண்டாம்|இல்லை|முடியாது|மாட்டேன்)")


@dataclass
class SlotRequest:
    """What a message says about the day and slot."""
    days: list = field(default_factory=list)       # wanted dates, no repeats
    slots: list = field(default_factory=list)      # wanted slots, no repeats
    day_refused: bool = False                      # "not tomorrow"
    slot_refused: bool = False                     # "not in the morning"
    vague_time: bool = False                       # "5 pm", "night"

    def found(self):
        return bool(self.days or self.slots or self.day_refused or self.slot_refused or self.vague_time)


def today_ist(now):
    return now.astimezone(IST).date()


# ---------- reading ----------

def _month_number(word):
    for number, names in enumerate(MONTHS, 1):
        if any(re.fullmatch(name, word) for name in names):
            return number
    return None


def _make_date(day, month, today):
    """Build the next such date. Without a month, use this month or the next one. None if impossible."""
    year = today.year
    try:
        if month is None:
            month = today.month if day >= today.day else today.month % 12 + 1
            year += month < today.month
            return date(year, month, day)
        found = date(year, month, day)
        return found if found >= today - timedelta(days=180) else date(year + 1, month, day)
    except ValueError:
        return None


def _find_dates(clause, today):
    """Calendar dates like "30 Dec", "Dec 30", "30/12", "30 tarikh". Returns [(start, end, date)]."""
    month_names = "|".join(name for names in MONTHS for name in names)
    patterns = (
        rf"(?<!\d)(?P<d>\d{{1,2}})(?:st|nd|rd|th)? ?(?:of )?(?P<m>{month_names})(?![a-z])",
        rf"(?<![a-z])(?P<m>{month_names}) (?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)",
        r"(?<![\d/-])(?P<d>\d{1,2})[/-](?P<n>\d{1,2})(?:[/-]\d{2,4})?(?![\d/-])",
        r"(?<!\d)(?P<d>\d{1,2})(?:st|nd|rd|th)(?![a-z])",
        r"(?<!\d)(?P<d>\d{1,2}) ?(?:tarikh|tareekh|taarikh|तारीख|(?:ஆம் ?)?தேதி)",
    )
    found = []
    for pattern in patterns:
        for match in re.finditer(pattern, clause):
            if any(match.start() < end and start < match.end() for start, end, _ in found):
                continue
            parts = match.groupdict()
            month = int(parts["n"]) if parts.get("n") else _month_number(parts["m"]) if parts.get("m") else None
            day = _make_date(int(parts["d"]), month, today)
            if day:
                found.append((match.start(), match.end(), day))
    return found


def _find_days(clause, today):
    """Every day named in one clause, in order. Returns [(start, end, date)]."""
    found = _find_dates(clause, today)

    def add(match, day):
        if not any(match.start() < end and start < match.end() for start, end, _ in found):
            found.append((match.start(), match.end(), day))

    for match in re.finditer(r"(?:in|after) ([1-9]) days?|([1-9]) (?:din|दिन|நாள்|நாட்கள்) ?(?:ke )?(?:baad|में|बाद|கழித்து)", clause):
        add(match, today + timedelta(days=int(match.group(1) or match.group(2))))
    for offset, words in RELATIVE_DAYS:
        for match in word_pattern(words).finditer(clause):
            add(match, today + timedelta(days=offset))
    for weekday, words in WEEKDAYS:
        for match in word_pattern(words).finditer(clause):
            add(match, today + timedelta(days=(weekday - today.weekday()) % 7))
    return sorted(found)


def _find_slots(clause):
    return sorted((match.start(), match.end(), slot)
                  for slot, words in SLOT_WORDS for match in word_pattern(words).finditer(clause))


def read_slot(text, today):
    """Read the wanted day(s) and slot(s), leaving out refused ones ("kal nahi, parso shaam")."""
    text = GREETINGS.sub(" ", normalize(text))
    request = SlotRequest(vague_time=has_word(text, VAGUE_TIME))
    maybe_days = []  # days whose slot was refused: "kal subah nahi"

    for clause in CLAUSE_SPLIT.split(text):
        clause = clause.strip()
        days, slots = _find_days(clause, today), _find_slots(clause)
        unavailable = has_word(clause, NOT_AVAILABLE)
        marks = sorted([(s, e, "day", v) for s, e, v in days] + [(s, e, "slot", v) for s, e, v in slots])
        for index, (start, end, kind, value) in enumerate(marks):
            before = clause[marks[index - 1][1] if index else 0:start]
            after = clause[end:marks[index + 1][0] if index + 1 < len(marks) else len(clause)]
            refused = unavailable or NEGATIVE_BEFORE.search(before) or NEGATIVE_AFTER.search(after)
            if kind == "day":
                if refused:
                    request.day_refused = True
                elif value not in request.days:
                    request.days.append(value)
            elif refused:
                request.slot_refused = True
                if index and marks[index - 1][2] == "day":
                    maybe_days.append(marks[index - 1][3])
            elif value not in request.slots:
                request.slots.append(value)

    if len(request.days) > 1:  # "kal shaam nahi, parso subah": drop the day whose slot was refused
        request.days = [day for day in request.days if day not in maybe_days] or request.days
    return request


# ---------- checking ----------

def slot_is_over(day, slot, now):
    now = now.astimezone(IST)
    return day == now.date() and slot is not None and now.hour >= SLOT_ENDS[slot]


def check_slot(day, slot, now):
    """Return None if we can book it, else "past", "too_far", "sunday" or "slot_over". slot may be None."""
    today = today_ist(now)
    if day < today:
        return "past"
    if day > today + timedelta(days=MAX_DAYS_AHEAD):
        return "too_far"
    if day.weekday() == SUNDAY:
        return "sunday"
    # With no slot chosen yet, today is only possible while its last slot is still open.
    if slot_is_over(day, slot or "evening", now):
        return "slot_over"
    return None


def nearest_valid_days(wanted, slot, now, count=2):
    """The valid days closest to the wanted one, in calendar order."""
    today = today_ist(now)
    window = [today + timedelta(days=n) for n in range(MAX_DAYS_AHEAD + 1)]
    valid = [day for day in window if check_slot(day, slot, now) is None]
    return sorted(sorted(valid, key=lambda day: abs((day - wanted).days))[:count])

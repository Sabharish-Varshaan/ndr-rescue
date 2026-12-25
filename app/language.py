"""Language helpers: clean the text, match words in any script, and detect the language.

Languages: "en" (English), "hinglish" (Hindi in Roman letters), "hi" (Hindi script), "ta" (Tamil script).
"""

import functools
import re
import unicodedata

HINDI = "\u0900-\u097f"
TAMIL = "\u0b80-\u0bff"

TAMIL_CITIES = {"chennai", "coimbatore"}
HINDI_CITIES = {"delhi", "lucknow", "patna", "jaipur", "mumbai"}

# Words that exist in only one of the two languages. Shared words (ok, stop, sorry, address) are left out.
HINGLISH_WORDS = set("""
haan haa han nahi nahin nai hai hain ho hoon hu tha thi kal parso aaj subah dopahar shaam mein mera meri
mujhe maine kya kyun kaun kab kahan karo karna karein kar bhej bhejo bhejna bhejo dena dijiye chahiye lena lunga
lungi galat sahi theek thik ghar pata paas ke ka ki ko se pe toh aur ab abhi wapas jao aao aa bhai bhaiya ji
pagal bekaar tum aap log mat band nakad paisa paise thoda batao accha jeeta bilkul pakka zaroor tarikh baje
makan gali chalega chahta chahte chahti raha rahi rahe hua gaya doon sakta sakte dimaag ghatiya chor yaar matlab phir pehle raat
""".split())
# Tamil in English letters ("naalaikku kaalaila vaanga"). People spell it in many ways, so these are patterns.
ROMAN_TAMIL = re.compile(
    r"na+la[iy]\w*|maru ?na+l\w*|inn(?:ai|i)k+[ui]|indru|ka+lai(?:la|yil\w*)?|kaalela|ma+lai(?:la|yil\w*)|maalai|"
    r"sa+ya(?:nga+l|ndh?i|nth?i)\w*|ma(?:dh|th|t)i?ya+n?a?m\w*|va+nga|varu\w+nga|kondu|anupp\w*|ven[ud]\w*m|venda+m?|illai?|"
    r"a+ma+m?|sari|seri|pann\w*|mugavari|arugil|pakka(?:m|thula|thil)|enakku|ennakku|naa?n|neengal?|yaa?ru?|"
    r"vandh?[au]\w*|vanth\w*|thirupp?i|mudiy\w*|epp(?:o|adi)\w*")
ENGLISH_WORDS = set("""
the i i'm i'll it is are was am my me you your we this that that's a an of to for in at not don't can can't will
want please come send deliver tomorrow today day after morning afternoon evening correct wrong right never
ordered return pay instead have did what who how where when and but with near house still good looks go ahead
then just isn't been need better thanks thank take give keep monday tuesday wednesday thursday friday saturday
""".split())


def ascii_digits(text):
    """Turn Hindi and Tamil digits into 0-9, so "२२६०१०" becomes "226010"."""
    return "".join(str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() else ch for ch in text)


def normalize(text):
    """Lower case, plain digits and quotes, one way to write each Hindi letter (the nukta dot is removed)."""
    text = unicodedata.normalize("NFC", ascii_digits(text)).replace("\u093c", "")
    text = text.replace("।", ".")  # the Hindi full stop sits inside the Hindi letter range
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u200d", "").replace("\u200c", "")
    return re.sub(r"[ \t]+", " ", text.lower()).strip()


@functools.lru_cache(maxsize=None)
def word_pattern(words):
    """Build one regex from a tuple of words (each may itself be a small regex).

    Python's \\b does not work for Hindi and Tamil, because vowel signs are not "word" characters.
    So we check the letters on both sides ourselves. Tamil adds endings to words (நாளை -> நாளைக்கு),
    so a match may be followed by more Tamil letters.
    """
    joined = "|".join(word.replace("\u093c", "") for word in words)
    return re.compile(f"(?<![a-z0-9{HINDI}{TAMIL}])(?:{joined})(?![a-z0-9{HINDI}])")


def has_word(text, words):
    """True if any of the words is in the (normalized) text."""
    return word_pattern(tuple(words)).search(text) is not None


def tokens(text):
    """Split normalized text into words, dropping punctuation."""
    return re.findall(rf"[a-z0-9']+|[{HINDI}]+|[{TAMIL}]+|👍|✅|🙏", text)


def detect_language(text, current=None):
    """Language of this message. Keeps `current` when the message gives no clue ("OK", "STOP", "400021")."""
    text = normalize(text)
    if re.search(f"[{TAMIL}]", text):
        return "ta"
    if re.search(f"[{HINDI}]", text):
        return "hi"
    words = tokens(text)
    hinglish = sum(word in HINGLISH_WORDS for word in words)
    english = sum(word in ENGLISH_WORDS for word in words)
    tamil = sum(ROMAN_TAMIL.fullmatch(word) is not None for word in words)
    if tamil and tamil >= max(hinglish, english):
        return "ta"  # we have no Roman Tamil templates, so Tamil script is the closest
    if hinglish and hinglish >= english:
        return "hinglish"
    if english:
        return "en"
    return current


def guess_language(preferred_language, city):
    """First guess for the opening message: the TMS field, else the city, else English."""
    if preferred_language in ("en", "hi", "ta", "hinglish"):
        return preferred_language
    city = (city or "").strip().lower()
    if city in TAMIL_CITIES:
        return "ta"
    if city in HINDI_CITIES:
        return "hi"
    return "en"

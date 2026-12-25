"""Read house/street, landmark and pincode from a message. No AI: addresses never leave our server."""

import re
from dataclasses import dataclass

from app.language import ascii_digits, has_word, normalize

PHONE = re.compile(r"(?:\+?91[\s-]?)?(?<!\d)[6-9]\d{9}(?!\d)")
PIN_WORD = r"(?:pin ?code|postal code|zip|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்)"
NUMBER = r"(\d{3} \d{3}|\d{3,10})(?!\d)"
PIN_AFTER_WORD = re.compile(rf"(?<![a-z]){PIN_WORD}(?: ?(?:number|no\.?|is|hai|है|:|-|=))* ?{NUMBER}", re.I)
GOOD_PIN = re.compile(r"(?<![\d/-])([1-9]\d{5}|[1-9]\d{2} \d{3})(?![\d/-])")
# A number of the wrong length at the very end is a mistyped pincode. 4 digits may be a flat number, so not those.
BAD_PIN_AT_END = re.compile(r"(?<![\d/-])(\d{5}|\d{7,8}|0\d{5})\s*(?:hai|है)?[\s.।!]*$", re.I)

_STOP = r"[^,.;।\n]"
NEAR = re.compile(rf"(?<![a-z])(?:landmark|लैंडमार्क|லேண்ட்மார்க்)(?: ?(?:is|hai|:|-))* +({_STOP}+)", re.I)
NEAR_BEFORE = re.compile(rf"(?<![a-z])(?:near(?: to)?|close to|next to|beside)(?: the)? +({_STOP}+)", re.I)
OPPOSITE = re.compile(rf"(?<![a-z])((?:opposite|opp\.?|behind|in front of|adjacent to) +{_STOP}+)", re.I)
NEAR_AFTER = re.compile(rf"({_STOP}+?) +(?:(?:ke|k) +(?:paas|pas)(?![a-z])|के +पास|के +नज़?दीक|அருகில்|அருகே|பக்கத்தில்)(?: +(?:hai|में|है))?", re.I)
OTHER_AFTER = re.compile(rf"({_STOP}+? +(?:ke +(?:saamne|samne|peeche|piche)(?![a-z])|के +(?:सामने|पीछे)|எதிரில்|பின்னால்))", re.I)

ADDRESS_WORDS = re.compile(
    r"address|(?<![a-z])pata (?:galat|badal|change|sahi)|पता(?! (?:नहीं|है|चल))|முகவரி|अड्रेस|एड्रेस|அட்ரஸ்"
    r"|house (?:no|number)|ghar ka number|(?<![a-z])pin ?code|पिन ?कोड|பின் ?கோடு")
_HOUSE_WORDS = (r"flat|house|plot|door|room|shop|villa|h\.? ?no|apt|apartment|makaa?n|ghar|gali|"
                r"मकान|फ्लैट|प्लॉट|घर|गली|வீடு|வீட்டு|பிளாட்|கதவு")
HOUSE = re.compile(rf"(?<![a-z])(?:{_HOUSE_WORDS})(?: ?(?:no\.?|number|नंबर|எண்))? ?[a-z]?[ -]?\d+")
NAMED_HOUSE = re.compile(r"(?<![a-z])(?:villa|bungalow|niwas|kothi|mansion|bhavan)(?![a-z])")

INTRO_WORDS = re.compile(
    r"address|wrong|missing|incorrect|galat|likha|moved|shifted|badal|missing|sorry|"
    r"पता|गलत|बदल|माफ|அட்ரஸ்|முகவரி|தவறு|மன்னிக்க", re.I)
INTRO_PREFIX = re.compile(
    r"^(?:(?:the|my|full|complete|correct|new|old|right|sahi|naya|pura|mera|नया|सही|पूरा|मेरा|சரியான|புதிய|என்) +)*"
    r"(?:(?:address|one|pata|पता|முகவரி|landmark)(?: +(?:is|hai|है))? *[:\-]? *)?"
    r"(?:(?:it is|it's|its|is|please|deliver to|send to|change (?:it )?to|update (?:it )?to|correct it to|haan|yes|no|nahi|sorry)[ :,]+)*", re.I)
FILLER_PART = re.compile(r"^(?:yes|haan|ji|ok|okay|please|thanks|thank you|sorry|hai|है|हाँ|pin|pincode|no|nahi|and|aur|bhai|sir|call(?: me)?|phone|mobile(?: no)?)?$", re.I)

# Used only to decide that the AI may not see a message. Too many matches is fine: we then ask the customer.
PLACE_WORDS = (
    "near", "opposite", "opp", "behind", "beside", "next to", "road", "rd", "street", "lane", "nagar", "colony", "sector", "block", "tower",
    "floor", "society", "apartments?", "building", "complex", "phase", "layout", "chowk", "marg", "mohalla", "village", "district", "landmark",
    "station", "stop", "temple", "mandir", "masjid", "church", "school", "college", "hospital", "market", "mall", "bank", "atm", "park", "garden",
    "house", "flat", "plot", "ga+li", "maka+n", "(?:ke|k) (?:paa?s|saa?mne|pee?che|piche)", "theru", "sa+lai", "vee?du", "veettu", "arugil", "koil", "kovil",
    "ethiril", "pakkathula",
    "रोड", "सड़क", "गली", "मार्ग", "नगर", "कॉलोनी", "कालोनी", "सेक्टर", "ब्लॉक", "मंजिल", "मकान", "फ्लैट", "मोहल्ला", "चौक", "गांव", "गाँव", "जिला",
    "मंदिर", "मस्जिद", "स्कूल", "अस्पताल", "बाजार", "स्टेशन", "के (?:पास|सामने|पीछे|बगल|नजदीक)",
    "தெரு", "சாலை", "ரோடு", "நகர்", "நகரில்", "காலனி", "கோவில்", "கோயில்", "பள்ளி", "மருத்துவமனை", "மாடி", "பிளாட்", "கிராமம்", "நிலையம்",
    "அருகில்", "அருகே", "எதிரில்", "பின்னால்", "பக்கத்தில்", "பக்கத்துல")
# We repeat the address in our confirmation, so these words would look like a promise from us.
PROMISE_WORDS = (
    "free", r"refund\w*", r"discount\w*", "cash ?back", "coupons?", "offers?", "money back", "compensation", "mu+ft", "chh?oo?t", "pais[ae] (?:wapas|vapas)",
    "मुफ्त", "फ्री", "छूट", "रिफंड", "डिस्काउंट", "कैशबैक", "ऑफर", "पैसे वापस",
    "இலவச", "தள்ளுபடி", "ரீஃபண்ட்", "டிஸ்கவுண்ட்", "கேஷ்பேக்", "பணம் திரும்ப")


@dataclass
class AddressParts:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None       # six digits, not yet checked with the TMS
    bad_pincode: bool = False        # a number was given as pincode, but it is not 6 digits

    def found(self):
        return bool(self.line1 or self.landmark or self.pincode or self.bad_pincode)

    def is_full(self):
        """House plus landmark or pincode: surely an address, whatever other words it contains."""
        return bool(self.line1 and (self.landmark or self.pincode or self.bad_pincode))


def _take_pincode(text):
    """Return (text without the pincode, pincode or None, was it bad)."""
    match = PIN_AFTER_WORD.search(text)
    if not match:
        good = list(GOOD_PIN.finditer(text))
        match = good[-1] if good else BAD_PIN_AT_END.search(text)
    if not match:
        return text, None, False
    digits = match.group(1).replace(" ", "")
    rest = text[:match.start()] + " , " + text[match.end():]
    if re.fullmatch(r"[1-9]\d{5}", digits):
        return rest, digits, False
    return rest, None, True


def _take_landmark(text):
    """Return (text without the landmark, landmark or None). "near X" gives "X"; "opposite X" is kept whole."""
    for pattern in (NEAR, NEAR_AFTER, OTHER_AFTER, OPPOSITE, NEAR_BEFORE):
        match = pattern.search(text)
        if match:
            landmark = re.sub(r"^(?:near|और|and|aur) +", "", match.group(1).strip(" -:"), flags=re.I)
            if landmark:
                return text[:match.start()] + " , " + text[match.end():], landmark
    return text, None


def _take_line1(text):
    """What is left, without openings like "The address is wrong. It is ...". Needs a house number or name."""
    text = re.sub(r"(?<![a-z])(no)\.", r"\1", text, flags=re.I)  # "Plot No. 9" is not the end of a sentence
    parts = [part.strip(" -:") for part in re.split(r"[,.!?;।\n]+", text)]
    while parts and not re.search(r"\d", parts[0]) and (INTRO_WORDS.search(parts[0]) or FILLER_PART.match(parts[0])):
        parts.pop(0)
    if parts:
        parts[0] = INTRO_PREFIX.sub("", parts[0]).strip(" -:")
    parts = [part for part in parts if not FILLER_PART.match(part)]
    line1 = ", ".join(parts)
    if re.search(r"\d", line1) or NAMED_HOUSE.search(line1.lower()):
        return line1
    return None


def read_address(text):
    """Split a message into address parts. Anything not found stays None."""
    text = re.sub(r"[ \t]+", " ", PHONE.sub(" ", ascii_digits(text))).strip()
    text, pincode, bad = _take_pincode(text)
    text, landmark = _take_landmark(text)
    return AddressParts(_take_line1(text), landmark, pincode, bad)


def looks_like_address(text, parts):
    """True if this message is about the address, even when no address question was asked."""
    text = normalize(text)
    return bool(ADDRESS_WORDS.search(text) or HOUSE.search(text) or parts.pincode
                or (parts.line1 and (parts.landmark or parts.bad_pincode)))


def may_hold_address(text):
    """Wider than looks_like_address: any digit, place word or address part. Such a message never goes to the AI."""
    parts = read_address(text)
    text = normalize(text)
    return bool(re.search(r"\d", text) or parts.found() or ADDRESS_WORDS.search(text) or has_word(text, PLACE_WORDS))


def sounds_like_promise(text):
    """True for a landmark like "free delivery" or "refund office"."""
    return has_word(normalize(text or ""), PROMISE_WORDS)


def plain_landmark(text):
    """The whole message as a landmark, used only right after we asked for one ("SBI ATM")."""
    text = INTRO_PREFIX.sub("", text.strip(" .,!।")).strip(" .,!।")
    text = re.sub(r"^near +|,? +(?:hai|है)$", "", text, flags=re.I)
    return text if 3 <= len(text) <= 80 and "?" not in text else None

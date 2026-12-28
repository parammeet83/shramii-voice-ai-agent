"""Remove personal details from what a customer said, before any of it leaves this computer.

Patterns cannot recognise every name or address. This is why only the fictional demo customers may
be used, and why anything that still looks personal stops the request.
"""

import re
import unicodedata
import uuid
from dataclasses import dataclass, field

from app.agents.names import MARKER, Span, find_names, find_unknown_words, is_ordinary
from app.database.postgres import get_session_factory
from app.models import Visit
from app.services.seeding import is_demo_customer


class PrivacyError(Exception):
    """The text must not be sent. The message never contains the text."""


@dataclass(frozen=True, slots=True)
class Caller:
    """What the database knows about the customer on the phone."""

    is_demo: bool
    name: str
    phone_number: str
    # Address, landmark, city and postal code
    places: tuple[str, ...]


@dataclass(slots=True)
class Redacted:
    text: str
    # What each marker stands for. It stays here and is never sent.
    hidden: dict[str, str] = field(default_factory=dict)

    def restore(self, text: str) -> str:
        """Put the real words back into something the model returned."""
        for marker, original in self.hidden.items():
            text = text.replace(marker, original)
        return text


def load_caller(visit_id: str) -> Caller:
    with get_session_factory()() as session:
        customer = session.get_one(Visit, uuid.UUID(visit_id)).customer
        places = (customer.address_line, customer.landmark, customer.city, customer.postal_code)
        return Caller(
            is_demo=is_demo_customer(customer.id, customer.phone_number),
            name=customer.full_name,
            phone_number=customer.phone_number,
            places=tuple(place for place in places if place),
        )


# Invisible characters could split a name so that it is not found. The Hindi joiners change only how
# a letter is drawn.
_INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u3164\ufe00-\ufe0f]")
# Very long gaps would make the patterns below slow.
_SPACES = re.compile(r"[ \t]{2,}")
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# Words in the demo addresses that are not personal by themselves
_GENERIC = frozenset(
    """
    flat house plot road street lane near opposite behind beside next the and sample society
    residency apartment apartments building floor block sector phase wing nagar colony park
    garden community school temple bank market mall station bus stop main cross tower towers
    heights hospital clinic shop store gate chowk office center centre metro post city new old
    row bungalow villa complex enclave layout marg path library gym pool playground water tank
    """.split()  # noqa: SIM905
)
_DIGIT_WORD = (
    r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple|shunya|ek|do|teen|char"
    r"|chaar|paanch|panch|chhe|che|chhah|saat|aath|nau|शून्य|एक|दो|तीन|चार|पांच|पाँच|छह|छः|सात|आठ|नौ)"
)
_STOP = (
    r"(?:and|but|so|is|it|i|my|the|please|hai|hain|ho|raha|rahi|rahe|nahi|nahin|kar|karta|karti|aur"
    r"|par|pe|se|ka|ki|ke|mera|mere|meri|hamara|hamare|ghar|makan|main|mein|है|हैं|और|पर|से|मेरा|मेरे"
    r"|kal|aaj|parso|today|tomorrow|morning|evening|subah|shaam|sham|a|any|at|in|to|from|near|next|of"
    r"|rha|rhi|beta|beti|bachche|bachcha|children|kids|son|daughter|बेटा|बेटी|बच्चे|कल|आज|परसों|सुबह|शाम|कोई|किसी|मेरी|हमारा|हमारे|घर|नहीं|रहा|रही|कर|करता|करती|का|की|के|में|मैं)"
)
# Speech has no punctuation. These words start a request, so a place ends before them.
_REQUEST = (
    r"change|cancel|re-?schedule|shift|move|postpone|call|phone|send|how|what|when|can|could|will"
    r"|would|tomorrow|today|kal|fridge|refrigerator|machine|washing|washer|ac|microwave|oven"
    r"|noise|leaks?|leaking|cooling|heating|problem"
)
_GAP = re.compile(r"[ \t]+")
_BEFORE_WORD = re.compile(r"(?<!\S)[^\s,.;:।?!\[\]]+$")
_MOST_WORDS = 3
_ONE_LETTER_OR_DIGIT = r"[A-Za-z0-9]"

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    # Contact details
    (
        "CONTACT",
        re.compile(
            r"\bhttps?://\S+|\bwww\.\S+|(?<!\S)(?:[\w-]+\.)+(?:com|in|org|net|co|io)\b\S*", re.I
        ),
    ),
    ("CONTACT", re.compile(r"\S+@\S+")),
    ("CONTACT", re.compile(r"(?<!\S)\S+\s+at\s+\S+\s+dot\s+\S+", re.I)),
    (
        "CONTACT",
        re.compile(
            r"(?<!\S)\S+(?:\s+dot\s+\S+)?\s+(?:at|at the rate)\s+"
            r"(?:gmail|yahoo|hotmail|outlook|rediffmail|ybl|okaxis|oksbi|okhdfcbank|okicici|paytm|upi)"
            r"(?:\s+dot\s+\w+|\.\w+)?",
            re.I,
        ),
    ),
    # Identity numbers, and any run of six or more digits, also with spaces or dashes between
    ("CONTACT", re.compile(r"(?<!\S)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/\S*", re.I)),
    ("ID", re.compile(r"\b[A-Z]{5}\s?\d{4}\s?[A-Z]\b", re.I)),
    # Passport, bank code and vehicle number
    (
        "ID",
        re.compile(
            r"\b(?:[A-Z]{1,4}\d{6,}|[A-Z]{2}[\s-]?\d{1,2}[\s-]?[A-Z]{1,3}[\s-]?\d{4})\b", re.I
        ),
    ),
    # Letters or digits said one by one: "s u n i t a", "A B C D E 1 2 3 4 F"
    (
        "ID",
        re.compile(
            rf"(?<![\w.]){_ONE_LETTER_OR_DIGIT}(?:[\s.-]+{_ONE_LETTER_OR_DIGIT}){{3,}}(?!\w)"
        ),
    ),
    ("PHONE", re.compile(r"\+?\d(?:[\s().-]?\d){6,}")),
    # "98765, 43210", and any other long number. Prices and times are shorter.
    ("PHONE", re.compile(r"\d{3,}(?:[\s().,/-]{1,3}\d{3,})+")),
    ("ID", re.compile(r"\d{5,}")),
    # "zu.be.da"
    ("ID", re.compile(r"(?<![\w.])[^\W\d_]{1,2}(?:\.[^\W\d_]{1,2}){2,}(?!\w)")),
    (
        "ID",
        re.compile(
            r"(?<!\d)\d{6}(?!\d)|(?<=\bpin )\d{3}\s\d{3}\b|(?<=\bcode )\d{3}\s\d{3}\b", re.I
        ),
    ),
    (
        "ID",
        re.compile(
            r"(?:(?<=\bcvv )|(?<=\botp )|(?<=\baccount )|(?<=\baccount number )|(?<=\bpassport )"
            r"|(?<=\bpin ))\w*\d\w*(?:[\s-]\d+)*",
            re.I,
        ),
    ),
    ("PHONE", re.compile(rf"(?<!\S){_DIGIT_WORD}(?:[\s,-]+{_DIGIT_WORD}){{4,}}(?!\S)", re.I)),
    # Digits and words mixed: "98 seven six 5"
    (
        "PHONE",
        re.compile(
            rf"(?<!\S)(?=(?:\S+\s+){{0,9}}\d)(?:{_DIGIT_WORD}|\d+)(?:[\s,-]+(?:{_DIGIT_WORD}|\d+)){{4,}}"
            r"(?!\S)",
            re.I,
        ),
    ),
    # Introductions
    (
        "NAME",
        re.compile(
            r"(?<=\bmy name is )[^\s,.;।]+(?: (?!and\b|my\b|the\b|i\b|from\b)[^\s,.;।]+)?"
            r"|(?<=\bmera naam )[^\s,.;।]+(?: (?!hai\b|aur\b)[^\s,.;।]+)?"
            r"|(?<=मेरा नाम )[^\s,.;।]+(?: (?!है|और)[^\s,.;।]+)?",
            re.I,
        ),
    ),
    (
        "NAME",
        re.compile(
            r"(?<=\bthis is )[^\s,.;।]+(?: [^\s,.;।]+)?(?= (?:speaking|here|bol)\b)"
            r"|(?<=\bi am )[^\s,.;।]+(?: [^\s,.;।]+)?(?= speaking\b)"
            r"|(?<=\bmain )[^\s,.;।]+(?: [^\s,.;।]+)?(?= bol (?:raha|rahi)\b)"
            r"|(?<=मैं )[^\s,.;।]+(?: [^\s,.;।]+)?(?= बोल (?:रहा|रही))",
            re.I,
        ),
    ),
    (
        "NAME",
        re.compile(
            r"(?<!\S)(?!(?:main|mai|mein|मैं)\s)[^\s,.;।\[\]]+(?: [^\s,.;।\[\]]+)?"
            r"(?= (?:bol (?:raha|rahi)|बोल (?:रहा|रही))(?!\w))",
            re.I,
        ),
    ),
    # Addresses
    (
        "ADDRESS",
        re.compile(
            r"\b(?:flat|house|plot|door|room|apartment|bungalow|makan|ghar)\s*"
            r"(?:no\.?|number|num|nambar)?\s*[a-z]?-?\d+[a-z]?\b(?:\s*/\s*\d+)?"
            r"|(?:फ्लैट|मकान|प्लॉट|घर)\s*(?:नंबर|न\.?)?\s*\d+"
            r"|\b\d+(?:st|nd|rd|th)\s+(?:floor|cross|main|street|lane)\b"
            r"|\b[b-h][\s-]?\d{2,4}\b"
            r"|\b(?:sector|block|phase|wing|gali|lane)\s*(?:no\.?|number)?\s*(?:\d+|[a-z])\b",
            re.I,
        ),
    ),
    # Places
    (
        "PLACE",
        re.compile(
            r"(?<=\bnear )(?!the (?:drum|door|machine|fridge|plug|motor)\b|it\b"
            r"|my (?:home|house)\b)"
            rf"[^,.;।?\n\[\]]+?(?=\s+(?:and|but|please|it|my|the (?:fridge|machine|ac)|i"
            rf"|come|not|is|yes|no|{_REQUEST})\b"
            r"|[,.;।?\n\[]|$)"
            r"|(?:(?<=\bopposite )|(?<=\bbehind )|(?<=\bbeside )|(?<=\bnext to )"
            r"|(?<=\bin front of )"
            r"|(?<=\bclose to )|(?<=\bacross from ))"
            r"(?!(?:the |my )?(?:drum|door|machine|fridge|refrigerator|plug|motor|unit"
            r"|compressor|panel|microwave|ac|it)\b)[^,.;।?\n\[\]]+?"
            rf"(?=\s+(?:and|but|please|it|my|i|come|not|is|yes|no|{_REQUEST})\b|[,.;।?\n\[]|$)",
            re.I,
        ),
    ),
)
# The words before these belong to an address, and the word itself is hidden as well.
_AFTER_ADDRESS = re.compile(
    r"\s+(?:road|street|lane|nagar|colony|society|residency|apartments?|chowk|layout|vihar|enclave"
    r"|marg|towers?|heights|chawl|puram|wadi|gali|bazaa?r|market|station|mandir|masjid|temple|church"
    r"|gurudwara|school|college|hospital|clinic|mall|park|garden|building|complex|villas?"
    r"|रोड|नगर|कॉलोनी|सोसाइटी|सोसायटी|चौक|मार्ग|गली|विहार|अपार्टमेंट|बिल्डिंग|टावर|बाज़ार|बाजार|मार्केट|स्टेशन|मंदिर"
    r"|मस्जिद|गुरुद्वारा|चर्च|स्कूल|कॉलेज|अस्पताल|मॉल|पार्क)(?![\wऀ-ॣ])",
    re.I,
)
# The words before these are a landmark.
_AFTER_PLACE = re.compile(
    r"\s+(?:ke\s+(?:paas|pass|saamne|samne|peeche|piche|bagal|nazdeek)|wali\s+(?:gali|building)"
    r"|के\s+(?:पास|सामने|पीछे|बगल|नज़दीक|नजदीक)|वाली\s+(?:गली|बिल्डिंग))(?![\wऀ-ॣ])",
    re.I,
)
# English with accents, and Hindi
_READABLE = re.compile(r"[A-Za-z\u00aa-\u024fऀ-ॿ]")
# After redaction these mean that something personal was announced and may still be there
_SUSPICIOUS = re.compile(
    r"\d(?:[\s-]?\d){5,}|@"
    r"|\b(?:my name is|mera naam|my address is|mera (?:pata|address)"
    r"|my (?:phone |mobile )?number is"
    r"|mera (?:phone |mobile )?number|aadhaar|aadhar|pan (?:card|number)|credit card|debit card"
    r"|otp|account number|cvv|password|passport|ifsc|date of birth|dob)\b\s*(?!\[)\S"
    r"|(?:मेरा नाम|मेरा पता|मेरा नंबर|मेरा फ़ोन नंबर|मेरा फोन नंबर|आधार|पैन कार्ड)\s*(?!\[)\S",
    re.I,
)


# "azad gali number 4" is [ADDRESS_1] by now, with a word of the address before it.
_BEFORE_ADDRESS = re.compile(r"[ \t]+(?=\[(?:ADDRESS|PLACE)_\d+\])")
_ANNOUNCED_ADDRESS = re.compile(
    r"\b(?:my address is|mera (?:pata|address)(?: hai)?)\b\s*(?!\[)\S|मेरा पता(?: है)?\s*(?!\[)\S",
    re.I,
)


def redact(text: str, caller: Caller) -> Redacted:
    """Replace personal details with markers, or raise if that cannot be done safely."""
    if not caller.is_demo:
        raise PrivacyError("The customer is not one of the fictional demo customers")
    result = Redacted(
        clean(MARKER.sub(" ", clean(text)))
    )  # A marker typed by a customer means nothing

    for label, pattern in (*_known_details(caller), *_PATTERNS):
        result.text = _hide_all(result, label, pattern)
    if _ANNOUNCED_ADDRESS.search(result.text):
        # Nobody knows where a freely spoken address ends.
        raise PrivacyError("The text may still contain a personal detail (address)")
    result.text = _hide_before(result, "PLACE", _AFTER_PLACE, whole=False)
    result.text = _hide_before(result, "ADDRESS", _AFTER_ADDRESS, whole=True)
    result.text = _hide_before(result, "PLACE", _BEFORE_ADDRESS, whole=False)
    result.text = _hide_names(result, find_names(result.text))
    # Before the unknown words are hidden, because "OTP" and "CVV" are unknown words as well
    if _SUSPICIOUS.search(MARKER.sub("[]", result.text)):
        raise PrivacyError("The text may still contain a personal detail")
    # Whatever is left and unknown might be a name too. The real word comes back on this computer.
    result.text = _hide_names(result, find_unknown_words(result.text))
    check_safe_to_send(result.text, caller)
    return result


def clean(text: str) -> str:
    """One way of writing each character, without invisible ones that could split a name."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    return _SPACES.sub(" ", _INVISIBLE.sub("", text).translate(_DIGITS))


def check_safe_to_send(text: str, caller: Caller) -> None:
    """The last check, on exactly what is about to be sent."""
    if clean(text) != text:
        raise PrivacyError("The text has characters that could hide a personal detail")
    if any(char.isalpha() and not _READABLE.fullmatch(char) for char in text):
        raise PrivacyError("The text has letters that the privacy check cannot read")
    visible = MARKER.sub("[]", text)
    for label, pattern in _known_details(caller):
        if pattern.search(visible):
            raise PrivacyError(f"The text may still contain a personal detail ({label.lower()})")
    if _SUSPICIOUS.search(visible) or find_names(text) or find_unknown_words(text):
        raise PrivacyError("The text may still contain a personal detail")


def _hide_names(result: Redacted, found: list[Span]) -> str:
    text, end, parts = result.text, 0, list[str]()
    for start, stop in found:
        parts += [text[end:start], _marker_for(result, "NAME", text[start:stop])]
        end = stop
    text = "".join((*parts, text[end:]))
    # The same person may be mentioned again without a sign.
    for marker, original in result.hidden.items():
        if marker.startswith("[NAME_"):
            for word in original.split():
                if len(word) > 2 and not is_ordinary(word):
                    text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", marker, text, flags=re.I)
    return text


def _hide_before(result: Redacted, label: str, pattern: re.Pattern[str], *, whole: bool) -> str:
    """Hide up to three words before a word like "nagar". An ordinary word ends the name."""
    text, position = result.text, 0
    while match := pattern.search(text, position):
        start = match.start()
        for count in range(_MOST_WORDS):
            before = _BEFORE_WORD.search(text[:start].rstrip(" \t"))
            if not before or re.fullmatch(_STOP, before[0], re.I):
                break
            word = before[0]
            # The nearest word is hidden even if it is ordinary, as in "Green Park".
            always = count == 0 and pattern is not _BEFORE_ADDRESS
            if not always and is_ordinary(word) and not (whole and re.fullmatch(r"[\d/-]+", word)):
                break
            start = before.start()
        stop = match.end() if whole else match.start()
        if start == match.start():
            position = match.end()
            continue
        marker = _marker_for(result, label, text[start:stop])
        text = text[:start] + marker + text[stop:]
        position = start + len(marker)
    return text


def _hide_all(result: Redacted, label: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda match: _hide(result, label, match), result.text)


def _hide(result: Redacted, label: str, match: re.Match[str]) -> str:
    original = match[0].strip()
    if not original or ("[" in original and MARKER.fullmatch(original)):
        return match[0]
    return match[0].replace(original, _marker_for(result, label, original))


def _marker_for(result: Redacted, label: str, original: str) -> str:
    for marker, known in result.hidden.items():
        if known == original:
            return marker
    marker = f"[{label}_{len(result.hidden) + 1}]"
    # Text that already holds a marker is stored with its real words.
    result.hidden[marker] = result.restore(original)
    return marker


def _known_details(caller: Caller) -> list[tuple[str, re.Pattern[str]]]:
    """Patterns for this customer's own details, the longest first."""
    digits = re.sub(r"\D", "", caller.phone_number)[-10:]
    found = [("PHONE", r"[\s-]?".join(digits))]
    names = [caller.name, *(part for part in caller.name.split() if len(part) > 2)]
    found += [("NAME", rf"(?<!\w){re.escape(name)}(?!\w)") for name in names]
    for place in caller.places:
        parts = [part.strip() for part in place.split(",")]
        words = [word for part in parts for word in re.findall(r"\w+", part)]
        personal = [
            w for w in words if len(w) > 3 and not w.isdigit() and w.lower() not in _GENERIC
        ]
        for value in [part for part in parts if len(part.split()) > 1] + personal:
            found.append(("PLACE", rf"(?<!\w){re.escape(value)}(?!\w)"))
    return [(label, re.compile(pattern, re.IGNORECASE)) for label, pattern in found]

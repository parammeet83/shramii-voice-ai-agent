"""Remove personal details from what a customer said, before any of it leaves this computer.

Patterns cannot recognise every name or address. This is why only the fictional demo customers may
be used, and why anything that still looks personal stops the request.
"""

import re
import unicodedata
import uuid
from dataclasses import dataclass, field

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


# Invisible characters could split a name so that it is not found. Hindi needs the two joiners.
_INVISIBLE = re.compile(r"[\u00ad\u200b\u2060\ufeff]|(?<=[A-Za-z0-9])[\u200c\u200d]")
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
    r"|मेरी|हमारा|हमारे|घर|नहीं|रहा|रही|कर|करता|करती|का|की|के|में|मैं)"
)
# Speech has no punctuation. These words start a request, so a place ends before them.
_REQUEST = (
    r"change|cancel|re-?schedule|shift|move|postpone|call|phone|send|how|what|when|can|could|will"
    r"|would|tomorrow|today|kal"
)
_WORD = r"[^\s,.;:।?!\[\]]+"
_BEFORE_MARK = rf"(?<!\S)((?:(?!{_STOP}(?!\S)){_WORD}\s+){{0,2}}(?!{_STOP}(?!\S)){_WORD})"

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    # Contact details
    ("CONTACT", re.compile(r"\bhttps?://\S+|\bwww\.\S+|\b[\w-]+\.(?:com|in|org|net)\b\S*", re.I)),
    ("CONTACT", re.compile(r"\S+@\S+")),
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
    ("ID", re.compile(r"\b[A-Z]{5}\s?\d{4}\s?[A-Z]\b", re.I)),
    ("PHONE", re.compile(r"\+?\d(?:[\s().-]?\d){6,}")),
    ("ID", re.compile(r"(?<!\d)\d{6}(?!\d)")),
    ("PHONE", re.compile(rf"(?<!\S){_DIGIT_WORD}(?:[\s,-]+{_DIGIT_WORD}){{4,}}(?!\S)", re.I)),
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
            r"(?<!\S)(?!(?:main|mein|मैं)\s)[^\s,.;।\[\]]+(?: [^\s,.;।\[\]]+)?"
            r"(?= (?:bol (?:raha|rahi)|बोल (?:रहा|रही))(?!\w))",
            re.I,
        ),
    ),
    # A capital letter shows a name here: "I am Ramesh", "my husband Rahul"
    (
        "NAME",
        re.compile(
            r"(?:(?<=\b[Ii] am )|(?<=\b[Ii]'m ))[A-Z][a-z]+(?: [A-Z][a-z]+)?"
            r"|(?:(?<=\bhusband )|(?<=\bwife )|(?<=\bbrother )|(?<=\bsister )|(?<=\bson )"
            r"|(?<=\bdaughter )|(?<=\bfather )|(?<=\bmother )|(?<=\bneighbour )|(?<=\bask for ))"
            r"[A-Z][a-z]+(?: [A-Z][a-z]+)?"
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
            r"|\b(?:sector|block|phase|wing|gali|lane)\s*(?:no\.?|number)?\s*(?:\d+|[a-z])\b",
            re.I,
        ),
    ),
    (
        "ADDRESS",
        re.compile(
            rf"{_BEFORE_MARK}\s+(?:road|street|nagar|colony|society|residency|apartments?"
            r"|chowk|layout|vihar|enclave|marg|towers?|heights|रोड|नगर|कॉलोनी|सोसाइटी|चौक|मार्ग)(?!\w)",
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
    (
        "PLACE",
        re.compile(
            rf"{_BEFORE_MARK}(?=\s+(?:ke\s+(?:paas|pass|saamne|samne|peeche|piche|bagal)|wali\s+gali"
            r"|के\s+(?:पास|सामने|पीछे|बगल|नज़दीक|नजदीक)|वाली\s+गली)(?!\w))",
            re.I,
        ),
    ),
)
MARKER = re.compile(r"\[(?:NAME|PHONE|ADDRESS|PLACE|ID|CONTACT)_\d+\]")
# After redaction these mean that something personal was announced and may still be there
_SUSPICIOUS = re.compile(
    r"\d(?:[\s-]?\d){5,}|@"
    r"|\b(?:my name is|mera naam|my address is|mera (?:pata|address)"
    r"|my (?:phone |mobile )?number is"
    r"|mera (?:phone |mobile )?number|aadhaar|aadhar|pan (?:card|number)|credit card|debit card"
    r"|otp|account number)\b\s*(?!\[)\S"
    r"|(?:मेरा नाम|मेरा पता|मेरा नंबर|मेरा फ़ोन नंबर|मेरा फोन नंबर|आधार|पैन कार्ड)\s*(?!\[)\S",
    re.I,
)


def redact(text: str, caller: Caller) -> Redacted:
    """Replace personal details with markers, or raise if that cannot be done safely."""
    if not caller.is_demo:
        raise PrivacyError("The customer is not one of the fictional demo customers")
    text = _INVISIBLE.sub("", unicodedata.normalize("NFC", text)).translate(_DIGITS)
    result = Redacted(MARKER.sub(" ", text))  # A marker typed by a customer means nothing

    for label, pattern in (*_known_details(caller), *_PATTERNS):
        result.text = _hide_all(result, label, pattern)
    check_safe_to_send(result.text, caller)
    return result


def check_safe_to_send(text: str, caller: Caller) -> None:
    """The last check, on exactly what is about to be sent."""
    visible = MARKER.sub("[]", unicodedata.normalize("NFC", text).translate(_DIGITS))
    for label, pattern in _known_details(caller):
        if pattern.search(visible):
            raise PrivacyError(f"The text may still contain a personal detail ({label.lower()})")
    if _SUSPICIOUS.search(visible):
        raise PrivacyError("The text may still contain a personal detail")


def _hide_all(result: Redacted, label: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda match: _hide(result, label, match), result.text)


def _hide(result: Redacted, label: str, match: re.Match[str]) -> str:
    original = match[0].strip()
    if not original or ("[" in original and MARKER.fullmatch(original)):
        return match[0]
    for marker, known in result.hidden.items():
        if known == original:
            return match[0].replace(original, marker)
    marker = f"[{label}_{len(result.hidden) + 1}]"
    # Text that already holds a marker is stored with its real words.
    result.hidden[marker] = result.restore(original)
    return match[0].replace(original, marker)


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

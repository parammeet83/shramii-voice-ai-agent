"""A keyword reader for Hindi, Hinglish and English replies.

Used when no language model is configured or the model fails. Its safety and do-not-call checks
also run beside the model, because missing either of those is worse than a false alarm.

It knows common phrasings only. It does not understand language, and leaves empty what it cannot
find.
"""

import re
from collections.abc import Iterable
from datetime import date, time, timedelta

from annotated_types import MaxLen

from app.agents.types import Asked, Intent, Language, ReplyReading
from app.core.enums import ApplianceType, Priority, SlotCode
from app.core.slots import SLOTS


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(patterns), re.IGNORECASE)


_SAFETY = _any(
    r"\bburn(ing|t|s)?\b",
    r"\bsmok(e|ing|y)\b",
    r"\bspark",
    r"\b(on|caught|catch\w*) fire\b|\bfire\b",
    r"\bshocks?\b|\belectrocut",
    r"\bmelt(ing|ed|s)?\b",
    r"\bjal(ne|ti|a|i|a?\s*hua)?\b.*\b(bad)?(boo|bu|smell|mehak)\b",
    r"\bdhu(a|aa)n?\b|\bchingari|\baag\b",
    r"\bcurrent\s+(lag|maar|mar|aa)|\b(jhatk|zatk)[ae]\b|\bshort circuit|\bexplo[ds]|\bblast",
    r"\b(feel|felt|feeling|get|got|getting|gives?|gave|giving)\s+(me\s+|us\s+)?(a\s+|the\s+|some\s+)?current\b",
    r"जल(ने|ती|ी)?\s*(की|हुई)?\s*(बदबू|बू|गंध|महक|स्मेल)",
    r"धु[आएंँ]|चिंगारी|चिनगारी|करंट|करेंट|आग|झटक[ाे]",
)
_GAS = _any(
    r"\bgas (is |ki |ka )?(leak|smell|badb|(boo|bu|mehak)\b)|\bsmell(s|ing)? (of |like )?gas\b",
    r"गैस\s+((की|का)\s+)?(लीक|रिस|बदबू|बू|गंध|महक|स्मेल)",
)
_DO_NOT_CALL = _any(
    r"\b(do not|don'?t|never|stop)\s+(ever\s+)?(call|phone|ring)(ing)?\b(?!\s+(before|after|at)\b)",
    r"\bno more calls\b|\bremove my number\b",
    r"\b(call|phone|fon)\s+(mat|na)\s+(kar|kij)",
    r"(कॉल|काल|फ़ोन|फोन)\s+(मत|न|ना)\s+(कर|की)",
)
_CANCEL = _any(
    r"(?<!not )(?<!n't )(?<!dont )(?<!never )(?<!not to )(?<!not want to )(?<!n't want to )"
    r"(?<!dont want to )\bcancel(?!\w*\s+(mat|nah?in?|na)\b)",
    # "I do not want it at 4" asks for another time.
    r"\b(do not|don'?t) (need|want) (it|the visit|a visit|the repair|anyone)\b"
    r"(?=\s*($|[,.;।!?\n]|(any ?more|now|please|thank|because|as|since)\b))",
    r"\b(visit|repair|technician)\s+nahi\s+chahiye",
    r"(कैंसल|कैंसिल|रद्द)(?!\s+(मत|न|ना|नहीं)(?!\S))",
    r"(विज़िट|विजिट|रिपेयर)\s+नहीं\s+चाहिए",
)
# Together with a cancellation, these ask for a new appointment, and a person must arrange it.
_ANOTHER_VISIT = _any(
    r"\b(another|other|different|new|next|some other) "
    r"(day|date|time|slot|appointment|week|month)\b",
    r"\b(re-?arrange|re-?book|re-?schedule|book again)",
    r"\b(d(oo|u)sr[aei]|kisi aur|kisi dusre|agl[ei]) (din|samay|time|hafte|date)\b|\bphir se book",
    r"(दूसर[ेाी]|किसी और|अगल[ेी]) (दिन|समय|टाइम|हफ्ते|तारीख)|फिर से बुक",
)
_REFUSES_SERVICE = _any(
    r"\b(service|repair|visit|technician|mechanic)( abhi| ab)? nah?in?"
    r" (chaht[aei]|chahiye|karwan[aei]|karan[aei])\b",
    r"\b(do not|don'?t|no longer) (want|need) (any |the |a |this )?"
    r"(service|repair|visit|technician)\b",
    r"\bnot interested in (the |any )?(service|repair|visit)\b",
    r"(सर्विस|मरम्मत|रिपेयर|विज़िट|विजिट)( अभी| अब)? नहीं (चाहत[ाेी]|चाहिए|करवान[ाीे]|करान[ाीे])",
)
_RESCHEDULE = _any(
    # "This time is not suitable." It must never be read as "this time is" fine.
    r"\b(time|timing|slot|booking)\b[^,.;।?\n]{0,40}\b(not|won'?t|doesn'?t|isn'?t|cannot"
    r"|can'?t|nah?in?)\b",
    r"\b(not|isn'?t) (suitable|convenient|possible)\b|\b(not|doesn'?t|won'?t) (suit"
    r"|work for) (me|us)\b",
    r"(समय|टाइम)[^,.;।?\n]{0,40}नहीं",
    # "Can I change it to 10?" People, and speech recognition, often shorten this.
    r"\bchange\s+(it|is|this|that|to|(the|my)\s+(visit|time|slot|booking|appointment|timing)s?)\b",
    r"\b(shift|move|postpone|prepone)\s+(it|this|the|my|to)\b|\bbadal|बदल",
    r"\b(want|need|prefer|like|come|be|bit|little|any|possible|visit)\s+(it\s+|this\s+|you\s+"
    r"|me\s+)?(a\s+(bit|little)\s+)?(earlier|later|early|late)\b(?!\s+to\b)",
    r"\b(earlier|later) (time|slot|in the day|than)\b",
    r"\bthod[ai]\s+(jaldi|pehle|late|der|baad)\b|थोड़[ाी]\s+(जल्दी|पहले|लेट|देर|बाद)",
    r"\bbaad (me|mein) (aa|aana|aao|aaiye)\b|बाद में आ",
    r"\breschedul|\b(another|different|other) (time|day|slot)\b|\bchange the time\b|\bpostpone",
    r"\b(not|won'?t|wont|cannot|can'?t)\s+(be\s+)?(at\s+home|there|available|home)\b",
    r"\bnobody (will be|is)\b|\bout of (town|station)\b",
    r"\bghar\s+(par|pe|mein)?\s*(koi\s+)?nah?in?\b",
    r"\b(doosra|dusra)\s+(time|samay|din)\b",
    r"घर\s+(पर|पे|में)?\s*(कोई\s+)?नहीं|शहर से बाहर|दूसरा\s+(समय|टाइम|दिन)",
)
_CONFIRM = _any(
    r"^\W*(yes|yeah|yep|ok|okay|sure|confirm(ed)?|correct)\b",
    r"\b(please|i|i'll|to) confirm\b|\bkeep (it|the (visit|time|booking))\b",
    r"\b(that|this|the same|same|booked) (time )?(is|works|suits|will be) ?(ok|okay|fine|good"
    r"|me)\b",
    r"\bthe time (is|works) ?(ok|okay|fine|good)\b|\bi('ll| will) be (at )?home\b",
    r"\b(haan|theek|thik)\b|हाँ|हां|ठीक\s+है",
)
_NEW_LOCATION = _any(
    r"\b(new|another|different|other|changed) (address|location|place|house|home|flat)\b",
    r"\b(address|location) (has |is |was )?(changed|different|wrong)\b",
    r"\b(address|location) is not (correct|right|the same)\b",
    r"\b(shifted|moved) (to|house|home)\b|\b(have|has|had|'ve) (shifted|moved)\b",
    r"\b(come|visit|send (him|someone|the technician)) (to|at) my "
    r"(office|shop|other|parents|new)\b",
    r"(?<!next )(?<!close )(?<!opposite )\b(at|to|in) (my|our|a) (\w+\s+)?"
    r"(\w+'s|office|shop|relative|friend|parents|hotel|hospital)\b",
    r"\b(come|send \w+) (there|over there)\b|\b(wahan|wahaan|udhar|vahan) (aa|aana|aao|aaiye)\b",
    r"\b(nay[ae]|d(oo|u)sr[ae]|alag) (pat[ae]|address|ghar|location|jagah|makan)\b"
    r"|\b(pata|address) badal",
    r"\bshift ho (gay|chuk)",
    r"(वहाँ|वहां|उधर)\s+आ|(नया|नए|नये|दूसरा|दूसरे|दूसरी|अलग)\s+(पता|पते|घर|जगह|एड्रेस|लोकेशन)",
    r"(पता|एड्रेस)\s+बदल|शिफ्ट हो",
)
_OTHER_REQUEST = _any(
    # Appliances and services this company does not cover
    r"\b(tv|television|geyser|water (heater|purifier)|laptop|computer|chimney|dishwasher|mixer"
    r"|grinder|(ceiling|table|exhaust) fan|inverter|cctv|plumb\w*|electrician|painting|pest)\b",
    r"\b(install|uninstall|installation|refund|discount|compensation|warranty|invoice|complaint"
    r"|exchange|sell|buy|manager|supervisor)\b",
    r"\b(also|as well|another|one more|second)\b[^,.;।?\n]*\b(repair|fix|service|clean|look at)\b",
    # Only a clear "cancel" cancels. These need a person, as "do not come before 5" is similar.
    r"\b(already|been|got|was|is) (repaired|fixed)\b|\b(repaired|fixed) (it )?already\b"
    r"|\bwork(s|ing) (fine |well |ok |okay |again )*(now|again)\b|\b(bought|sold)\b",
    r"\b(do not|don'?t|dont|no need|not need|need not|needn'?t|never) "
    r"(to |for you to )?(come|send|visit)\b",
    r"\bno need\b|\bnot (needed|required)\b|\b(zaroorat|zarurat|jarurat) nah?in?\b",
    r"\bmat (aa|aana|aao|aaiye|aiye|bhej\w*)\b|\b(theek|thik) ho (gay|chuk)",
    r"मत\s+(आ|भेज)|(ठीक|सही)\s+हो\s+(गय|गई|चुक)|(ज़रूरत|जरूरत|जरुरत)\s+नहीं",
    r"\b(can|could|will) you (also |please )?(bring|give|arrange|provide|send me)\b",
    r"टीवी|गीज़र|गीजर|इंस्टॉल|रिफंड|डिस्काउंट|छूट|शिकायत",
)
_DECLINE = _any(
    r"\b(busy|not interested|no time|can'?t talk|cannot talk|don'?t want to (talk|answer|say))\b",
    r"\bbaat nahi\b|\bvyast\b|बात नहीं|व्यस्त",
)
_URGENT = _any(r"(?<!not )(?<!no )\b(urgent|emergency|immediately)\b", r"\bturant\b|तुरंत|अर्जेंट")
_HIGH = _any(
    r"\bfood\b.*\b(spoil|rot)|\b(water|paani|pani)\b.*\b(leak|flood|everywhere|beh|tapak)",
    r"\bkhana kharab|खाना खराब|पानी.*(बह|टपक|लीक)",
)
_VAGUE = _any(
    r"\b(maybe|perhaps|possibly|probably|sometime|not sure|any ?time|whenever)\b|\bi think\b",
    r"\b(shayad|kabhi bhi|pata nah?in?|dekhte)\b",
    r"शायद|कभी भी|पता नहीं|देखते",
)
_LANDMARK = _any(
    r"\b(near|opposite|behind|beside|next to|in front of|across from|close to|landmark)\b"
    # "A noise behind the drum" is about the appliance, not the address.
    r"(?!\s+(the\s+|my\s+)?(drum|door|machine|fridge|unit|compressor|panel|motor|ac|it)\b)",
    r"\bke\s+(paas|pass|saamne|samne|peeche|piche|bagal)\b",
    r"के\s+(पास|सामने|पीछे|बगल|नज़दीक|नजदीक)",
)
_LANDMARK_LEAD_IN = _any(
    r"^\W*((my|the|a)\s+)?(nearest|nearby\s+)?\s*landmark\s+(near|close to|for|of|to)\s+"
    r"(my|the|our)\s+(home|house|place|address|flat)(\s+is)?\b\s*",
    r"^\W*near\s+(my|our)\s+(home|house|place|flat)\s+(there\s+)?is\s+(a\s+|the\s+)?",
    r"^\W*((mere|hamare)\s+)?ghar\s+ke\s+(paas|pass|saamne|samne)\s+(?=\w)",
    r"^\W*((मेरे|हमारे)\s+)?घर\s+के\s+(पास|सामने)\s+",
    r"^\W*((my|the)\s+)?(landmark|address|house|home|flat)(\s+(is|hai))?\b[\s:,]*",
    r"^\W*(it|i)\s*('s|'m| is| am| live| stay)\s+",
    r"^\W*(mera|hamara|mere|hamare)\s+(ghar|address|makan)\s+",
    r"^\W*(मेरा|हमारा)\s+(घर|पता|मकान)\s+",
)
_ENDING = _any(r"\s+(hai|है)\W*$")
# A place, not only words such as "near my home"
_NAMES_A_PLACE = re.compile(
    r"^(?!\W*((near|opposite|behind|beside|next|close|to|in|front|of|my|the|our|home|house|landmark"
    r"|is|and)\b\W*)*$)"
)
# Words just before or after a time that say it is not the time the customer wants
# "It stopped working at 9 am" is not a request.
_IN_THE_PAST = _any(r"\b(stopped|started|broke|happened|since|yesterday)\b(\W+\w+){0,4}\W*$")
_REFUSED_BEFORE = _any(
    r"\b(not|n't|dont|except|instead of|rather than|other than)\b(\W+\w+){0,3}\W*$",
)
_REFUSED_AFTER = _any(
    r"^\W*(\w+\W+){0,2}(not|won'?t|doesn'?t|cannot|can'?t|nah?in?)\b",
    r"^\W*(ke|ki)\s+(bajay|bajaye|jagah)\b",
    r"^\s*(का|को|में|तक)?\s*(समय|टाइम)?\s*(ठीक\s+)?नहीं|^\s*(के|की)\s+(बजाय|जगह)",
)
_BOOKED_BEFORE = _any(
    r"\b(book(ed|ing)?|scheduled|current|given|fixed|existing|original|already)\b(\W+\w+){0,4}\W*$",
    r"(बुक|तय)[^\n]{0,20}$",
)
_ACCEPTED_AFTER = _any(
    r"^\W*(is |are |works |suits )?\s*(ok|okay|fine|good|perfect|suits me|works|theek|thik|sahi)\b",
    r"^\s*(का\s+)?(समय\s+|टाइम\s+)?(ठीक|सही)",
)
# Words around a time that belong to it and say nothing about the appliance
_BEFORE_TIME = _any(
    r"(\b(and|but|so|please|my|the|your|book|booked|booking|scheduled|current|time|timing"
    r"|slot|is|at"
    r"|in|on|of|from|around|between|can|could|i|you|we|change|shift|move|make|it|to|for|prefer"
    r"|want|need|would|like|come|instead|after|before|till|until|by|only|mujhe|aur|kal)\b\W*)+$",
    r"(?<!\S)((मुझे|और|कल|मेरा|मेरी)\s*)+$",
)
_AFTER_TIME = _any(
    r"^\W*((ka|ko|ke|baad|se|pehle|only|possible|or later|or earlier"
    r"|slot|time|chahiye|aana|aaiye|kar|dijiye|do|please)\b\s*)+",
    r"^\s*((का|को|के|समय|टाइम|स्लॉट|चाहिए|आना|आइए|कर|दीजिए|दो)(?!\S)\s*)+",
)
_KEEP_BOOKED = _any(
    r"\bkeep (it|the (visit|time|booking|slot))\b|\bsame (time|slot)\b",
    r"\bi confirm\b|\bconfirm (the|my|it)\b|वही समय|\bwahi (time|samay)\b",
)
_COST = _any(
    r"\bhow much\b|\b(cost|price|charges?|rate|fees?)\b|\bkitn[aei]\b|\bkharch",
    r"कितन|खर्च|कीमत|दाम",
)
_ASKS = _any(
    r"^\W*(how|what|when|who|why|which|can you|do you|will you|is there)\b",
    r"\b(kitn[aei]|kaun|kab|kaise|kya)\b|कितन|कौन|कब|कैसे|क्या",
)
_SAYS_NOTHING = _any(
    r"^\W*(no|nah?in?|na|nothing|none|hello|hi|hmm+|what|kya|नहीं|ना|क्या|हेलो|हैलो)\W*$",
    r"\b(don'?t|do not) know\b|\bno idea\b|\bpata nah?in?\b|पता नहीं",
    r"\bnah?in?\s+(pata|maloom|malum)\b|नहीं\s+(पता|मालूम)",
)
# What is left of "my landmark is" or "I prefer" once its subject has its own phrase
_LEAD_IN_ONLY = _any(
    r"^\W*((i|my|the|it|is|prefer|want|need|would|like|to|come|at|in|around|from|between"
    r"|please|for|and|can|change|am|are|we|available|free|possible|book|booked|booking|current|scheduled|time|slot|instead|of|not|then|on|so)\b\s*)+$",
    r"^\W*(mujhe|मुझे)?\s*(ka|का)?\s*(time|टाइम|समय)?\s*(chahiye|चाहिए)?\W*$",
)
_FILLER = _any(
    r"\b(actually|well|so|hello|hi|hey|sorry|please|listen|see|sir|madam|bhaiya|ji|achha|accha)\b",
    r"\b(dekhiye|suniye|arre|matlab|um+|uh+|hmm+)\b|अच्छा|देखिए|सुनिए|जी|नमस्ते",
)
_APPLIANCES = {
    ApplianceType.REFRIGERATOR: _any(r"\b(refrigerator|fridge|freezer)\b", "फ्रिज|फ़्रिज"),
    ApplianceType.WASHING_MACHINE: _any(r"\bwashing\s*machine\b|\bwasher\b", "वॉशिंग|वाशिंग"),
    ApplianceType.AIR_CONDITIONER: _any(r"\b(ac|a/c|air\s*condition\w*)\b", "एसी|ए सी"),
    ApplianceType.MICROWAVE: _any(r"\b(microwave|oven)\b", "माइक्रोवेव"),
}

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# fmt: off
_HINDI_WORDS = frozenset({
    "mera", "mere", "meri", "mujhe", "hamara", "hamare", "main", "mein", "hai", "hain", "ho",
    "raha", "rahi", "rahe", "gaya", "gayi", "nahi", "nahin", "mat", "kar", "karna", "karo",
    "dijiye", "ka", "ki", "ke", "ko", "se", "par", "pe", "paas", "saamne", "ghar", "aur", "ya",
    "bhi", "baad", "pehle", "kal", "parso", "subah", "dopahar", "shaam", "sham", "baje", "chahiye",
    "kya", "kitna", "kitne", "kab", "koi", "theek", "haan", "ji",
})
# fmt: on
_HOUR_WORDS = {
    **dict.fromkeys(("ek", "एक", "one"), 1),
    **dict.fromkeys(("do", "दो", "two"), 2),
    **dict.fromkeys(("teen", "तीन", "three"), 3),
    **dict.fromkeys(("char", "chaar", "चार", "four"), 4),
    **dict.fromkeys(("paanch", "panch", "पांच", "पाँच", "five"), 5),
    **dict.fromkeys(("nau", "नौ", "nine"), 9),
    **dict.fromkeys(("das", "दस", "ten"), 10),
    **dict.fromkeys(("gyarah", "ग्यारह", "eleven"), 11),
    **dict.fromkeys(("barah", "बारह", "twelve"), 12),
}
_NUMBER = rf"(?<![\w:])(\d{{1,2}}|{'|'.join(_HOUR_WORDS)})(?::\d\d)?"
_SUFFIX = r"\s*(am\b|pm\b|baje|बजे|o\s?'?\s?clock)"
_RANGE = re.compile(
    rf"{_NUMBER}(?:{_SUFFIX})?\s*(?:to|se|से|-|\u2013|and|aur)\s*{_NUMBER}{_SUFFIX}", re.I
)
# "10 to 12" is a time, unless a unit follows, as in "2 to 3 hours"
_BARE_RANGE = re.compile(
    r"(?<![\w:])(1[0-2]|[1-9])\s*(?:to|se|से|-|\u2013)\s*(1[0-2]|[1-9])(?![\w:])"
    r"(?!\s*(?:min|hour|day|week|month|year|time|degree|kg|litre|din|ghant|mahin|saal|दिन|घंट"
    r"|मिनट|%|°))",
    re.I,
)
_BETWEEN = re.compile(
    r"\bbetween\s+(\d{1,2})\s*(?:and|to)\s*(\d{1,2})(?![\w:])(?!\s*(?:am|pm|times|hours|min))", re.I
)
_COLON_RANGE = re.compile(
    r"(?<!\d)(\d{1,2}):\d\d\s*(?:to|se|से|-|\u2013)\s*(\d{1,2}):\d\d(?!\d)", re.I
)
_CLOCK = re.compile(rf"{_NUMBER}{_SUFFIX}", re.IGNORECASE)
# "Come at 11". Other bare numbers, as in "the timer is stuck at 10", are not times.
_COME_AT = re.compile(
    r"(?:\b(?:come|visit|make it|(?:change|shift|move) (?:it|this|the \w+) to)\s+(?:only\s+)?"
    r"(?:at|by|around|before|after|for)?|(?:^|[,.;\n])\s*(?:at|by|around|before|after))\s*(\d{1,2})(?::\d\d)?(?![\w:])"
    r"(?!\s*(?:min|hour|day|week|month|year|time|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))",
    re.I,
)
_BEFORE = (_any(r"\b(before|till|until|by)\s*$"), _any(r"^\s*(se pehle|tak|से पहले|तक)(?!\w)"))
_AFTER = (_any(r"\bafter\s*$"), _any(r"^\s*(ke baad|के बाद|or later)(?!\w)"))
_HALF_PAST = re.compile(r"\b(?:half|quarter) past (\w+)", re.I)
_NOON = re.compile(r"\b(12\s+)?(noon|midday)\b", re.I)
_BARE_HOUR = re.compile(r"(?<![\w:])(\d{1,2})(?::\d\d)?(?![\w:])")
# Checked in order, and each match is removed, so "late morning" is not also read as "morning".
_PARTS_OF_DAY: tuple[tuple[re.Pattern[str], SlotCode], ...] = (
    (_any(r"\blate[ -]morning\b|\bbefore lunch\b"), SlotCode.LATE_MORNING),
    (
        _any(r"\bafternoon\b|\bafter lunch\b|\blunch ke baad\b|\bdo?pahar\b", "दोपहर|लंच के बाद"),
        SlotCode.AFTERNOON,
    ),
    (_any(r"\bmorning\b|\bsub(a|e)?h\b|\bsavere\b", "सुबह|सवेरे"), SlotCode.MORNING),
    (_any(r"\bevening\b|\bsha+m\b", "शाम"), SlotCode.EVENING),
)
_DAY_AFTER_TOMORROW = _any(r"\bday after( tomorrow)?\b|\bparso+n?\b", "परसों|परसो")
_SPEECH_BREAK = _any(
    r"(?<!\bnear)(?<!\bto)(?<!\bof)(?<!\bfrom)(?<!\bin)(?<!\bwith)\s+"
    r"(?=(my|the)\s+(landmark|address|house|home|fridge|refrigerator|ac|washing|microwave)\b)",
    r"\s+(?=i\s+(prefer|want|need|would like)\b|please come\b|(my )?preferred time\b)",
    r"\s+(?=(it is|it's|i live|we live|i stay)\s+(near|opposite|behind|beside|next|close)\b)",
    r"(?<!\bis)(?<!\blandmark)(?<!\blive)(?<!\bstay)\s+"
    r"(?=(near|opposite|beside|next to|close to)\s)",
    r"(?<=\shai)\s+|(?<=\shain)\s+|(?<=है)\s+|(?<=हैं)\s+",
    r"(?<!\bmy)(?<!\bthe)\s+(?=(the |my )?(microwave|oven|fridge|refrigerator|washing machine|ac)\s"
    r"+(is|isn'?t|does|doesn'?t|has|not|stopped|nahi)\b)",
    r"\s+(?=(yes|no|okay)\s)",
    r"\s+(?=(mujhe|mera ghar|मुझे|मेरा घर)\s)",
)
# A day, but not which one
_SOME_OTHER_DAY = _any(
    r"\bnext (week|month|time)\b|\b(some|any) other (day|time)\b|\bweekend\b|\blater this week\b",
    r"\b(in|after) (a|one|two|three|four|five|few|some|a few|\d+) (days?|weeks?|months?)\b",
    r"\bagl[ei] (hafte|mahine|week|month)\b|\b(din|hafte|mahine) (ke )?baad\b|\bkisi aur din\b",
    r"अगल[ेी]\s+(हफ्ते|हफ़्ते|सप्ताह|महीने)|(दिन|हफ्ते|महीने)\s+(के\s+)?बाद|किसी और दिन",
)
_TODAY = _any(
    r"\b(come|visit|send)\b[^,.;।?\n]*\b(today|tonight|right now)\b",
    r"\baaj (hi )?(aa|aana|aao|aaiye)\b",
    r"आज\s+(ही\s+)?आ",
)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = rf"({'|'.join(_MONTHS)})(?:[a-z]*)"
_DATES = (
    re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b", re.I),
    re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?!\d)", re.I),
    re.compile(
        r"\bon (?:the )?(\d{1,2})(?:st|nd|rd|th)\b(?!\s+(?:floor|cross|main|street|road))", re.I
    ),
    re.compile(r"(?<!\d)(\d{1,2})\s*(?:tarikh|taarikh|तारीख)", re.I),
)
# An instruction about the visit, and the words that ask for nothing beyond the visit as planned
_INSTRUCTION = _any(
    r"^\W*((please|ok|okay|yes|you|can|could|must|should|and|but|kindly|then|just|only|so)\W+)*"
    r"(come|send|visit|arrive|reach|bring|tell|ask|inform|call|take|give|wait|leave|pay)\b",
    r"^\W*(\w+\s+)?(i|we) (do not |don'?t )?(want|need|wish|would like)\b",
    r"\b(aana|aaiye|aiye|aao|bhejna|bhejiye|bhejo|laana|lana|bata dena)\W*$",
    r"(आना|आइए|आइये|आओ|भेजना|भेजिए|भेजो|लाना)\W*$",
)
_AS_PLANNED = _any(
    r"\b(please|ok|okay|yes|you|can|could|must|should|and|but|kindly|then|just|only|so|come|send"
    r"|visit|arrive|reach|the|a|technician|mechanic|someone|him|need|want|repaired|fixed|microwave|oven|fridge|ac|machine|to|my|our|home|house|place|soon"
    r"|quickly|fast|asap|on|time|in|at|for|tomorrow|repair|fix|check|it|this|and|i|will|be|here|sir"
    r"|madam|as|planned|scheduled|same|thanks|thank|aana|aaiye|aiye|aao|bhejna|bhejiye|bhejo|jaldi"
    r"|kal|aap|haan|ji|theek|thik|hai|zaroor|par|pe|ghar|mere|hamare|kripya|se)\b",
    r"आना|आइए|आइये|आओ|भेजना|भेजिए|भेजो|जल्दी|कल|आप|हाँ|हां|जी|ठीक|है|ज़रूर|जरूर|कृपया|घर|मेरे"
    r"|हमारे|पर|समय|से|को|किसी",
)
# The longest text each field may hold
_LIMITS = {
    name: limit.max_length
    for name, field in ReplyReading.model_fields.items()
    for limit in field.metadata
    if isinstance(limit, MaxLen)
}
_TOMORROW = _any(r"\btomorrow\b|\bkal\b", "कल")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def has_safety_risk(text: str) -> bool:
    return bool(_SAFETY.search(text)) or mentions_gas(text)


def mentions_gas(text: str) -> bool:
    return bool(_GAS.search(text))


def asks_not_to_be_called(text: str) -> bool:
    return bool(_DO_NOT_CALL.search(text))


def read_reply(text: str, asked: Asked, tomorrow: date) -> ReplyReading:
    """Read a reply, using the question that was asked to place text that no keyword explains."""
    text = re.sub(r"\b([ap])\.m\.?", r"\1m", text.strip(), flags=re.IGNORECASE)
    text = _HALF_PAST.sub(r"\1 o'clock", text)
    text = _NOON.sub("12 pm", text.replace("\u2019", "'"))
    reading = ReplyReading(
        language=detect_language(text),
        intent=_find_intent(text),
        safety_risk=has_safety_risk(text),
        appliance_type=_find_appliance(text),
        preferred_date=_find_day(text, tomorrow),
    )
    wanted, mentions_booked, refuses, remaining = _read_times(text, bare_hours=asked == "time")
    slots: set[SlotCode] = set().union(*wanted)
    other_day = reading.preferred_date is None and bool(_SOME_OTHER_DAY.search(text))
    if reading.intent is Intent.CANCEL:
        names_a_day = reading.preferred_date not in (None, tomorrow)
        if _ANOTHER_VISIT.search(text) or other_day or names_a_day:
            reading.cancels_and_rearranges = True
            reading.intent = Intent.RESCHEDULE
            if not names_a_day:  # "I cannot attend tomorrow" names the day to avoid
                reading.preferred_date = None
    if not reading.cancels_and_rearranges:
        reading.refuses_service = bool(_REFUSES_SERVICE.search(text) or _CANCEL.search(text))
    # A time outside working hours, a refused time or "next week" is not a yes to the booked time.
    unusable_time = not slots and (bool(wanted) or (refuses and not mentions_booked))
    if (unusable_time or other_day) and reading.intent in (None, Intent.CONFIRM):
        reading.intent = Intent.RESCHEDULE
    reading.keeps_booked_time = (
        not slots
        and reading.intent is not Intent.RESCHEDULE
        and (mentions_booked or bool(_KEEP_BOOKED.search(text)))
    )
    if reading.keeps_booked_time and reading.intent is None:
        reading.intent = Intent.CONFIRM
    is_vague = bool(_VAGUE.search(text)) and (bool(slots) or asked == "time")
    # These replies are already handed on because of their time.
    time_is_open = is_vague or other_day or reading.intent is Intent.RESCHEDULE
    rest: list[str] = []
    for phrase in _phrases(remaining):
        if _NEW_LOCATION.search(phrase):
            reading.new_location = phrase
        elif _OTHER_REQUEST.search(phrase):
            reading.other_request = phrase
        elif _is_question(phrase):
            # "Can I change it to 10?" is a request, not a question for a person.
            if reading.intent is not Intent.RESCHEDULE or _COST.search(phrase):
                reading.question = phrase
        elif _LANDMARK.search(phrase):
            landmark = _ENDING.sub("", _LANDMARK_LEAD_IN.sub("", phrase)).strip()
            if _NAMES_A_PLACE.search(landmark):
                reading.address_landmark = reading.address_landmark or landmark or None
        elif not time_is_open and _INSTRUCTION.search(phrase) and _asks_something_new(phrase):
            reading.other_request = phrase
        else:
            rest.append(phrase)

    if len(slots) == 1:
        reading.preferred_time_slot = next(iter(slots))
    elif slots:
        reading.possible_slots = [code for code in SLOTS if code in slots]
    reading.time_is_vague = is_vague

    # Words that state an intent, such as "yes, that is fine", do not describe the appliance.
    described = [
        phrase
        for phrase in rest
        if not _SAYS_NOTHING.search(phrase)
        and not _states_intent(phrase)
        and not _LEAD_IN_ONLY.search(_FILLER.sub("", _VAGUE.sub("", phrase)))
    ]
    if described and asked == "landmark" and not reading.address_landmark:
        reading.address_landmark = ", ".join(described)
    elif described and (asked in ("all", "problem") or reading.appliance_type):
        reading.problem_description = ", ".join(described)

    if reading.safety_risk or _URGENT.search(text):
        reading.urgency_level = Priority.URGENT
    elif _HIGH.search(text):
        reading.urgency_level = Priority.HIGH
    reading.confidence = _confidence(reading)
    reading.time_is_vague = reading.time_is_vague or other_day
    for name, limit in _LIMITS.items():
        if value := getattr(reading, name):
            setattr(reading, name, value[:limit])
    return reading


def _asks_something_new(phrase: str) -> bool:
    """ "Come soon" asks for nothing new. "Come when my son is home" does."""
    left = _AS_PLANNED.sub("", _FILLER.sub("", phrase))
    return bool(re.search(r"\w", left)) and _find_day(phrase, date(2000, 1, 2)) is None


def _confidence(reading: ReplyReading) -> float:
    """A fixed score, not a probability: nothing found is 0, and each clear finding adds to it."""
    findings = sum(
        value is not None and value != []
        for value in (
            reading.problem_description,
            reading.address_landmark,
            reading.preferred_time_slot,
            reading.possible_slots,
            reading.preferred_date,
            reading.intent,
            reading.question,
            reading.new_location,
            reading.other_request,
        )
    )
    if reading.safety_risk:
        return 0.9
    if findings == 0:
        return 0.4 if reading.time_is_vague else 0.0
    if reading.time_is_vague:
        return 0.4
    return min(0.5 + 0.1 * findings, 0.8)


def _read_times(text: str, *, bare_hours: bool) -> tuple[list[set[SlotCode]], bool, bool, str]:
    """Find every time in a reply.

    Returns the slots of each time the customer wants, whether the booked time was accepted,
    whether a time was refused, and the reply with a line break in place of each time. A wanted
    time without slots is outside working hours. "My booked time is 4 to 6, can I change to
    10 to 12" mentions two times, and only the second is wanted.
    """
    text = text.translate(_DEVANAGARI_DIGITS)
    found = _time_mentions(text, bare_hours=bare_hours)
    wanted: list[set[SlotCode]] = []
    mentions_booked = refuses = False
    remaining, position = "", 0
    for index, (start, end, slots) in enumerate(found):
        before = text[position:start]
        after = text[end : found[index + 1][0] if index + 1 < len(found) else len(text)]
        clause_before = re.split(r"[,;।?\n]|\.(?=\s)", before)[-1]
        clause_after = re.split(r"[,;।?\n]|\.(?=\s|$)", after)[0]
        refused = _REFUSED_BEFORE.search(clause_before) or _REFUSED_AFTER.search(clause_after)
        if _BOOKED_BEFORE.search(clause_before):
            mentions_booked = mentions_booked or bool(_ACCEPTED_AFTER.search(clause_after))
        elif slots is None or _IN_THE_PAST.search(clause_before):
            pass
        elif refused:
            refuses = True
        else:
            wanted.append(slots)
        remaining += _BEFORE_TIME.sub("", _AFTER_TIME.sub("", before) if index else before) + "\n"
        position = end
    rest = text[position:]
    remaining += _AFTER_TIME.sub("", rest) if found else rest
    return wanted, mentions_booked, refuses, remaining


def _time_mentions(text: str, *, bare_hours: bool) -> list[tuple[int, int, set[SlotCode] | None]]:
    """Every time in the text with its position, in order and without overlaps.

    The slots are None for words that only repeat a time beside them.
    """
    mentions: list[tuple[int, int, set[SlotCode] | None]] = []

    def add(match: re.Match[str], slots: set[SlotCode] | None, group: int = 0) -> None:
        start, end = match.span(group)
        if all(end <= other[0] or start >= other[1] for other in mentions):
            mentions.append((start, end, slots))

    # The most exact patterns come first, and later ones cannot overlap them.
    for match in _RANGE.finditer(text):
        first, first_suffix, last, last_suffix = match.groups()
        end_hour = _hour(last, last_suffix)
        add(match, _overlapping(_start_hour(first, first_suffix, end_hour), end_hour))
    for pattern in (_BETWEEN, _COLON_RANGE, _BARE_RANGE):
        for match in pattern.finditer(text):
            end_hour = _hour(match[2], None)
            add(match, _overlapping(_start_hour(match[1], None, end_hour), end_hour))
    for match in _CLOCK.finditer(text):
        add(match, _around(text, match.start(), match.end(), _hour(match[1], match[2])))
    for match in _COME_AT.finditer(text):
        add(match, _around(text, match.start(1), match.end(1), _hour(match[1], None)), group=1)
    exact = list(mentions)
    for pattern, slot in _PARTS_OF_DAY:
        for match in pattern.finditer(text):
            # In "subah 11 baje" the clock time is more exact than "morning".
            beside = any(
                0 <= start - match.end() <= 4 or 0 <= match.start() - end <= 8
                for start, end, _ in exact
            )
            add(match, None if beside else {slot})
    if bare_hours and not mentions:
        for match in _BARE_HOUR.finditer(text):
            if slots := _containing(_hour(match[1], None)):
                add(match, slots)
    return sorted(mentions, key=lambda mention: mention[0])


def _punctuate(text: str) -> str:
    """Speech recognition often returns one long line, so mark where a new subject starts."""
    if re.search(r"[,;।?]|\.(?=\s|$)", text.rstrip(" .\n")):
        return text
    return _SPEECH_BREAK.sub("\n", text) if len(text.split()) >= 6 else text


def _phrases(text: str) -> Iterable[str]:
    """Split a reply, because one reply can hold a problem, a landmark and a time."""
    text = _punctuate(text)
    for sentence in re.split(r"[,;।\n]|(?<=[?])|\.(?=\s|$)", text):
        # Split at "and" only before a landmark, so "noisy and leaking" stays together.
        phrase = ""
        for part in re.split(r"(?<!\d)\s+(?:and|aur|और)\s+", sentence):
            if phrase and not _LANDMARK.search(part):
                phrase = f"{phrase} and {part}"
                continue
            if phrase.strip():
                yield phrase.strip()
            phrase = part
        phrase = re.sub(r"^\W*(and|aur|और)\s+|\s+(and|aur|और)\W*$", "", phrase).strip()
        if re.search(r"\w", phrase):
            yield phrase


def _is_question(phrase: str) -> bool:
    return bool(_ASKS.search(phrase) or _COST.search(phrase)) and (
        "?" in phrase or bool(_COST.search(phrase))
    )


def _find_intent(text: str) -> Intent | None:
    """The strongest statement wins. "Yes, but I will not be home" is not a confirmation."""
    for pattern, intent in (
        (_DO_NOT_CALL, Intent.DO_NOT_CALL),
        (_CANCEL, Intent.CANCEL),
        (_RESCHEDULE, Intent.RESCHEDULE),
        (_DECLINE, Intent.DECLINE),
        (_CONFIRM, Intent.CONFIRM),
    ):
        if pattern.search(text):
            return intent
    return None


def _states_intent(phrase: str) -> bool:
    return _find_intent(phrase) is not None and not has_safety_risk(phrase)


def _find_appliance(text: str) -> ApplianceType | None:
    found = [kind for kind, pattern in _APPLIANCES.items() if pattern.search(text)]
    return found[0] if len(found) == 1 else None


def detect_language(text: str) -> Language:
    if _DEVANAGARI.search(text):
        return Language.HINDI
    words = re.findall(r"[a-z]+", text.lower())
    hindi = sum(word in _HINDI_WORDS for word in words)
    if not words or hindi < 2:
        return Language.ENGLISH
    return Language.HINDI if hindi / len(words) >= 0.6 else Language.HINGLISH


def _hour(word: str, suffix: str | None) -> int:
    hour = int(word) if word.isdigit() else _HOUR_WORDS[word.lower()]
    if suffix and suffix.lower() == "am":
        return hour
    # Nobody visits at 3 am, so 1 to 6 without "am" mean the afternoon.
    return hour + 12 if (1 <= hour <= 6 or (suffix or "").lower() == "pm") and hour < 12 else hour


def _start_hour(word: str, suffix: str | None, end: int) -> int:
    """In "2 to 4 pm" the start is 2 pm, and in "11 to 1 pm" it is 11 am."""
    start = _hour(word, suffix)
    return start if start < end or suffix else start - 12


def _overlapping(start: int, end: int) -> set[SlotCode]:
    if not 0 <= start < end <= 23:
        return set()
    return {
        code for code, slot in SLOTS.items() if slot.start < time(end) and slot.end > time(start)
    }


def _around(text: str, start: int, end: int, hour: int) -> set[SlotCode]:
    """The slots for "at 11", "before 11" or "after 11"."""
    if _BEFORE[0].search(text[:start]) or _BEFORE[1].search(text[end:]):
        return {code for code, slot in SLOTS.items() if slot.end.hour <= max(hour, 11)}
    if _AFTER[0].search(text[:start]) or _AFTER[1].search(text[end:]):
        return {code for code, slot in SLOTS.items() if slot.start.hour >= hour}
    return _containing(hour)


def _containing(hour: int) -> set[SlotCode]:
    if not 0 <= hour <= 23:
        return set()
    return {code for code, slot in SLOTS.items() if slot.start <= time(hour) < slot.end}


def _find_day(text: str, tomorrow: date) -> date | None:
    if day := _find_date(text, tomorrow):
        return day
    if _TODAY.search(text):
        return tomorrow - timedelta(days=1)
    if _DAY_AFTER_TOMORROW.search(text):
        return tomorrow + timedelta(days=1)
    if _TOMORROW.search(text):
        return tomorrow
    for number, name in enumerate(_WEEKDAYS):
        if re.search(rf"\b{name}\b", text, re.IGNORECASE):
            return tomorrow + timedelta(days=(number - tomorrow.weekday()) % 7)
    return None


def _find_date(text: str, tomorrow: date) -> date | None:
    """A calendar date such as "20th January", which is the next one from today."""
    today = tomorrow - timedelta(days=1)
    text = text.translate(_DEVANAGARI_DIGITS)
    for pattern in _DATES:
        for match in pattern.finditer(text):
            parts = [part.lower() for part in match.groups()]
            number = int(next(part for part in parts if part.isdigit()))
            named = [_MONTHS.index(part) + 1 for part in parts if not part.isdigit()]
            day = today
            # At most a leap year and a day away
            for _ in range(367):
                if day.day == number and day.month in (named or [day.month]):
                    return day
                day += timedelta(days=1)
    return None

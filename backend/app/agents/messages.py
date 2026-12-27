"""Everything the agents say to a customer, in English and Hindi.

Fixed wording, not generated, so the system can never promise something it has not done.
"""

from datetime import date, time

from app.core.enums import ApplianceType, SlotCode
from app.core.slots import SLOTS

_MENU_EN = "Press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule."
_MENU_HI = "कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2, या समय बदलने के लिए 3 दबाएँ।"

_TEXT = {
    "en": {
        "menu": (
            "Hello! This is Shramii AI calling regarding your appliance repair appointment "
            f"scheduled for tomorrow.\n{_MENU_EN}"
        ),
        "invalid": f"Sorry, that is not one of the choices. {_MENU_EN}",
        "chose_confirm": "Thank you, I have noted that you are keeping the visit.",
        "chose_reschedule": "No problem, let us find another time.",
        "ask_all_confirm": (
            "What is the problem with your {appliance}, what is a landmark near your home, and "
            "does the booked time of {period} suit you?"
        ),
        "ask_all_reschedule": (
            "Which other time suits you? Free tomorrow: {slots}. Please also tell me the problem "
            "with your {appliance} and a landmark near your home."
        ),
        "ask_problem": "What is the problem with your {appliance}?",
        "ask_landmark": "Is there a landmark near your home, to help the technician find it?",
        "ask_time": "Which time suits you? Free tomorrow: {slots}.",
        "not_understood": "Sorry, I did not understand.",
        "question_noted": (
            "I do not have the answer to that. I will pass your question to a colleague."
        ),
        "faq_sample": "This is fictional sample information for a demonstration.",
        "confirmed": "Your visit is confirmed for {day}, {period}. Thank you, goodbye.",
        "rescheduled": "Your visit is now on {day}, {period}. Thank you, goodbye.",
        "cancelled": "Your visit is cancelled. Thank you for telling us, goodbye.",
        "safety": (
            "Please keep away from the appliance. Do not touch the appliance, its plug or the "
            "socket. Switch off the power at the main breaker only if you can do that safely. I am "
            "passing this to our executive as urgent, and a person will phone you."
        ),
        # A switch or breaker can make a spark, so gas needs other advice.
        "safety_gas": (
            "Please keep away from the appliance and leave the room. Do not touch any switch, plug "
            "or breaker, and do not light anything. I am passing this to our executive as urgent, "
            "and a person will phone you."
        ),
        # For customers who also said not to call them, so no call is promised.
        "safety_no_call": (
            "Please keep away from the appliance. Do not touch the appliance, its plug or the "
            "socket. Switch off the power at the main breaker only if you can do that safely. I am "
            "passing this to our executive as urgent. As you asked, we will not call you again."
        ),
        "safety_gas_no_call": (
            "Please keep away from the appliance and leave the room. Do not touch any switch, plug "
            "or breaker, and do not light anything. I am passing this to our executive as urgent. "
            "As you asked, we will not call you again."
        ),
        "do_not_call": "Understood. We will not call you again. Goodbye.",
        "handoff": (
            "Thank you. I will pass this to our customer care executive, and we will call you "
            "back. Goodbye."
        ),
        "check_time": (
            "I have noted the time you want. I will check it with our customer care executive and "
            "call you back. Until then, your booked time stays as it is. Goodbye."
        ),
        "check_location": (
            "I have noted what you said about the location. I will check it with our customer care "
            "executive and call you back. Goodbye."
        ),
        "check_request": (
            "I have noted your request. I will check it with our customer care executive and call "
            "you back. Your booked visit stays as it is. Goodbye."
        ),
        "callback_clarify": (
            "Hello! This is Shramii AI again. Our customer care executive has a question for you."
        ),
        "callback_reject": "I am sorry, we cannot do what you asked.",
        "callback_answered": (
            "Thank you. I will tell our customer care executive, and we will call you back. "
            "Goodbye."
        ),
        "callback_intro": (
            "Hello! This is Shramii AI again. I have an answer from our customer care executive."
        ),
        "callback_keep": "Your visit is on {day}, {period}.",
        "callback_move": "Your visit can be on {day}, {period}.",
        "callback_cancel": "Your visit on {day}, {period} will be cancelled.",
        "callback_human_call": "The executive will phone you personally on {day} at {time}.",
        "callback_address": "The technician will come to {address}.",
        "callback_keys": "Press 1 if you agree, or 2 if you do not.",
        "callback_invalid": "Sorry, please press 1 if you agree, or 2 if you do not.",
        "callback_noted": "Thank you. Please keep your phone near you at that time. Goodbye.",
        "callback_refused": "Understood. I will tell our customer care executive. Goodbye.",
        "callback_gone": (
            "Sorry, that time was just taken. Our customer care executive will arrange another. "
            "Goodbye."
        ),
        "none_free": "no times left",
    },
    "hi": {
        "menu": (
            f"नमस्ते! मैं श्रमी एआई हूँ। यह कॉल कल तय हुई आपकी उपकरण मरम्मत की विज़िट के बारे में है।\n{_MENU_HI}"
        ),
        "invalid": f"माफ़ कीजिए, यह विकल्प नहीं है। {_MENU_HI}",
        "chose_confirm": "धन्यवाद, आपकी विज़िट बनी रहेगी।",
        "chose_reschedule": "कोई बात नहीं, दूसरा समय देखते हैं।",
        "ask_all_confirm": (
            "आपके {appliance} में क्या समस्या है, घर के पास पहचान की कौन सी जगह है, "
            "और क्या तय समय {period} बजे ठीक है?"
        ),
        "ask_all_reschedule": (
            "कौन सा दूसरा समय ठीक रहेगा? कल खाली समय: {slots}। "
            "{appliance} की समस्या और घर के पास पहचान की जगह भी बताइए।"
        ),
        "ask_problem": "आपके {appliance} में क्या समस्या है?",
        "ask_landmark": "घर के पास पहचान की कौन सी जगह है, जिससे तकनीशियन आसानी से पहुँच सके?",
        "ask_time": "कौन सा समय ठीक रहेगा? कल खाली समय: {slots}।",
        "not_understood": "माफ़ कीजिए, बात समझ नहीं आई।",
        "question_noted": "इसका जवाब मेरे पास नहीं है। आपका सवाल हमारे साथी तक पहुँचा दिया जाएगा।",
        "faq_sample": "यह जानकारी केवल डेमो के लिए काल्पनिक है।",
        "confirmed": "आपकी विज़िट {day} को {period} बजे पक्की है। धन्यवाद, नमस्ते।",
        "rescheduled": "आपकी विज़िट अब {day} को {period} बजे है। धन्यवाद, नमस्ते।",
        "cancelled": "आपकी विज़िट रद्द कर दी गई है। बताने के लिए धन्यवाद, नमस्ते।",
        "safety": (
            "कृपया उपकरण से दूर रहें। उपकरण, उसके प्लग या सॉकेट को न छुएँ। मेन ब्रेकर से बिजली "
            "तभी बंद करें जब ऐसा करना सुरक्षित हो। यह मामला तुरंत हमारे एग्जीक्यूटिव को भेजा जा रहा "
            "है और वे आपको फ़ोन करेंगे।"
        ),
        "safety_gas": (
            "कृपया उपकरण से दूर रहें और कमरे से बाहर चले जाएँ। किसी स्विच, प्लग या ब्रेकर को न "
            "छुएँ और कुछ भी न जलाएँ। यह मामला तुरंत हमारे एग्जीक्यूटिव को भेजा जा रहा है और वे "
            "आपको फ़ोन करेंगे।"
        ),
        "safety_no_call": (
            "कृपया उपकरण से दूर रहें। उपकरण, उसके प्लग या सॉकेट को न छुएँ। मेन ब्रेकर से बिजली "
            "तभी बंद करें जब ऐसा करना सुरक्षित हो। यह मामला तुरंत हमारे एग्जीक्यूटिव को भेजा जा रहा "
            "है। आपके कहे अनुसार हम आपको दोबारा कॉल नहीं करेंगे।"
        ),
        "safety_gas_no_call": (
            "कृपया उपकरण से दूर रहें और कमरे से बाहर चले जाएँ। किसी स्विच, प्लग या ब्रेकर को न "
            "छुएँ और कुछ भी न जलाएँ। यह मामला तुरंत हमारे एग्जीक्यूटिव को भेजा जा रहा है। आपके कहे "
            "अनुसार हम आपको दोबारा कॉल नहीं करेंगे।"
        ),
        "do_not_call": "ठीक है, हम आपको दोबारा कॉल नहीं करेंगे। नमस्ते।",
        "handoff": "धन्यवाद। यह बात कस्टमर केयर एग्जीक्यूटिव तक पहुँचाकर आपको दोबारा कॉल किया जाएगा। नमस्ते।",
        "check_time": (
            "आपका बताया समय नोट कर लिया है। हमारे कस्टमर केयर एग्जीक्यूटिव से पूछकर आपको दोबारा कॉल "
            "किया जाएगा। तब तक आपका तय समय बना रहेगा। नमस्ते।"
        ),
        "check_location": (
            "पते के बारे में आपकी बात नोट कर ली है। हमारे कस्टमर केयर एग्जीक्यूटिव से पूछकर आपको "
            "दोबारा कॉल किया जाएगा। नमस्ते।"
        ),
        "check_request": (
            "आपकी बात नोट कर ली है। हमारे कस्टमर केयर एग्जीक्यूटिव से पूछकर आपको दोबारा कॉल किया "
            "जाएगा। आपकी तय विज़िट बनी रहेगी। नमस्ते।"
        ),
        "callback_clarify": (
            "नमस्ते! मैं फिर से श्रमी एआई हूँ। हमारे कस्टमर केयर एग्जीक्यूटिव आपसे एक बात पूछना चाहते हैं।"
        ),
        "callback_reject": "माफ़ कीजिए, आपका अनुरोध पूरा नहीं हो सकता।",
        "callback_answered": (
            "धन्यवाद। यह बात हमारे कस्टमर केयर एग्जीक्यूटिव को बताकर आपको दोबारा कॉल किया जाएगा। नमस्ते।"
        ),
        "callback_intro": ("नमस्ते! मैं फिर से श्रमी एआई हूँ। हमारे कस्टमर केयर एग्जीक्यूटिव का जवाब आ गया है।"),
        "callback_keep": "आपकी विज़िट {day} को {period} बजे है।",
        "callback_move": "आपकी विज़िट {day} को {period} बजे हो सकती है।",
        "callback_cancel": "{day} को {period} बजे की आपकी विज़िट रद्द कर दी जाएगी।",
        "callback_human_call": "एग्जीक्यूटिव खुद आपको {day} को {time} बजे फ़ोन करेंगे।",
        "callback_address": "तकनीशियन इस पते पर आएँगे: {address}।",
        "callback_keys": "सहमत हों तो 1 दबाएँ, नहीं तो 2 दबाएँ।",
        "callback_invalid": "माफ़ कीजिए, सहमत हों तो 1 दबाएँ, नहीं तो 2 दबाएँ।",
        "callback_noted": "धन्यवाद। उस समय फ़ोन अपने पास रखिए। नमस्ते।",
        "callback_refused": "ठीक है। यह बात हमारे कस्टमर केयर एग्जीक्यूटिव को बता दी जाएगी। नमस्ते।",
        "callback_gone": (
            "माफ़ कीजिए, वह समय अभी भर गया। हमारे कस्टमर केयर एग्जीक्यूटिव दूसरा समय तय करेंगे। नमस्ते।"
        ),
        "none_free": "कोई समय खाली नहीं",
    },
}

_APPLIANCES_HI = {
    ApplianceType.REFRIGERATOR: "फ्रिज",
    ApplianceType.WASHING_MACHINE: "वॉशिंग मशीन",
    ApplianceType.AIR_CONDITIONER: "एसी",
    ApplianceType.MICROWAVE: "माइक्रोवेव",
}


def say(language: str, key: str, **values: str) -> str:
    return _TEXT[language][key].format(**values)


def appliance(language: str, kind: ApplianceType) -> str:
    return _APPLIANCES_HI[kind] if language == "hi" else kind.value.replace("_", " ")


def period(language: str, start: time, end: time) -> str:
    if language == "hi":
        return f"{start.hour % 12 or 12} से {end.hour % 12 or 12}"
    return f"{_clock(start)} to {_clock(end)}"


def _clock(value: time) -> str:
    minutes = f":{value.minute:02d}" if value.minute else ""
    return f"{value.hour % 12 or 12}{minutes} {'am' if value.hour < 12 else 'pm'}"


def clock(language: str, value: time) -> str:
    """One time of day. Hindi has no am and pm, so it names the part of the day."""
    if language == "en":
        return _clock(value)
    part = "सुबह" if value.hour < 12 else "दोपहर" if value.hour < 16 else "शाम"
    minutes = f":{value.minute:02d}" if value.minute else ""
    return f"{part} {value.hour % 12 or 12}{minutes}"


def slot_period(language: str, code: SlotCode) -> str:
    return period(language, SLOTS[code].start, SLOTS[code].end)


def slot_list(language: str, codes: list[SlotCode]) -> str:
    if not codes:
        return _TEXT[language]["none_free"]
    return ", ".join(slot_period(language, code) for code in codes)


def day(language: str, value: date) -> str:
    return f"{value.day}/{value.month}" if language == "hi" else f"{value.day} {value:%B}"

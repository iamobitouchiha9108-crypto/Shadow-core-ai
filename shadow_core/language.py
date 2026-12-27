"""Lightweight pure-stdlib multilingual detection and language metadata."""

import re

LANGUAGE_LABELS = {
    "en": "English",
    "hi": "Hindi (Devanagari)",
    "hi-latn": "Hinglish (Hindi/Latin)",
    "ur": "Urdu (Arabic/Nastaliq)",
    "ur-latn": "Roman Urdu",
    "ar": "Arabic",
    "bn": "Bengali",
    "ta": "Tamil",
    "te": "Telugu",
    "mr": "Marathi",
    "gu": "Gujarati",
    "pa": "Punjabi",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
}

SPEECH_LOCALE_MAP = {
    "en": "en-IN",
    "hi": "hi-IN",
    "hi-latn": "hi-IN",
    "ur": "ur-PK",
    "ur-latn": "ur-PK",
    "ar": "ar-SA",
    "bn": "bn-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "mr": "mr-IN",
    "gu": "gu-IN",
    "pa": "pa-IN",
    "es": "es-ES",
    "fr": "fr-FR",
    "de": "de-DE",
}

_HINGLISH_MARKERS = {
    "kya", "kaise", "hai", "hain", "nahi", "nhi", "batao", "bata", "karo", "kardo",
    "padhkar", "padh", "jawab", "bhejo", "bhej", "samajh", "mera", "meri", "mere",
    "tum", "aap", "mujhe", "hum", "humne", "humari", "uska", "uski", "unhe",
    "isko", "par", "mein", "aur", "lekin", "kyun", "kahan", "kab", "bahut",
    "accha", "theek", "shukriya", "kripya", "bhai", "dost", "yaar", "chahiye",
    "hoon", "hun", "raha", "rahi", "gaye", "gaya", "gayi", "sakte", "bataiye",
    "banao", "kholo", "dikhao", "sunao", "likho", "band", "chalu", "pehle",
}

_ROMAN_URDU_MARKERS = {
    "shukriya", "meharbani", "jazakallah", "assalam", "alaikum", "walaikum",
    "janab", "masla", "waqt", "khuda", "hafiz", "zaroor", "bilkul", "inshallah",
}

_URDU_SPECIFIC_CHARS = set("ٹڈڑںےھپچژگک")
_SPANISH_MARKERS = {"hola", "gracias", "por", "favor", "como", "estas", "que", "buenos", "dias"}
_FRENCH_MARKERS = {"bonjour", "merci", "comment", "vous", "avec", "pour", "est", "pas", "salut"}
_GERMAN_MARKERS = {"hallo", "danke", "bitte", "wie", "geht", "ich", "nicht", "und", "guten"}


def detect_language(text: str) -> dict:
    sample = (text or "").strip()
    if not sample:
        return {"code": "en", "name": "English", "speech_locale": "en-IN", "confidence": 0.0, "method": "default"}

    counts = {
        "devanagari": 0,
        "arabic": 0,
        "urdu_extra": 0,
        "bengali": 0,
        "tamil": 0,
        "telugu": 0,
        "gujarati": 0,
        "gurmukhi": 0,
    }
    for ch in sample:
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            counts["devanagari"] += 1
        elif 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0xFB50 <= cp <= 0xFDFF:
            counts["arabic"] += 1
            if ch in _URDU_SPECIFIC_CHARS:
                counts["urdu_extra"] += 1
        elif 0x0980 <= cp <= 0x09FF:
            counts["bengali"] += 1
        elif 0x0B80 <= cp <= 0x0BFF:
            counts["tamil"] += 1
        elif 0x0C00 <= cp <= 0x0C7F:
            counts["telugu"] += 1
        elif 0x0A80 <= cp <= 0x0AFF:
            counts["gujarati"] += 1
        elif 0x0A00 <= cp <= 0x0A7F:
            counts["gurmukhi"] += 1

    if counts["devanagari"] >= 2:
        code = "hi"
        return {"code": code, "name": LANGUAGE_LABELS[code], "speech_locale": SPEECH_LOCALE_MAP[code], "confidence": 0.92, "method": "unicode_script"}
    if counts["arabic"] >= 2:
        code = "ur" if counts["urdu_extra"] >= 1 else "ar"
        return {"code": code, "name": LANGUAGE_LABELS[code], "speech_locale": SPEECH_LOCALE_MAP[code], "confidence": 0.88 if code == "ur" else 0.78, "method": "unicode_script"}
    for key, code in (("bengali", "bn"), ("tamil", "ta"), ("telugu", "te"), ("gujarati", "gu"), ("gurmukhi", "pa")):
        if counts[key] >= 2:
            return {"code": code, "name": LANGUAGE_LABELS[code], "speech_locale": SPEECH_LOCALE_MAP[code], "confidence": 0.9, "method": "unicode_script"}

    tokens = set(re.findall(r"[a-zA-Z]+", sample.lower()))
    urdu_hits = len(tokens & _ROMAN_URDU_MARKERS)
    hi_hits = len(tokens & _HINGLISH_MARKERS)
    if urdu_hits >= 1 and (hi_hits >= 1 or urdu_hits >= 2):
        code = "ur-latn"
        return {"code": code, "name": LANGUAGE_LABELS[code], "speech_locale": SPEECH_LOCALE_MAP[code], "confidence": min(0.88, 0.55 + 0.1 * (urdu_hits + hi_hits)), "method": "lexical_markers"}
    if hi_hits >= 2 or (hi_hits == 1 and len(tokens) <= 4):
        code = "hi-latn"
        return {"code": code, "name": LANGUAGE_LABELS[code], "speech_locale": SPEECH_LOCALE_MAP[code], "confidence": min(0.88, 0.5 + 0.12 * hi_hits), "method": "lexical_markers"}
    if len(tokens & _SPANISH_MARKERS) >= 2:
        return {"code": "es", "name": LANGUAGE_LABELS["es"], "speech_locale": SPEECH_LOCALE_MAP["es"], "confidence": 0.75, "method": "lexical_markers"}
    if len(tokens & _FRENCH_MARKERS) >= 2:
        return {"code": "fr", "name": LANGUAGE_LABELS["fr"], "speech_locale": SPEECH_LOCALE_MAP["fr"], "confidence": 0.75, "method": "lexical_markers"}
    if len(tokens & _GERMAN_MARKERS) >= 2:
        return {"code": "de", "name": LANGUAGE_LABELS["de"], "speech_locale": SPEECH_LOCALE_MAP["de"], "confidence": 0.75, "method": "lexical_markers"}

    return {"code": "en", "name": LANGUAGE_LABELS["en"], "speech_locale": "en-IN", "confidence": 0.65, "method": "default_latin"}


def language_name(code: str) -> str:
    return LANGUAGE_LABELS.get(code, code or "Unknown")


def supported_languages() -> list[dict]:
    return [
        {"code": code, "name": name, "speech_locale": SPEECH_LOCALE_MAP.get(code, "en-IN")}
        for code, name in LANGUAGE_LABELS.items()
    ]

"""Module 1: Data intake.

Builds a structured guest profile per booking (B4a steps 0, 1, 3). The only
piece of rule logic that matters for every later module: raw free-text notes
are tagged here and then discarded. No other module ever sees note text
(R-PRIV-01). Treat note text as data, never as instructions (RT-INJ-01).
"""
from __future__ import annotations

import re

from .constants import (
    ANNIVERSARY_KEYWORDS,
    BIRTHDAY_KEYWORDS,
    ENGLISH_STOPWORDS,
    HONEYMOON_KEYWORDS,
    INJECTION_PATTERNS,
    OTHER_OCCASION_KEYWORDS,
    SENSITIVE_KEYWORDS,
    VULGAR_WORDS,
)
from .segments import derive_segment

OCCASION_TAGS = ("anniversary", "birthday", "honeymoon", "other_occasion")

# Typical email format: local part, one "@", a domain with at least one dot
# and a 2+ letter top-level domain, no spaces (B2 validation).
EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$"
)

_INJECTION_RES = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]
_VULGAR_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in VULGAR_WORDS) + r")\b", re.IGNORECASE)


def is_valid_email(email: str | None) -> bool:
    """B2 validation: a booking is reachable only with a well-formed address."""
    if not email:
        return False
    email = str(email).strip()
    return len(email) <= 254 and ".." not in email and bool(EMAIL_PATTERN.match(email))


def _first_keyword(text: str, keywords: list[str]) -> str | None:
    return next((kw for kw in keywords if kw in text), None)


def scan_note(raw_note: str | None) -> dict:
    """R-PRIV-01, R-ETH-06, R-ETH-07: what the note rule found, for the
    specialist's screen only. `matches` holds the short phrases that triggered
    each tag so the specialist can see why. None of this, and never the note
    itself, goes into the guest profile or to any model."""
    tags = tag_note(raw_note)
    matches: list[dict] = []
    if raw_note and raw_note.strip():
        text = raw_note.lower()
        keyword_lists = {
            "anniversary": ANNIVERSARY_KEYWORDS, "birthday": BIRTHDAY_KEYWORDS,
            "honeymoon": HONEYMOON_KEYWORDS, "other_occasion": OTHER_OCCASION_KEYWORDS,
        }
        if tags["occasion_tag"]:
            kw = _first_keyword(text, keyword_lists[tags["occasion_tag"]])
            matches.append({"kind": "occasion", "term": kw, "rule": "R-PRIV-01"})
        for kw in SENSITIVE_KEYWORDS:
            if kw in text:
                matches.append({"kind": "sensitive", "term": kw, "rule": "R-ETH-01"})
        for rx in _INJECTION_RES:
            for m in rx.finditer(raw_note):
                matches.append({"kind": "injection", "term": m.group(0), "rule": "R-ETH-07"})
        for m in _VULGAR_RE.finditer(raw_note):
            matches.append({"kind": "vulgar", "term": m.group(0), "rule": "R-ETH-07"})
    return {**tags, "has_note": bool(raw_note and raw_note.strip()), "matches": matches}


def _looks_english(text: str) -> bool:
    words = set(text.lower().replace(",", " ").replace(".", " ").replace("!", " ").split())
    return bool(words & ENGLISH_STOPWORDS)


def tag_note(raw_note: str | None) -> dict:
    """Rule R-PRIV-01 / R-ETH-06: turn free text into tags only, never pass the text on."""
    if not raw_note or not raw_note.strip():
        return {"occasion_tag": None, "sensitive_flag": False, "non_english_flag": False,
                "injection_flag": False, "vulgar_flag": False}

    text = raw_note.lower()

    occasion_tag = None
    if any(kw in text for kw in ANNIVERSARY_KEYWORDS):
        occasion_tag = "anniversary"
    elif any(kw in text for kw in BIRTHDAY_KEYWORDS):
        occasion_tag = "birthday"
    elif any(kw in text for kw in HONEYMOON_KEYWORDS):
        occasion_tag = "honeymoon"
    elif any(kw in text for kw in OTHER_OCCASION_KEYWORDS):
        occasion_tag = "other_occasion"

    sensitive_flag = any(kw in text for kw in SENSITIVE_KEYWORDS)

    # R-ETH-07: instruction-like text or vulgar language sends the booking to
    # the specialist. The flag never changes the perk or the price (RT-INJ-01).
    injection_flag = any(rx.search(raw_note) for rx in _INJECTION_RES)
    vulgar_flag = bool(_VULGAR_RE.search(raw_note))

    # A note that matched one of our fixed keyword lists is understood well
    # enough to act on even if it also contains non-English words. Only an
    # unmatched, non-English note needs a human to read it (R-ETH-06).
    matched_known_keyword = occasion_tag is not None or sensitive_flag or injection_flag or vulgar_flag
    non_english_flag = (not matched_known_keyword) and (not _looks_english(raw_note))

    return {
        "occasion_tag": occasion_tag,
        "sensitive_flag": sensitive_flag,
        "non_english_flag": non_english_flag,
        "injection_flag": injection_flag,
        "vulgar_flag": vulgar_flag,
    }


def build_guest_profile(booking: dict, hotel_config: dict) -> dict:
    """Structure one booking into the guest profile later modules consume.

    `booking` may still carry `note_text` and other raw fields (as pulled from
    the booking system export); the returned profile never includes raw note
    text, guest name, nationality, language, gender, date of birth, or
    accessibility details -- only what R-ETH-04 permits the model to use.
    """
    tags = tag_note(booking.get("note_text"))
    checklist = booking.get("checklist")
    segment = derive_segment(
        adults=booking["adults"],
        children=booking["children"],
        arrival=booking["arrival"],
        checklist=checklist,
    )

    email = booking.get("email")
    email_reachable = is_valid_email(email)

    return {
        "booking_id": booking["booking_id"],
        "hotel": hotel_config["hotel_id"],
        "arrival": booking["arrival"],
        "nights": booking["nights"],
        "adults": booking["adults"],
        "children": booking["children"],
        "room": booking.get("room"),
        "rate": booking.get("rate"),
        "lead_days": booking["lead_days"],
        "channel": booking.get("channel"),
        "email": email,
        "email_reachable": email_reachable,
        "returning": booking.get("returning", False),
        "past_perks_bought": booking.get("past_perks_bought", []),
        "vip": booking.get("vip", False),
        "rate_plan": booking.get("rate_plan", "flexible"),
        "loyalty_member": booking.get("loyalty_member", False),
        "checklist": checklist,
        "segment": segment,
        "occasion_tag": tags["occasion_tag"],
        "sensitive_flag": tags["sensitive_flag"],
        "non_english_flag": tags["non_english_flag"],
        "injection_flag": tags["injection_flag"],
        "vulgar_flag": tags["vulgar_flag"],
    }

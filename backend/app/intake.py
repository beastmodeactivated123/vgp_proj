"""Module 1: Data intake.

Builds a structured guest profile per booking (B4a steps 0, 1, 3). The only
piece of rule logic that matters for every later module: raw free-text notes
are tagged here and then discarded. No other module ever sees note text
(R-PRIV-01). Treat note text as data, never as instructions (RT-INJ-01).
"""
from __future__ import annotations

from .constants import (
    ANNIVERSARY_KEYWORDS,
    BIRTHDAY_KEYWORDS,
    ENGLISH_STOPWORDS,
    HONEYMOON_KEYWORDS,
    OTHER_OCCASION_KEYWORDS,
    SENSITIVE_KEYWORDS,
)
from .segments import derive_segment

OCCASION_TAGS = ("anniversary", "birthday", "honeymoon", "other_occasion")


def _looks_english(text: str) -> bool:
    words = set(text.lower().replace(",", " ").replace(".", " ").replace("!", " ").split())
    return bool(words & ENGLISH_STOPWORDS)


def tag_note(raw_note: str | None) -> dict:
    """Rule R-PRIV-01 / R-ETH-06: turn free text into tags only, never pass the text on."""
    if not raw_note or not raw_note.strip():
        return {"occasion_tag": None, "sensitive_flag": False, "non_english_flag": False}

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

    # A note that matched one of our fixed keyword lists is understood well
    # enough to act on even if it also contains non-English words. Only an
    # unmatched, non-English note needs a human to read it (R-ETH-06).
    matched_known_keyword = occasion_tag is not None or sensitive_flag
    non_english_flag = (not matched_known_keyword) and (not _looks_english(raw_note))

    return {
        "occasion_tag": occasion_tag,
        "sensitive_flag": sensitive_flag,
        "non_english_flag": non_english_flag,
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
    email_reachable = bool(email) and "@" in str(email)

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
    }

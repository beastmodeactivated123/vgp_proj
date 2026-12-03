"""Rule-based reason writer (R-ETH-02, R-UX-02).

Builds the one-sentence, plain-language reason for an offer using only
booking details, checklist answers, and rule results -- never a guess about
the guest beyond those facts. This is a fixed rule, not the model: module 6
narrates around it, it never rewrites it.
"""
from __future__ import annotations

from datetime import date

from .perk_fit import has_signal
from .segments import WEEKEND_ARRIVAL_WEEKDAYS

NUMBER_WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven"}

OCCASION_PHRASES = {
    "anniversary": "celebrating an anniversary",
    "birthday": "celebrating a birthday",
    "honeymoon": "celebrating a honeymoon",
    "other_occasion": "celebrating an occasion",
}

DEFAULT_PERK_REASON = "Default perk for this segment; not enough information to personalize."


def _stay_phrase(profile: dict) -> str:
    nights = profile["nights"]
    number_word = NUMBER_WORDS.get(nights, str(nights))
    arrival_date = date.fromisoformat(profile["arrival"])
    timing = "weekend" if arrival_date.weekday() in WEEKEND_ARRIVAL_WEEKDAYS else "weekday"
    return f"{number_word}-night {timing} stay"


def _join_with_and(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])} and {items[-1]}"


def _interests_phrase(profile: dict) -> str | None:
    checklist = profile.get("checklist")
    if not checklist:
        return None
    interests = checklist.get("interests")
    if not interests:
        return None
    return f"interested in {_join_with_and(interests)}"


def _removed_full_phrase(removed: list[dict], hotel_config: dict, profile: dict) -> str | None:
    """Names a full perk only when the guest's own answers pointed at it (as in
    spec B6 Example 1: interested in spa, and the spa is full) -- otherwise a
    full perk isn't a fact about why THIS guest got THIS offer."""
    perks_by_id = {p["perk"]: p for p in hotel_config["perks"]}
    for entry in removed:
        if entry["rule"] != "R-OPS-01" or not has_signal(profile, entry["perk"]):
            continue
        short_name = perks_by_id[entry["perk"]]["short_name"]
        stay_date = entry["why"].split(" on ", 1)[-1]
        weekday_name = date.fromisoformat(stay_date).strftime("%A")
        return f"the {short_name} is full {weekday_name}"
    return None


def build_reason(profile: dict, removed: list[dict], hotel_config: dict) -> str:
    """Reason for a personalized (non-default) offer."""
    clauses = [_stay_phrase(profile)]

    occasion_phrase = OCCASION_PHRASES.get(profile.get("occasion_tag"))
    if occasion_phrase:
        clauses.append(occasion_phrase)

    interests_phrase = _interests_phrase(profile)
    if interests_phrase:
        clauses.append(interests_phrase)

    sentence = ", ".join(clauses)
    full_phrase = _removed_full_phrase(removed, hotel_config, profile)
    if full_phrase:
        sentence = f"{sentence}; {full_phrase}"

    return sentence + "."

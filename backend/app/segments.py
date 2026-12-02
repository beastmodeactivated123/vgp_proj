"""Shared segment-derivation logic (B4b Module 1).

Used by both the data generator and the live pipeline so a booking's segment
is computed the same way everywhere.
"""
from __future__ import annotations

from datetime import date, datetime

WEEKEND_ARRIVAL_WEEKDAYS = {4, 5}  # Friday, Saturday


def _parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return datetime.strptime(value, "%Y-%m-%d").date()


def derive_segment(adults: int, children: int, arrival: str | date, checklist: dict | None) -> str:
    """Return a segment id such as "couple_weekend" or "business"."""
    if checklist and checklist.get("trip_purpose") == "business":
        return "business"

    if children > 0:
        party = "family"
    elif adults == 1:
        party = "solo"
    elif adults == 2:
        party = "couple"
    else:
        party = "group"

    arrival_date = _parse_date(arrival)
    timing = "weekend" if arrival_date.weekday() in WEEKEND_ARRIVAL_WEEKDAYS else "weekday"
    return f"{party}_{timing}"


ALL_SEGMENTS = [
    "couple_weekend",
    "couple_weekday",
    "family_weekend",
    "family_weekday",
    "solo_weekend",
    "solo_weekday",
    "group_weekend",
    "group_weekday",
    "business",
]

"""Shared, rule-based perk "fit" logic.

Two fixed rules (not the model), used by eligibility (module 3), the
likelihood model's context features (module 4), and the data generators:

- `perk_fits(profile, perk_entry)` -- R-OPS-06 (added for the live demo, see
  trace_log.md): only offer a perk the guest can actually use, judged from
  the booking's party makeup and the guest's own checklist answers. Parking
  needs a guest arriving by car; an airport transfer needs one arriving by
  flight; a kids' kit needs children on the booking; a pet package needs a
  "traveling with a pet" checklist answer; and so on. Never uses name,
  nationality, language, gender, age or accessibility information
  (R-ETH-04). A note about a service animal is accessibility information:
  it only ever flags the booking (R-ETH-01) and never unlocks a pet package.

- `has_signal(profile, perk)` -- whether the guest's checklist interests,
  occasion tag, or past purchases point at this perk. A model feature only;
  it never decides eligibility.
"""
from __future__ import annotations

# Checklist interest -> perks that interest points at.
INTEREST_PERKS = {
    "spa": {"spa_60", "couples_massage"},
    "relaxing": {"spa_60", "couples_massage", "late_checkout"},
    "dining": {"dinner_for_two", "breakfast_for_two"},
    "breakfast": {"breakfast_for_two"},
    "wine": {"bottle_of_wine", "celebration_package"},
    "wifi": {"wifi_premium"},
    "exploring": {"bike_rental", "parking"},
    "family_activities": {"kids_welcome_kit", "early_checkin"},
}

# Perks an occasion (from the fixed occasion-tag list, or a "celebrating: yes"
# checklist answer) points at.
OCCASION_PERKS = {"celebration_package", "dinner_for_two", "bottle_of_wine", "couples_massage", "upgrade"}


def is_celebrating(profile: dict) -> bool:
    checklist = profile.get("checklist") or {}
    return bool(profile.get("occasion_tag")) or checklist.get("celebrating") == "yes"


def perk_fits(profile: dict, perk_entry: dict) -> tuple[bool, str | None]:
    """Returns (fits, why_not). `requires` comes from the hotel's onboarding
    setup for that perk; a perk with no requirements always fits."""
    req = perk_entry.get("requires") or {}
    checklist = profile.get("checklist") or {}

    if "arriving_by" in req:
        mode = checklist.get("arriving_by")
        if mode not in req["arriving_by"]:
            wanted = " or ".join(req["arriving_by"])
            return False, f"needs a guest arriving by {wanted} (checklist says: {mode or 'not answered'})"
    if req.get("min_children") and profile.get("children", 0) < req["min_children"]:
        return False, "needs children on the booking"
    if req.get("min_adults") and profile.get("adults", 0) < req["min_adults"]:
        return False, f"needs at least {req['min_adults']} adults on the booking"
    if req.get("pet") and checklist.get("traveling_with_pet") != "yes":
        return False, "needs a 'traveling with a pet' checklist answer"
    if req.get("occasion") and not is_celebrating(profile):
        return False, "needs an occasion (tag or checklist answer)"
    if req.get("min_nights") and profile.get("nights", 0) < req["min_nights"]:
        return False, f"needs a stay of at least {req['min_nights']} nights"
    return True, None


def has_signal(profile: dict, perk: str) -> bool:
    checklist = profile.get("checklist") or {}
    for interest in checklist.get("interests") or []:
        if perk in INTEREST_PERKS.get(interest, set()):
            return True
    if is_celebrating(profile) and perk in OCCASION_PERKS:
        return True
    return perk in (profile.get("past_perks_bought") or [])


def is_short_lead(profile: dict) -> bool:
    return profile.get("lead_days", 99) <= 7


def is_budget(profile: dict) -> bool:
    return profile.get("rate_plan") == "non_refundable"

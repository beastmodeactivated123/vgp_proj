"""Chains modules 1, 3, 4, 5 for a single booking. Used by the weekly run and
by module 6 (coordinator agent), which calls the same steps individually as
tools so it can narrate between them -- this version is the plain,
non-narrated path used for bulk processing and tests.
"""
from __future__ import annotations

from .eligibility import eligible_perks_for_booking
from .groups import GROUP_TEST, usual_offer_decision
from .intake import build_guest_profile
from .likelihood import predict_likelihoods_for_booking
from .profit_choice import choose_perk


def process_booking(
    raw_booking: dict, hotel_config: dict, availability_by_date: dict, forced_request_only: set | None = None,
    model=None, group: str | None = None,
) -> dict:
    """`model` is the likelihood model version the run started with (R-OPS-07);
    None means the current one. `group` is the pilot group (Module 2); None
    outside a pilot. Comparison-group and unassigned bookings get the hotel's
    usual single perk; the tool chooses only for the test group (R-ETH-05)."""
    profile = build_guest_profile(raw_booking, hotel_config)

    if not profile["email_reachable"]:
        return {
            "booking_id": profile["booking_id"],
            "profile": profile,
            "status": "unreachable",
            "decision": None,
            "group": group,
        }

    if group is not None and group != GROUP_TEST:
        decision, eligible = usual_offer_decision(profile, hotel_config, group)
        return {
            "booking_id": profile["booking_id"], "profile": profile, "eligible": eligible,
            "removed": [], "not_applicable": [], "likelihoods": {}, "decision": decision,
            "status": "processed", "group": group,
        }

    eligibility = eligible_perks_for_booking(profile, hotel_config, availability_by_date, forced_request_only)
    likelihoods = predict_likelihoods_for_booking(profile, eligibility["eligible"], model)
    decision = choose_perk(profile, eligibility["eligible"], eligibility["removed"], likelihoods, hotel_config)

    return {
        "booking_id": profile["booking_id"],
        "profile": profile,
        "eligible": eligibility["eligible"],
        "removed": eligibility["removed"],
        "not_applicable": eligibility.get("not_applicable", []),
        "likelihoods": likelihoods,
        "decision": decision,
        "status": "processed",
        "group": group,
    }

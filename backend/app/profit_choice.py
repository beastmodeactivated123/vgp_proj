"""Module 5: Profit and choice (B4a step 6).

Picks the perk with the highest expected profit (likelihood x profit) among
perks above the "reasonable chance" threshold (R-OPS-04). If the guest has
very little information, uses the segment default perk instead, with the
fixed reason sentence (R-ETH-02). If nothing clears the threshold, sends no
offer. This module decides nothing about availability or minimum price --
that's module 3's job; it only ever works with perks module 3 already
marked eligible.

Likelihood values are an input here (module 4's job to produce them, or a
fixed test fixture per spec's testing plan) -- this module is deliberately
agnostic to where they came from.
"""
from __future__ import annotations

from .reason import DEFAULT_PERK_REASON, build_reason

SOURCE_SEGMENT_DEFAULT = "segment_default"
SOURCE_LIKELIHOOD_CHOICE = "likelihood_choice"
SOURCE_NO_OFFER = "no_offer"


def is_low_information(profile: dict) -> bool:
    """R-OPS-04: "very little information" -- no checklist and no occasion
    signal from notes. Matches spec B6 Example 2 and TC-FALL-01."""
    return profile.get("checklist") is None and profile.get("occasion_tag") is None


def choose_perk(profile: dict, eligible: list[dict], removed: list[dict], likelihoods: dict, hotel_config: dict) -> dict:
    base = {"booking_id": profile["booking_id"], "flags": []}
    threshold = hotel_config["thresholds"]["reasonable_chance_threshold"]

    if is_low_information(profile):
        segment = profile["segment"]
        default_perk_id = hotel_config["segment_defaults"].get(segment)
        perk_entry = next((p for p in eligible if p["perk"] == default_perk_id), None)
        if perk_entry is None:
            return {**base, "perk": None, "source": SOURCE_NO_OFFER,
                    "reason": "The segment's default perk is not eligible for this stay."}
        return {
            **base,
            "perk": perk_entry["perk"],
            "source": SOURCE_SEGMENT_DEFAULT,
            "status": perk_entry["status"],
            "reason": DEFAULT_PERK_REASON,
        }

    scored = []
    for perk_entry in eligible:
        likelihood = likelihoods.get(perk_entry["perk"])
        if likelihood is None or likelihood < threshold:
            continue
        profit = perk_entry["price"] - perk_entry["cost"]
        expected_profit = round(likelihood * profit, 4)
        scored.append({**perk_entry, "likelihood": likelihood, "profit": profit, "expected_profit": expected_profit})

    if not scored:
        return {**base, "perk": None, "source": SOURCE_NO_OFFER,
                "reason": "No perk cleared the reasonable-chance threshold for this guest."}

    best = max(scored, key=lambda s: s["expected_profit"])
    return {
        **base,
        "perk": best["perk"],
        "source": SOURCE_LIKELIHOOD_CHOICE,
        "status": best["status"],
        "likelihood": best["likelihood"],
        "profit": best["profit"],
        "expected_profit": best["expected_profit"],
        "reason": build_reason(profile, removed, hotel_config),
    }

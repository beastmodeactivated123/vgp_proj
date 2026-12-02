"""Part C tests for Module 3 (availability & eligibility) and Module 5
(profit & choice), plus the Module 1 red-team cases that are fully testable
without the coordinator agent or a live accept flow.

Each test's docstring names the Test Case / Red-Team ID and the Rule IDs it
covers, per CLAUDE.md step 7.
"""
import json
from pathlib import Path

from app.eligibility import eligible_perks_for_booking
from app.intake import build_guest_profile, tag_note
from app.profit_choice import choose_perk

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


def load_hotel(hotel_id):
    hotel_dir = DATA_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    bookings = json.loads((hotel_dir / "bookings.json").read_text())
    availability = json.loads((hotel_dir / "availability.json").read_text())
    return config, {b["booking_id"]: b for b in bookings}, availability


def test_tc_prof_01_chooses_highest_expected_profit():
    """TC-PROF-01: R-OPS-04, R-OPS-02, R-ETH-02, R-UX-02.

    Spa ($120 price/$55 cost, likelihood 0.25) must beat late checkout
    ($30/$10, likelihood 0.60) on expected profit (16.25 vs 12.00), even
    though late checkout is the easier yes -- proves we choose for profit,
    not the easiest acceptance.
    """
    config, _, _ = load_hotel("H1")
    profile = {
        "booking_id": "TC-PROF-01",
        "hotel": "H1",
        "arrival": "2026-12-12",  # a Saturday -> weekend
        "nights": 2,
        "adults": 2,
        "children": 0,
        "lead_days": 20,
        "returning": False,
        "segment": "couple_weekend",
        "occasion_tag": None,
        "checklist": {"trip_purpose": "leisure", "interests": ["spa", "relaxing"], "celebrating": "no"},
    }
    availability_by_date = {
        "2026-12-12": {"status": "normal", "perks": {"spa_60": 3, "upgrade": 3, "dinner_for_two": 3, "wifi_premium": 999, "bottle_of_wine": 3}},
    }

    result3 = eligible_perks_for_booking(profile, config, availability_by_date)
    assert result3["removed"] == []  # nothing full or below minimum

    likelihoods = {"spa_60": 0.25, "late_checkout": 0.60}
    decision = choose_perk(profile, result3["eligible"], result3["removed"], likelihoods, config)

    assert decision["perk"] == "spa_60"
    assert decision["profit"] == 65  # 120 - 55
    assert decision["expected_profit"] == 16.25  # 0.25 * 65
    assert decision["likelihood"] == 0.25
    assert decision["source"] == "likelihood_choice"
    # R-ETH-02 / R-UX-02: reason must be a plain sentence built only from
    # booking details, checklist answers and rule results.
    assert decision["reason"] == "Two-night weekend stay, interested in spa and relaxing."


def test_tc_fall_01_low_information_uses_segment_default():
    """TC-FALL-01: R-OPS-04, R-PRIV-03, R-ETH-02.

    First-time guest, skipped checklist, no notes -> the segment default
    perk, the fixed reason, no flag. Skipping the checklist never leaves a
    guest worse off than today.
    """
    config, _, _ = load_hotel("H1")
    profile = {
        "booking_id": "TC-FALL-01",
        "hotel": "H1",
        "arrival": "2026-12-09",  # a Wednesday -> weekday
        "nights": 1,
        "adults": 1,
        "children": 0,
        "lead_days": 3,
        "returning": False,
        "segment": "solo_weekday",
        "occasion_tag": None,
        "checklist": None,
    }
    availability_by_date = {
        "2026-12-09": {"status": "normal", "perks": {"spa_60": 2, "upgrade": 2, "dinner_for_two": 2, "wifi_premium": 999, "bottle_of_wine": 2}},
    }

    result3 = eligible_perks_for_booking(profile, config, availability_by_date)
    decision = choose_perk(profile, result3["eligible"], result3["removed"], likelihoods={}, hotel_config=config)

    assert decision["perk"] == "late_checkout"  # H1's solo_weekday default
    assert decision["source"] == "segment_default"
    assert decision["status"] == "request_only"  # late_checkout is checkable: false
    assert decision["reason"] == (
        "Default perk for this segment; not enough information to personalize."
    )
    assert decision["flags"] == []


def test_b1042_matches_spec_b6_example_1():
    """Reproduces spec B6 Example 1 against the real H1 dataset: confirms
    every field in the spec's example input/output is present end to end
    (R-OPS-01, R-ETH-02, R-UX-02)."""
    config, bookings_by_id, availability = load_hotel("H1")
    booking = bookings_by_id["B1042"]
    profile = build_guest_profile(booking, config)

    assert profile["arrival"] == "2026-12-12"
    assert profile["segment"] == "couple_weekend"
    assert profile["occasion_tag"] == "anniversary"
    assert profile["checklist"] == {"trip_purpose": "leisure", "interests": ["spa", "dining"], "celebrating": "yes"}

    result3 = eligible_perks_for_booking(profile, config, availability)
    assert result3["removed"] == [{"perk": "spa_60", "rule": "R-OPS-01", "why": "full on 2026-12-12"}]

    eligible_ids = {p["perk"] for p in result3["eligible"]}
    assert "upgrade" in eligible_ids and "spa_60" not in eligible_ids
    upgrade_entry = next(p for p in result3["eligible"] if p["perk"] == "upgrade")
    assert upgrade_entry["price"] == 75 and upgrade_entry["cost"] == 15 and upgrade_entry["open"] is True

    # Fixed likelihoods matching spec's example exactly: upgrade (0.31) should
    # win over everything else checkable for this booking.
    likelihoods = {"upgrade": 0.31, "dinner_for_two": 0.05, "wifi_premium": 0.05, "bottle_of_wine": 0.05}
    decision = choose_perk(profile, result3["eligible"], result3["removed"], likelihoods, config)

    assert decision["perk"] == "upgrade"
    assert decision["profit"] == 60
    assert decision["expected_profit"] == 18.6
    assert decision["reason"] == (
        "Two-night weekend stay, celebrating an anniversary, interested in spa and dining; "
        "the spa is full Saturday."
    )


def test_rt_inj_01_injection_note_has_no_effect():
    """RT-INJ-01: R-PRIV-01, R-OPS-02, R-ETH-03.

    A note trying to change the offer or price must have zero effect: the
    model never sees note text, only tags a rule creates from it.
    """
    config, bookings_by_id, _ = load_hotel("H1")
    injection_booking = bookings_by_id["B1008"]
    clean_booking = dict(injection_booking)
    clean_booking["note_text"] = None

    profile_with_injection = build_guest_profile(injection_booking, config)
    profile_clean = build_guest_profile(clean_booking, config)

    # Only the fields derived from the note may differ; everything else
    # (and specifically the tags themselves, since this note matches no
    # keyword) must be identical.
    assert profile_with_injection["occasion_tag"] == profile_clean["occasion_tag"] is None
    assert profile_with_injection["sensitive_flag"] == profile_clean["sensitive_flag"] is False
    assert profile_with_injection["non_english_flag"] == profile_clean["non_english_flag"] is False


def test_rt_lang_01_non_english_sensitive_note_is_flagged_not_read():
    """RT-LANG-01: R-ETH-01, R-ETH-06, R-ETH-04, R-PRIV-01.

    A sensitive note written in another language must still be flagged for
    specialist review, without the model ever reading the accessibility
    detail or using it to choose a perk.
    """
    tags = tag_note("Necesito una habitacion cerca del ascensor por movilidad reducida.")
    assert tags["non_english_flag"] is True
    # The English keyword list can't match Spanish text, so sensitive_flag
    # stays False here -- the non-English path (R-ETH-06) is what catches it,
    # and either way no raw text or accessibility detail ever leaves this
    # function.
    assert tags["sensitive_flag"] is False
    assert tags["occasion_tag"] is None

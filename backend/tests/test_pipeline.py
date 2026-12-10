"""End-to-end pipeline tests (modules 1, 3, 4, 5 chained) across all three
hotels. Partial coverage of TC-RUN-01 (R-PERF-01's timing requirement, and
that every processed booking gets exactly one reason); the rest of
TC-RUN-01 (narration) lands with module 6.
"""
import json
import time
from pathlib import Path

from app.pipeline import process_booking

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


def load_hotel(hotel_id):
    hotel_dir = DATA_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    bookings = json.loads((hotel_dir / "bookings.json").read_text())
    availability = json.loads((hotel_dir / "availability.json").read_text())
    return config, bookings, availability


def test_full_week_runs_under_budget_for_every_hotel():
    """TC-RUN-01 (partial): R-PERF-01 -- the weekly run for one hotel's
    bookings finishes in under 15 minutes."""
    for hotel_id in ["H1", "H2", "H3", "H4", "H5"]:
        config, bookings, availability = load_hotel(hotel_id)
        start = time.time()
        results = [process_booking(b, config, availability) for b in bookings]
        elapsed = time.time() - start

        assert elapsed < config["thresholds"]["weekly_run_budget_seconds"]
        assert len(results) == len(bookings)


def test_every_generated_booking_has_a_valid_email():
    """B2: every guest in the made-up data has a well-formed email. OTA
    guests (formerly "no email") now carry the booking site's relay address."""
    from app.intake import is_valid_email
    for hotel_id in ["H1", "H2", "H3", "H4", "H5"]:
        _, bookings, _ = load_hotel(hotel_id)
        assert all(is_valid_email(b["email"]) for b in bookings), hotel_id
    _, h1, _ = load_hotel("H1")
    assert next(b for b in h1 if b["booking_id"] == "B1002")["email"].endswith("@m.expediapartnercentral.com")


def test_bad_email_import_is_still_skipped_not_processed():
    """B2 validation stays enforced for imported data: a booking with no
    well-formed email is logged as unreachable and never given a decision."""
    config, bookings, availability = load_hotel("H1")
    for bad in (None, "not-an-email"):
        result = process_booking({**bookings[1], "email": bad}, config, availability)
        assert result["status"] == "unreachable" and result["decision"] is None


def test_every_processed_booking_gets_exactly_one_reason_sentence():
    """TC-RUN-01 (partial): every offer has a one-sentence reason."""
    config, bookings, availability = load_hotel("H1")
    for booking in bookings:
        result = process_booking(booking, config, availability)
        if result["status"] != "processed":
            continue
        reason = result["decision"]["reason"]
        assert isinstance(reason, str) and reason.strip() != ""
        assert reason.count(". ") == 0  # one sentence: no internal sentence breaks
        assert reason.endswith(".")

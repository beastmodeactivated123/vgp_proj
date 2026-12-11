"""Module 8 (template filling and sending) tests: R-UX-01, R-UX-04."""
import json
from pathlib import Path

from app.email_templates import fill_template, flag_urgency_words, load_templates

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


def test_fill_template_matches_spec_b3_example_exactly():
    """R-UX-01: filling blanks is plain substitution, never model-written text."""
    config = json.loads((DATA_DIR / "H1" / "config.json").read_text())
    perk_entry = next(p for p in config["perks"] if p["perk"] == "upgrade")
    profile = {"arrival": "2026-12-12", "first_name": "Jordan"}
    templates = load_templates("H1")

    body = fill_template(templates["upgrade"], profile, perk_entry)

    assert body == "Hi Jordan, make your Saturday arrival special with a room upgrade for $75."


def test_fill_template_never_crashes_on_a_missing_field():  # Module 8, R-UX-01: a rule fills blanks, never the model
    profile = {"arrival": "2026-12-12", "first_name": None}
    config = json.loads((DATA_DIR / "H1" / "config.json").read_text())
    perk_entry = next(p for p in config["perks"] if p["perk"] == "upgrade")
    templates = load_templates("H1")

    body = fill_template(templates["upgrade"], profile, perk_entry)
    assert "there" in body  # falls back rather than crashing or leaving "None"


def test_urgency_word_flag_catches_false_scarcity_language():
    """R-UX-04: a rule flags templates with common urgency words for review."""
    templates = load_templates("H3")
    assert flag_urgency_words(templates["dinner_for_two"]) == ["only one spot left"]
    assert flag_urgency_words(templates["upgrade"]) == []


def test_every_hotel_has_a_template_for_every_perk():  # Module 8, B2 email templates: one per perk
    for hotel_id in ["H1", "H2", "H3", "H4", "H5"]:
        config = json.loads((DATA_DIR / hotel_id / "config.json").read_text())
        templates = load_templates(hotel_id)
        for perk in config["perks"]:
            assert perk["perk"] in templates, f"{hotel_id} missing a template for {perk['perk']}"

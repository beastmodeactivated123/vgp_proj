"""Module 8: Template filling and sending (B4a step 9).

Fills the specialist's own template text with booking facts. The model
never writes or rewrites guest-facing email text (R-UX-01) -- this is a
plain string-substitution rule, nothing more. Also checks templates for
urgency/scarcity language that isn't backed by anything real (R-UX-04);
that check runs once per template review, not per send, but is exposed
here so the UI can flag it.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .constants import URGENCY_WORDS

HOTELS_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


class _SafeDict(dict):
    def __missing__(self, key):
        return f"{{{key}}}"


def load_templates(hotel_id: str) -> dict[str, str]:
    path = HOTELS_DIR / hotel_id / "templates.json"
    return json.loads(path.read_text())


def flag_urgency_words(template: str) -> list[str]:
    lowered = template.lower()
    return [phrase for phrase in URGENCY_WORDS if phrase in lowered]


def fill_template(template: str, profile: dict, perk_entry: dict) -> str:
    arrival_date = date.fromisoformat(profile["arrival"])
    fields = {
        "first_name": profile.get("first_name") or "there",
        "arrival_day": arrival_date.strftime("%A"),
        "arrival_date": f"{arrival_date.strftime('%B')} {arrival_date.day}",
        "perk_name": perk_entry["short_name"],
        "perk_display_name": perk_entry["display_name"],
        "price": perk_entry["price"],
    }
    return template.format_map(_SafeDict(fields))


def render_email_for_row(row: dict, hotel_config: dict, templates: dict[str, str]) -> dict:
    decision = row["decision"]
    perk_id = decision.get("perk") if decision else None
    if not perk_id:
        return {"error": "No perk was offered for this booking; nothing to send."}

    perk_entry = next(p for p in hotel_config["perks"] if p["perk"] == perk_id)
    template = templates.get(perk_id)
    if not template:
        return {"error": f"No email template configured for perk '{perk_id}'."}

    profile = dict(row["profile"])
    profile["first_name"] = row["raw_booking"].get("first_name")

    body = fill_template(template, profile, perk_entry)
    return {
        "perk": perk_id,
        "body": body,
        "urgency_flags": flag_urgency_words(template),
    }

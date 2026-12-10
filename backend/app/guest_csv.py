"""Guest list as CSV: the same bookings as bookings.json, one row per booking.

`bookings_to_csv` writes it; `parse_guest_csv` reads an uploaded file back
into the exact booking shape the pipeline already uses. Round-tripping a
hotel's bookings.json through both gives the same bookings.

Flattening rules:
- lists (past_perks_bought, interests) are joined with ';'
- the checklist becomes five columns; all five blank means the guest skipped
  it (checklist = null), which is how B2's low-info guests stay low-info
- note_text is kept as plain data. It is scanned by the note rule like any
  other note and never reaches a model (R-PRIV-01, RT-INJ-01).

Columns we don't know are dropped, never stored. That includes personal
traits such as nationality or gender, which must not influence a perk
(R-ETH-04); the upload result lists them so the specialist sees what was cut.
"""
from __future__ import annotations

import csv
import io
from datetime import date

BOOKING_COLUMNS = [
    "booking_id", "first_name", "email", "arrival", "nights", "adults", "children",
    "room", "rate", "rate_plan", "lead_days", "channel", "loyalty_member", "returning",
    "vip", "past_perks_bought",
]
CHECKLIST_COLUMNS = ["trip_purpose", "interests", "celebrating", "arriving_by", "traveling_with_pet"]
COLUMNS = BOOKING_COLUMNS + CHECKLIST_COLUMNS + ["note_text", "simulate_sellout_perk"]
REQUIRED = ["booking_id", "arrival", "nights", "adults", "room", "rate"]

INT_FIELDS = {"nights": (1, 60), "adults": (1, 12), "children": (0, 12), "rate": (0, 100000), "lead_days": (0, 730)}
BOOL_FIELDS = ["loyalty_member", "returning", "vip"]
CHOICES = {
    "rate_plan": {"flexible", "non_refundable", "package"},
    "channel": {"direct", "booking.com", "expedia", "phone"},
    "trip_purpose": {"leisure", "business"},
    "celebrating": {"yes", "no"},
    "arriving_by": {"car", "flight", "train", "not_sure"},
    "traveling_with_pet": {"yes", "no"},
}
INTEREST_CHOICES = {"breakfast", "dining", "exploring", "family_activities", "relaxing", "spa", "wifi", "wine"}
# Columns we name in the "ignored" message so nobody thinks they were used.
SENSITIVE_HINTS = {"nationality", "country", "language", "gender", "sex", "age", "birth", "dob",
                   "accessibility", "disability", "religion", "ethnicity", "race"}

MAX_BYTES = 2_000_000
MAX_ROWS = 2000
_TRUE = {"true", "yes", "y", "1"}
_FALSE = {"false", "no", "n", "0", ""}


def _join(values) -> str:
    return ";".join(values or [])


def _split(text: str) -> list[str]:
    return [v.strip() for v in text.split(";") if v.strip()]


def bookings_to_csv(bookings: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for b in bookings:
        checklist = b.get("checklist") or {}
        row = {k: b.get(k) for k in BOOKING_COLUMNS}
        for k in BOOL_FIELDS:
            row[k] = "true" if b.get(k) else "false"
        row["past_perks_bought"] = _join(b.get("past_perks_bought"))
        row["first_name"] = b.get("first_name") or ""
        row["email"] = b.get("email") or ""
        for k in CHECKLIST_COLUMNS:
            v = checklist.get(k)
            row[k] = _join(v) if isinstance(v, list) else (v or "")
        row["note_text"] = b.get("note_text") or ""
        sellout = b.get("simulate_sellout_perk")
        row["simulate_sellout_perk"] = sellout if sellout else ""
        writer.writerow(row)
    return out.getvalue()


def parse_guest_csv(text: str, config: dict, week_dates: list[str]) -> tuple[list[dict], list[str]]:
    """Return (bookings, ignored_columns). Raises ValueError listing every bad
    row if anything is wrong, so a file is loaded whole or not at all."""
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"The file is over {MAX_BYTES // 1_000_000} MB.")
    text = text.lstrip("﻿")  # Excel's UTF-8 marker
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip() for h in (reader.fieldnames or [])]
    if not header:
        raise ValueError("The file is empty.")
    reader.fieldnames = header
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ValueError(f"Missing column(s): {', '.join(missing)}. Download the sample CSV for the right headers.")
    ignored = [h for h in header if h and h not in COLUMNS]

    perks = {p["perk"] for p in config["perks"]}
    week = set(week_dates)
    bookings, errors, seen = [], [], set()
    for line, raw in enumerate(reader, start=2):
        if line - 1 > MAX_ROWS:
            raise ValueError(f"Too many rows: the limit is {MAX_ROWS}.")
        cell = {k: (raw.get(k) or "").strip() for k in COLUMNS}
        if not any(cell.values()):
            continue  # blank line
        problems = []
        b: dict = {}

        bid = cell["booking_id"]
        if not bid:
            problems.append("booking_id is blank")
        elif bid in seen:
            problems.append(f"booking_id {bid} appears twice")
        seen.add(bid)
        b["booking_id"] = bid

        try:
            date.fromisoformat(cell["arrival"])
            if week and cell["arrival"] not in week:
                problems.append(f"arrival {cell['arrival']} is not in this week ({min(week)} to {max(week)})")
        except ValueError:
            problems.append(f"arrival '{cell['arrival']}' is not a date like 2026-12-12")
        b["arrival"] = cell["arrival"]

        for k, (lo, hi) in INT_FIELDS.items():
            value = cell[k] or {"children": "0", "lead_days": "14"}.get(k, "")
            try:
                n = int(float(value))
                if not lo <= n <= hi:
                    raise ValueError
                b[k] = n
            except ValueError:
                problems.append(f"{k} '{cell[k]}' must be a whole number from {lo} to {hi}")

        for k in BOOL_FIELDS:
            v = cell[k].lower()
            if v not in _TRUE | _FALSE:
                problems.append(f"{k} '{cell[k]}' must be true or false")
            b[k] = v in _TRUE

        b["room"] = cell["room"]
        if not b["room"]:
            problems.append("room is blank")
        b["rate_plan"] = cell["rate_plan"] or "flexible"
        b["channel"] = cell["channel"] or "direct"
        for k in ("rate_plan", "channel"):
            if b[k] not in CHOICES[k]:
                problems.append(f"{k} '{b[k]}' must be one of: {', '.join(sorted(CHOICES[k]))}")

        b["first_name"] = cell["first_name"] or None
        b["email"] = cell["email"]  # an unusable address is allowed: the guest just isn't emailed (B2)

        past = _split(cell["past_perks_bought"])
        unknown = [p for p in past if p not in perks]
        if unknown:
            problems.append(f"past_perks_bought has unknown perk(s): {', '.join(unknown)}")
        b["past_perks_bought"] = past

        checklist = {}
        for k in CHECKLIST_COLUMNS:
            if not cell[k]:
                continue
            if k == "interests":
                values = _split(cell[k])
                bad = [v for v in values if v not in INTEREST_CHOICES]
                if bad:
                    problems.append(f"interests has unknown value(s): {', '.join(bad)}")
                checklist[k] = values
            else:
                if cell[k] not in CHOICES[k]:
                    problems.append(f"{k} '{cell[k]}' must be one of: {', '.join(sorted(CHOICES[k]))}")
                checklist[k] = cell[k]
        if checklist:
            checklist.setdefault("interests", [])  # answered the checklist, ticked no interests
            checklist = {k: checklist[k] for k in CHECKLIST_COLUMNS if k in checklist}
        b["checklist"] = checklist or None

        b["note_text"] = cell["note_text"] or None
        sellout = cell["simulate_sellout_perk"]
        if sellout.lower() in ("", "false", "no"):
            b["simulate_sellout_perk"] = False
        elif sellout == "any" or sellout in perks:
            b["simulate_sellout_perk"] = sellout
        else:
            problems.append(f"simulate_sellout_perk '{sellout}' must be blank, 'any' or a perk id")

        if problems:
            errors.append(f"Row {line}: " + "; ".join(problems))
        else:
            bookings.append({k: b[k] for k in _JSON_ORDER})

    if errors:
        shown = errors[:15]
        more = f" (and {len(errors) - 15} more rows)" if len(errors) > 15 else ""
        raise ValueError("Nothing was loaded. Fix these rows: " + " | ".join(shown) + more)
    if not bookings:
        raise ValueError("The file has a header but no guests.")
    return bookings, ignored


# Same key order as bookings.json, so an uploaded list looks like the sample.
_JSON_ORDER = ["booking_id", "arrival", "nights", "adults", "children", "room", "rate", "rate_plan",
               "loyalty_member", "lead_days", "channel", "first_name", "email", "returning", "vip",
               "past_perks_bought", "checklist", "note_text", "simulate_sellout_perk"]


def describe_ignored(ignored: list[str]) -> str | None:
    if not ignored:
        return None
    personal = [h for h in ignored if any(s in h.lower() for s in SENSITIVE_HINTS)]
    msg = f"Ignored column(s) we don't use: {', '.join(ignored)}."
    if personal:
        msg += f" {', '.join(personal)} can never be used to pick a perk (R-ETH-04), so they were not stored."
    return msg

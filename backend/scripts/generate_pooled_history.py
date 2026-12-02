"""Generates made-up pooled, anonymized acceptance history (B2 input) used
only to train the likelihood model (module 4). Anonymized by design: rows
are segment/perk aggregates, never individual guest records (R-PRIV-02).

Run: python backend/scripts/generate_pooled_history.py
"""
from __future__ import annotations

import json
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.segments import ALL_SEGMENTS  # noqa: E402

OUT_PATH = ROOT / "data" / "pooled_acceptance_history.json"

PERKS = ["spa_60", "upgrade", "dinner_for_two", "late_checkout", "early_checkin", "wifi_premium", "bottle_of_wine"]

BASE_RATE = 0.10

# Qualitative affinity multipliers: how much more/less likely a segment is to
# accept a given perk, relative to the base rate. Made-up but directionally
# realistic (B8: "guest traits ... predict perk interest" is an assumption to verify).
AFFINITY = {
    "spa_60": {
        "couple_weekend": 2.5, "couple_weekday": 1.3, "solo_weekend": 1.0,
        "solo_weekday": 0.6, "family_weekend": 0.5, "family_weekday": 0.3,
        "group_weekend": 0.8, "group_weekday": 0.5, "business": 0.2,
    },
    "upgrade": {
        "couple_weekend": 1.3, "couple_weekday": 1.1, "solo_weekend": 1.0,
        "solo_weekday": 0.9, "family_weekend": 1.4, "family_weekday": 1.2,
        "group_weekend": 1.3, "group_weekday": 1.1, "business": 1.2,
    },
    "dinner_for_two": {
        "couple_weekend": 1.9, "couple_weekday": 1.6, "solo_weekend": 0.7,
        "solo_weekday": 0.5, "family_weekend": 0.6, "family_weekday": 0.4,
        "group_weekend": 1.0, "group_weekday": 0.8, "business": 0.5,
    },
    "late_checkout": {
        "couple_weekend": 1.2, "couple_weekday": 1.1, "solo_weekend": 1.1,
        "solo_weekday": 1.5, "family_weekend": 1.3, "family_weekday": 1.2,
        "group_weekend": 1.0, "group_weekday": 1.0, "business": 1.4,
    },
    "early_checkin": {
        "couple_weekend": 1.1, "couple_weekday": 1.0, "solo_weekend": 1.0,
        "solo_weekday": 1.0, "family_weekend": 1.4, "family_weekday": 1.3,
        "group_weekend": 1.1, "group_weekday": 1.0, "business": 1.1,
    },
    "wifi_premium": {
        "couple_weekend": 0.6, "couple_weekday": 0.7, "solo_weekend": 0.9,
        "solo_weekday": 1.0, "family_weekend": 0.6, "family_weekday": 0.7,
        "group_weekend": 0.6, "group_weekday": 0.7, "business": 2.5,
    },
    "bottle_of_wine": {
        "couple_weekend": 1.8, "couple_weekday": 1.5, "solo_weekend": 0.8,
        "solo_weekday": 0.6, "family_weekend": 0.5, "family_weekday": 0.4,
        "group_weekend": 1.0, "group_weekday": 0.8, "business": 0.4,
    },
}


def main():
    rng = random.Random(7)
    rows = []
    for perk in PERKS:
        for segment in ALL_SEGMENTS:
            multiplier = AFFINITY[perk][segment]
            rate = max(0.01, min(0.9, BASE_RATE * multiplier * rng.uniform(0.85, 1.15)))
            offered = rng.randint(80, 220)
            accepted = round(offered * rate)
            rows.append({
                "segment": segment,
                "perk": perk,
                "offered": offered,
                "accepted": accepted,
            })

    OUT_PATH.write_text(json.dumps(rows, indent=2))
    print(f"Wrote {len(rows)} pooled acceptance history rows to {OUT_PATH}")


if __name__ == "__main__":
    main()

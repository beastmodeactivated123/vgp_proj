"""Generates made-up pooled, anonymized acceptance history (B2 input) used
only to train the likelihood model (module 4). Anonymized by design: rows
are aggregate counts, never individual guest records, and carry no hotel or
guest identifiers (R-PRIV-02).

Each row is one cell of: segment x perk x three coarse context fields --
  signal:  did the guest's checklist/occasion/past purchases point at the perk?
  lead:    booked within 7 days ("short") or further out ("long")
  budget:  non-refundable rate plan (a price-sensitivity proxy from the booking)
All three come from booking details and checklist answers only (R-ETH-04).

Rates are spread out so the demo shows both yeses and plenty of declines
(about 31% of all pooled offers accepted; the profit-ranked offers the tool
actually sends land around 40%).

Run: python backend/scripts/generate_pooled_history.py
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.segments import ALL_SEGMENTS  # noqa: E402

OUT_PATH = ROOT / "data" / "pooled_acceptance_history.json"

BASE_RATE = 0.26

# Qualitative affinity multipliers: how much more/less likely a segment is to
# accept a given perk, relative to the base rate. Made-up but directionally
# realistic (B8: "guest traits ... predict perk interest" is an assumption to verify).
#                    c_we  c_wd  f_we  f_wd  s_we  s_wd  g_we  g_wd  biz
AFFINITY_TABLE = {
    "spa_60":          [2.6, 1.4, 0.5, 0.3, 1.0, 0.6, 0.8, 0.5, 0.2],
    "upgrade":         [1.6, 1.1, 1.4, 1.2, 1.0, 0.9, 1.3, 1.1, 1.2],
    "dinner_for_two":  [1.9, 1.6, 0.6, 0.4, 0.7, 0.5, 1.0, 0.8, 0.5],
    "late_checkout":   [1.2, 1.1, 1.3, 1.2, 1.1, 1.5, 1.0, 1.0, 1.4],
    "early_checkin":   [1.1, 1.0, 1.4, 1.3, 1.0, 1.0, 1.1, 1.0, 1.1],
    "wifi_premium":    [0.6, 0.7, 0.6, 0.7, 0.9, 1.0, 0.6, 0.7, 2.6],
    "bottle_of_wine":  [1.8, 1.5, 0.5, 0.4, 0.8, 0.6, 1.0, 0.8, 0.4],
    "couples_massage": [0.6, 0.45, 0.15, 0.1, 0.15, 0.1, 0.15, 0.1, 0.05],
    "breakfast_for_two": [1.3, 1.4, 1.2, 1.3, 0.9, 1.0, 1.1, 1.1, 0.9],
    "celebration_package": [1.7, 1.2, 0.9, 0.7, 0.6, 0.4, 1.1, 0.8, 0.2],
    "parking":         [1.0, 1.1, 1.6, 1.5, 0.8, 0.9, 1.3, 1.2, 1.1],
    "airport_transfer": [0.8, 0.7, 0.9, 0.8, 0.9, 0.8, 1.0, 0.9, 1.6],
    "bike_rental":     [1.2, 0.8, 1.1, 0.7, 1.3, 0.8, 1.2, 0.7, 0.2],
    "kids_welcome_kit": [0.1, 0.1, 2.2, 1.9, 0.1, 0.1, 0.3, 0.2, 0.1],
    "pet_package":     [1.0, 1.0, 1.1, 1.0, 1.2, 1.1, 0.9, 0.9, 0.4],
}
AFFINITY = {perk: dict(zip(ALL_SEGMENTS, row)) for perk, row in AFFINITY_TABLE.items()}
PERKS = list(AFFINITY_TABLE)

# How much a matching checklist answer / occasion / past purchase lifts acceptance.
SIGNAL_LIFT = {
    "spa_60": 2.0, "upgrade": 2.2, "dinner_for_two": 1.8, "late_checkout": 1.5, "early_checkin": 1.5,
    "wifi_premium": 2.2, "bottle_of_wine": 1.8, "couples_massage": 2.2, "breakfast_for_two": 1.7,
    "celebration_package": 2.4, "parking": 1.6, "airport_transfer": 1.5, "bike_rental": 2.0,
    "kids_welcome_kit": 1.6, "pet_package": 1.8,
}
# Last-minute bookers take convenience perks more, big-ticket perks less.
SHORT_LEAD = {"late_checkout": 1.3, "early_checkin": 1.4, "parking": 1.3, "airport_transfer": 1.2,
              "spa_60": 0.8, "couples_massage": 0.7, "dinner_for_two": 0.85, "celebration_package": 0.8}
# Non-refundable (price-sensitive) guests decline pricier perks more often.
BUDGET = {"spa_60": 0.55, "couples_massage": 0.45, "dinner_for_two": 0.65, "upgrade": 0.7,
          "celebration_package": 0.7, "airport_transfer": 0.6, "bottle_of_wine": 0.85,
          "breakfast_for_two": 0.9, "wifi_premium": 1.0, "late_checkout": 0.95, "early_checkin": 0.95,
          "parking": 1.0, "bike_rental": 0.9, "kids_welcome_kit": 0.9, "pet_package": 0.9}


def true_rate(segment: str, perk: str, signal: bool, short_lead: bool, budget: bool) -> float:
    rate = BASE_RATE * AFFINITY[perk][segment]
    if signal:
        rate *= SIGNAL_LIFT[perk]
    if short_lead:
        rate *= SHORT_LEAD.get(perk, 1.0)
    if budget:
        rate *= BUDGET[perk]
    return max(0.005, min(0.85, rate))


def main():
    rng = random.Random(7)
    rows = []
    for perk in PERKS:
        for segment in ALL_SEGMENTS:
            for signal in (False, True):
                for lead in ("long", "short"):
                    for budget in (False, True):
                        rate = true_rate(segment, perk, signal, lead == "short", budget) * rng.uniform(0.85, 1.15)
                        offered = rng.randint(25, 75)
                        rows.append({
                            "segment": segment,
                            "perk": perk,
                            "signal": signal,
                            "lead": lead,
                            "budget": budget,
                            "offered": offered,
                            "accepted": round(offered * min(rate, 0.9)),
                        })

    OUT_PATH.write_text(json.dumps(rows, indent=1))
    total_o = sum(r["offered"] for r in rows)
    total_a = sum(r["accepted"] for r in rows)
    print(f"Wrote {len(rows)} pooled acceptance history rows to {OUT_PATH} "
          f"({total_o} offers, {total_a} accepted, {total_a / total_o:.1%})")


if __name__ == "__main__":
    main()

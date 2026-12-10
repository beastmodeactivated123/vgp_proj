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

from app.guest_sim import PERKS, true_rate  # noqa: E402  (the made-up guest behaviour)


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

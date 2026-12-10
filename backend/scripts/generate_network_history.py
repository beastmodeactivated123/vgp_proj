"""Builds the made-up 12-week pilot history and the learning curve for the
team-only Network page (R-PRIV-04, R-OPS-07).

1. Pilot history (data/network/pilot_history.json): every offer in the pooled
   acceptance history is dealt to the week and hotel it came from. Volume
   grows week by week as the hotels warm up, and each hotel contributes in
   proportion to its bookings. Summed over weeks and hotels it equals the
   pooled history exactly, so the week-12 model is the live model.
   Hotels appear by letter only, and rows are aggregate counts (R-PRIV-02).
2. Learning curve (data/network/learning_curve.json): after each week the
   model retrains on everything learned so far. Its picks for this week's
   bookings at all five hotels are scored against the simulated guest
   behaviour (app/guest_sim.py), which the model never reads.
3. Network vs. alone: each hotel's picks from a model trained on its own
   offers only, against the network model trained on everyone's.

Seeded, so the output is stable. Run: python backend/scripts/generate_network_history.py
"""
from __future__ import annotations

import bisect
import json
import random
import sys
import warnings
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.likelihood import LikelihoodModel, load_pooled_rows  # noqa: E402
from app.network import NETWORK_DIR, _hotel_cases, evaluate_model, hotel_ids, hotel_letter  # noqa: E402

warnings.filterwarnings("ignore")

WEEKS = 12
CELL_KEYS = ("segment", "perk", "signal", "lead", "budget")


def deal_pooled_history(rng: random.Random) -> list[dict]:
    hotels = [hotel_letter(h) for h in hotel_ids()]
    bookings = [len(_hotel_cases(h)[1]) for h in hotel_ids()]
    # Week w carries weight w: the network grows as hotels warm up.
    bins, weights = [], []
    for week in range(1, WEEKS + 1):
        for hotel, n in zip(hotels, bookings):
            bins.append((week, hotel))
            weights.append(week * n)
    cumulative, total = [], 0
    for w in weights:
        total += w
        cumulative.append(total)

    dealt: dict = defaultdict(lambda: [0, 0])
    for cell in load_pooled_rows():
        outcomes = [1] * cell["accepted"] + [0] * (cell["offered"] - cell["accepted"])
        rng.shuffle(outcomes)
        key = tuple(cell[k] for k in CELL_KEYS)
        for accepted in outcomes:
            week, hotel = bins[bisect.bisect_right(cumulative, rng.random() * total)]
            d = dealt[(week, hotel, key)]
            d[0] += 1
            d[1] += accepted
    rows = []
    for (week, hotel, key), (offered, accepted) in sorted(dealt.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        rows.append({"week": week, "hotel": hotel, **dict(zip(CELL_KEYS, key)),
                     "offered": offered, "accepted": accepted})
    return rows


def to_cells(rows: list[dict]) -> list[dict]:
    """Drop week and hotel: the model only ever trains on anonymized cells."""
    cells: dict = {}
    for r in rows:
        key = tuple(r[k] for k in CELL_KEYS)
        c = cells.setdefault(key, {**dict(zip(CELL_KEYS, key)), "offered": 0, "accepted": 0})
        c["offered"] += r["offered"]
        c["accepted"] += r["accepted"]
    return list(cells.values())


def main():
    rng = random.Random(2026)
    history = deal_pooled_history(rng)
    pooled = load_pooled_rows()

    # The dealt history must add back up to the pooled history exactly.
    as_cells = {tuple(c[k] for k in CELL_KEYS): (c["offered"], c["accepted"]) for c in to_cells(history)}
    for c in pooled:
        assert as_cells[tuple(c[k] for k in CELL_KEYS)] == (c["offered"], c["accepted"])

    hotels = [hotel_letter(h) for h in hotel_ids()]
    weeks = []
    for week in range(1, WEEKS + 1):
        so_far = [r for r in history if r["week"] <= week]
        this_week = [r for r in history if r["week"] == week]
        evaluation = evaluate_model(LikelihoodModel(rows=to_cells(so_far)))
        contributed = {h: sum(r["offered"] for r in this_week if r["hotel"] == h) for h in hotels}
        weeks.append({
            "week": week,
            "offers_this_week": sum(r["offered"] for r in this_week),
            "accepted_this_week": sum(r["accepted"] for r in this_week),
            "offers_learned_from": sum(r["offered"] for r in so_far),
            "contributed_by_hotel": contributed,
            **evaluation,
        })
        o = evaluation["overall"]
        print(f"week {week:2d}: learned from {weeks[-1]['offers_learned_from']:6d} offers, "
              f"error {o['prediction_error_pp']:5.2f} pp, profit/booking ${o['profit_per_booking']:.2f}, "
              f"best pick {o['best_pick_share']:.0%}")

    network_model = LikelihoodModel(rows=pooled)
    vs_alone = []
    for hotel_id in hotel_ids():
        h = hotel_letter(hotel_id)
        own = to_cells([r for r in history if r["hotel"] == h])
        alone = evaluate_model(LikelihoodModel(rows=own), [hotel_id])["overall"]
        network = evaluate_model(network_model, [hotel_id])["overall"]
        vs_alone.append({"hotel": h, "own_offers": sum(c["offered"] for c in own),
                         "network_offers": sum(c["offered"] for c in pooled), "alone": alone, "network": network})
        print(f"hotel {h}: alone ${alone['profit_per_booking']:.2f} ({alone['prediction_error_pp']:.2f} pp) "
              f"vs network ${network['profit_per_booking']:.2f} ({network['prediction_error_pp']:.2f} pp)")

    NETWORK_DIR.mkdir(parents=True, exist_ok=True)
    (NETWORK_DIR / "pilot_history.json").write_text(json.dumps(history))
    (NETWORK_DIR / "learning_curve.json").write_text(json.dumps({
        "hotels": hotels,
        "pooled_offers": sum(c["offered"] for c in pooled),
        "weeks": weeks,
        "network_vs_alone": vs_alone,
        "scored_against": "simulated guest behaviour (app/guest_sim.py); the model never reads it",
    }, indent=1))
    print(f"Wrote {len(history)} pilot history rows and the learning curve to {NETWORK_DIR}")


if __name__ == "__main__":
    main()

"""The network: how the likelihood model learns from every hotel over time.

Team-only (R-PRIV-04). Nothing here is served inside a hotel workspace.

- Live learning (R-OPS-07): every guest answer in the demo (accepted or
  declined) is stored as an anonymized cell -- segment, perk, signal, lead,
  budget, accepted -- never a name, email, note or booking ID. The model
  retrains only between weekly runs, so a run never changes model midway.
  Retraining changes only likelihoods; availability, minimum prices and
  profit stay fixed rules (R-OPS-01, R-OPS-02, R-OPS-04).
- Learning curve: data/network/learning_curve.json, built by
  scripts/generate_network_history.py from the 12 made-up pilot weeks.
- Scoring: picks are scored against the simulated guest behaviour
  (guest_sim.py), which the model never reads. Made-up data shows the
  system learns; only a real pilot can show real guests accept more (B8).
"""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from .eligibility import eligible_perks_for_booking
from .guest_sim import true_acceptance
from .intake import build_guest_profile
from .perk_fit import has_signal, is_budget, is_short_lead
from .profit_choice import SOURCE_SEGMENT_DEFAULT, choose_perk, is_low_information

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
NETWORK_DIR = DATA_DIR / "network"
LEARNING_CURVE_PATH = NETWORK_DIR / "learning_curve.json"
HOTELS_DIR = DATA_DIR / "hotels"

_lock = threading.RLock()


# ---------------------------------------------------------------------------
# Hotels are shown by letter only on the team page (R-PRIV-04).
# ---------------------------------------------------------------------------

def hotel_ids() -> list[str]:
    return sorted(p.name for p in HOTELS_DIR.iterdir() if (p / "config.json").exists())


def hotel_letter(hotel_id: str) -> str:
    ids = hotel_ids()
    return chr(ord("A") + ids.index(hotel_id)) if hotel_id in ids else "?"


# ---------------------------------------------------------------------------
# Live outcomes and model versions (kept with the demo state, so a server
# restart starts the live part fresh, like the rest of the demo).
# ---------------------------------------------------------------------------

def _state_dir() -> Path:
    from . import state  # late import: state imports this module
    return state.STATE_DIR


def _outcomes_path() -> Path:
    return _state_dir() / "network_outcomes.json"


def _model_path() -> Path:
    return _state_dir() / "network_model.json"


def load_live_outcomes() -> list[dict]:
    path = _outcomes_path()
    return json.loads(path.read_text()) if path.exists() else []


def record_live_outcome(hotel_id: str, profile: dict, perk: str, accepted: bool) -> None:
    """One guest answer, stored as an anonymized cell (R-PRIV-01, R-PRIV-02).
    The hotel letter is kept for the team page's counts only; training drops it."""
    cell = {
        "hotel": hotel_letter(hotel_id),
        "segment": profile["segment"],
        "perk": perk,
        "signal": has_signal(profile, perk),
        "lead": "short" if is_short_lead(profile) else "long",
        "budget": is_budget(profile),
        "accepted": bool(accepted),
    }
    with _lock:
        outcomes = load_live_outcomes()
        outcomes.append(cell)
        _outcomes_path().write_text(json.dumps(outcomes))


def model_info() -> dict:
    path = _model_path()
    if path.exists():
        return json.loads(path.read_text())
    return {"version": 0, "live_included": 0, "trained_at": None, "history": []}


def current_live_included() -> int:
    return model_info()["live_included"]


def live_training_cells(live_included: int) -> list[dict]:
    """The first `live_included` live outcomes as pooled cells, hotel dropped."""
    cells: dict = {}
    for o in load_live_outcomes()[:live_included]:
        key = (o["segment"], o["perk"], o["signal"], o["lead"], o["budget"])
        c = cells.setdefault(key, {"segment": key[0], "perk": key[1], "signal": key[2], "lead": key[3],
                                   "budget": key[4], "offered": 0, "accepted": 0})
        c["offered"] += 1
        c["accepted"] += int(o["accepted"])
    return list(cells.values())


def retrain(force: bool = False) -> dict:
    """Retrain on the pooled history plus every live outcome so far (R-OPS-07).
    Called at the start of each weekly run, or from the team page."""
    from .likelihood import get_model

    with _lock:
        info = model_info()
        total = len(load_live_outcomes())
        if total == info["live_included"] and not force:
            return info
        model = get_model(total)
        evaluation = evaluate_model(model)
        info = {
            "version": info["version"] + 1,
            "live_included": total,
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "evaluation": {**evaluation["overall"], "by_hotel": evaluation["by_hotel"]},
            "history": info.get("history", []) + [{
                "version": info["version"] + 1,
                "live_included": total,
                "trained_at": datetime.now(timezone.utc).isoformat(),
                **{k: evaluation["overall"][k] for k in ("prediction_error_pp", "profit_per_booking", "accept_rate")},
            }],
        }
        _model_path().write_text(json.dumps(info))
        return info


def retrain_if_new() -> dict:
    return retrain(force=False)


# ---------------------------------------------------------------------------
# Scoring a model's picks against the simulated guest behaviour
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _hotel_cases(hotel_id: str) -> tuple:
    """Each reachable booking's profile and eligible perks this week. These
    don't depend on the model, so they are built once per hotel."""
    config = json.loads((HOTELS_DIR / hotel_id / "config.json").read_text())
    bookings = json.loads((HOTELS_DIR / hotel_id / "bookings.json").read_text())
    availability = json.loads((HOTELS_DIR / hotel_id / "availability.json").read_text())
    cases = []
    for raw in bookings:
        profile = build_guest_profile(raw, config)
        if not profile["email_reachable"]:
            continue
        elig = eligible_perks_for_booking(profile, config, availability)
        cases.append((profile, elig["eligible"], elig["removed"]))
    return config, cases


def _margin(entry: dict) -> float:
    return entry["price"] - entry["cost"]


def _empty_tally() -> dict:
    return defaultdict(float)


def _summarize(t: dict) -> dict:
    n = t["bookings"] or 1
    return {
        "bookings": int(t["bookings"]),
        "accept_rate": round(t["accept"] / n, 4),
        "profit_per_booking": round(t["profit"] / n, 2),
        "baseline_accept_rate": round(t["base_accept"] / n, 4),
        "baseline_profit_per_booking": round(t["base_profit"] / n, 2),
        "best_profit_per_booking": round(t["best_profit"] / n, 2),
        "prediction_error_pp": round(100 * t["err"] / (t["err_n"] or 1), 2),
        "best_pick_share": round(t["best_match"] / (t["personal"] or 1), 4),
    }


def evaluate_model(model, hotels: list[str] | None = None) -> dict:
    """Expected results of the model's picks, per booking, scored by how the
    simulated guests really behave. Also scores the hotel's usual email (the
    segment's one perk for everyone) and the best possible pick, as anchors."""
    tallies: dict = {}
    for hotel_id in hotels or hotel_ids():
        config, cases = _hotel_cases(hotel_id)
        threshold = config["thresholds"]["reasonable_chance_threshold"]
        t = tallies.setdefault(hotel_letter(hotel_id), _empty_tally())
        for profile, eligible, removed in cases:
            t["bookings"] += 1
            perk_ids = [p["perk"] for p in eligible]
            likelihoods = model.predict(profile["segment"], perk_ids, _context(profile, perk_ids)) if perk_ids else {}
            decision = choose_perk(profile, eligible, removed, likelihoods, config)
            by_id = {p["perk"]: p for p in eligible}
            truth = {pid: true_acceptance(profile, pid) for pid in perk_ids}

            chosen = decision.get("perk")
            if chosen:
                t["accept"] += truth[chosen]
                t["profit"] += truth[chosen] * _margin(by_id[chosen])

            default = config["segment_defaults"].get(profile["segment"])
            if default in by_id:
                t["base_accept"] += truth[default]
                t["base_profit"] += truth[default] * _margin(by_id[default])

            if is_low_information(profile):
                best = default if default in by_id else None
            else:
                options = [pid for pid in perk_ids if truth[pid] >= threshold]
                best = max(options, key=lambda pid: truth[pid] * _margin(by_id[pid])) if options else None
                t["personal"] += 1
                t["best_match"] += int(chosen == best)
                for pid in perk_ids:
                    t["err"] += abs(likelihoods[pid] - truth[pid])
                    t["err_n"] += 1
            if best:
                t["best_profit"] += truth[best] * _margin(by_id[best])

    overall = _empty_tally()
    for t in tallies.values():
        for k, v in t.items():
            overall[k] += v
    return {"overall": _summarize(overall), "by_hotel": {h: _summarize(t) for h, t in sorted(tallies.items())}}


def _context(profile: dict, perk_ids: list[str]) -> dict:
    from .likelihood import context_for
    return context_for(profile, perk_ids)


# ---------------------------------------------------------------------------
# The team page
# ---------------------------------------------------------------------------

def load_learning_curve() -> dict:
    return json.loads(LEARNING_CURVE_PATH.read_text())


def network_overview() -> dict:
    """Everything the team-only Network page shows. Aggregates only: hotel
    letters, counts and rates -- no names, booking IDs, emails or notes
    (R-PRIV-02, R-PRIV-04)."""
    curve = load_learning_curve()
    info = model_info()
    outcomes = load_live_outcomes()

    live_by_hotel: dict = {h: {"answers": 0, "yes": 0} for h in curve["hotels"]}
    for o in outcomes:
        h = live_by_hotel.setdefault(o["hotel"], {"answers": 0, "yes": 0})
        h["answers"] += 1
        h["yes"] += int(o["accepted"])

    current = info.get("evaluation") or curve["weeks"][-1]["overall"]
    return {
        "hotels": curve["hotels"],
        "pilot_weeks": curve["weeks"],
        "network_vs_alone": curve["network_vs_alone"],
        "pooled_offers": curve["pooled_offers"],
        "live": {
            "answers": len(outcomes),
            "yes": sum(o["accepted"] for o in outcomes),
            "not_yet_learned": len(outcomes) - info["live_included"],
            "by_hotel": live_by_hotel,
        },
        "model": {
            "version": info["version"],
            "live_included": info["live_included"],
            "trained_at": info["trained_at"],
            "history": info.get("history", []),
            "current": current,
        },
        "note": "Scored against simulated guest behaviour (made-up data). It shows the system learning; "
                "only a real pilot can show real guests accept more.",
    }

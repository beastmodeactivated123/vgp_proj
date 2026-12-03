"""Module 4: Likelihood model (B4a step 6).

Predicts how likely a guest is to accept each eligible perk. Trained only on
pooled, anonymized acceptance history -- aggregate counts by segment x perk x
three coarse context fields (signal, lead, budget) -- never on individual
guest records, and nothing hotel- or guest-identifying ever enters training
(R-PRIV-02).

Features (all one-hot, all per perk):
  - segment|perk   -- which perks each kind of party/stay takes
  - perk|signal    -- the guest's checklist/occasion/past purchases point at it
  - perk|lead      -- booked within 7 days vs further out
  - perk|budget    -- non-refundable rate plan (price-sensitivity proxy)
Every feature comes from booking details, checklist answers or rule-made tags
(R-ETH-04, R-PRIV-01) -- see perk_fit.py.

This is the one place in the pipeline where a trained model, not a fixed
rule, produces the number. Everything downstream (module 5's profit math,
module 3's availability) stays rule-based regardless of what this model
outputs.
"""
from __future__ import annotations

import json
import warnings
from functools import lru_cache
from pathlib import Path

from scipy.optimize import OptimizeWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import OneHotEncoder

from .perk_fit import has_signal, is_budget, is_short_lead

# scikit-learn 1.6's lbfgs solver passes an "iprint" option that newer scipy
# versions no longer recognize. Cosmetic only (the fit still converges
# correctly) -- a known version-mismatch artifact, not a modeling problem.
warnings.filterwarnings("ignore", category=OptimizeWarning, message="Unknown solver options")

POOLED_HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "pooled_acceptance_history.json"


def _features(segment: str, perk: str, signal: bool, short_lead: bool, budget: bool) -> list[str]:
    return [
        f"{segment}|{perk}",
        f"{perk}|signal={int(signal)}",
        f"{perk}|lead={'short' if short_lead else 'long'}",
        f"{perk}|budget={int(budget)}",
    ]


class LikelihoodModel:
    def __init__(self, pooled_history_path: Path):
        rows = json.loads(pooled_history_path.read_text())

        samples, labels, weights = [], [], []
        for row in rows:
            feats = _features(row["segment"], row["perk"], row.get("signal", False),
                              row.get("lead") == "short", row.get("budget", False))
            accepted = row["accepted"]
            declined = row["offered"] - accepted
            if accepted:
                samples.append(feats); labels.append(1); weights.append(accepted)
            if declined:
                samples.append(feats); labels.append(0); weights.append(declined)

        self.encoder = OneHotEncoder(handle_unknown="ignore")
        X = self.encoder.fit_transform(samples)
        self.classifier = LogisticRegression(max_iter=500)
        self.classifier.fit(X, labels, sample_weight=weights)

    def predict(self, segment: str, perk_ids: list[str], context: dict | None = None) -> dict[str, float]:
        """`context` = {"signal": {perk: bool}, "short_lead": bool, "budget": bool}.
        Without it, predicts for a neutral guest (no signal, booked well ahead,
        flexible rate)."""
        if not perk_ids:
            return {}
        context = context or {}
        signals = context.get("signal", {})
        rows = [_features(segment, perk_id, signals.get(perk_id, False),
                          context.get("short_lead", False), context.get("budget", False))
                for perk_id in perk_ids]
        X = self.encoder.transform(rows)
        probabilities = self.classifier.predict_proba(X)[:, 1]
        return {perk_id: round(float(p), 4) for perk_id, p in zip(perk_ids, probabilities)}


@lru_cache(maxsize=1)
def get_model() -> LikelihoodModel:
    """Trains once per process (R-PERF-01: the weekly run must stay fast)."""
    return LikelihoodModel(POOLED_HISTORY_PATH)


def context_for(profile: dict, perk_ids: list[str]) -> dict:
    return {
        "signal": {p: has_signal(profile, p) for p in perk_ids},
        "short_lead": is_short_lead(profile),
        "budget": is_budget(profile),
    }


def predict_likelihoods_for_booking(profile: dict, eligible: list[dict]) -> dict[str, float]:
    perk_ids = [p["perk"] for p in eligible]
    return get_model().predict(profile["segment"], perk_ids, context_for(profile, perk_ids))

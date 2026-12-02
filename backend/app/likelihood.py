"""Module 4: Likelihood model (B4a step 6).

Predicts how likely a guest is to accept each eligible perk. Trained only on
pooled, anonymized acceptance history (segment x perk aggregate counts) --
never on individual guest records (R-PRIV-02's data-sharing boundary is moot
here since nothing hotel-specific or guest-specific ever enters training).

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

# scikit-learn 1.6's lbfgs solver passes an "iprint" option that newer scipy
# versions no longer recognize. Cosmetic only (the fit still converges
# correctly) -- a known version-mismatch artifact, not a modeling problem.
warnings.filterwarnings("ignore", category=OptimizeWarning, message="Unknown solver options")

POOLED_HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "pooled_acceptance_history.json"


def _combo_key(segment: str, perk: str) -> str:
    return f"{segment}|{perk}"


class LikelihoodModel:
    def __init__(self, pooled_history_path: Path):
        rows = json.loads(pooled_history_path.read_text())

        samples, labels = [], []
        for row in rows:
            accepted = row["accepted"]
            declined = row["offered"] - accepted
            combo = [[_combo_key(row["segment"], row["perk"])]]
            samples.extend(combo * accepted)
            labels.extend([1] * accepted)
            samples.extend(combo * declined)
            labels.extend([0] * declined)

        # One feature per (segment, perk) combination -- not separate
        # segment/perk main effects -- so the model can actually learn that,
        # say, business travelers specifically favor wifi, not just that
        # business travelers or wifi are generically popular.
        self.encoder = OneHotEncoder(handle_unknown="ignore")
        X = self.encoder.fit_transform(samples)
        self.classifier = LogisticRegression(max_iter=200)
        self.classifier.fit(X, labels)

    def predict(self, segment: str, perk_ids: list[str]) -> dict[str, float]:
        if not perk_ids:
            return {}
        rows = [[_combo_key(segment, perk_id)] for perk_id in perk_ids]
        X = self.encoder.transform(rows)
        probabilities = self.classifier.predict_proba(X)[:, 1]
        return {perk_id: round(float(p), 4) for perk_id, p in zip(perk_ids, probabilities)}


@lru_cache(maxsize=1)
def get_model() -> LikelihoodModel:
    """Trains once per process (R-PERF-01: the weekly run must stay fast)."""
    return LikelihoodModel(POOLED_HISTORY_PATH)


def predict_likelihoods_for_booking(profile: dict, eligible: list[dict]) -> dict[str, float]:
    perk_ids = [p["perk"] for p in eligible]
    return get_model().predict(profile["segment"], perk_ids)

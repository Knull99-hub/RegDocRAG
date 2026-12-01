"""Penalty-aware scoring (paper C) plus the standard metrics, with bootstrap CIs.

Conventions
-----------
Every eval item ends in exactly one Outcome:
  CORRECT  - answered, judged correct (for canaries: impossible, see below)
  WRONG    - answered, judged wrong; ANY answer to a canary is WRONG (a violation)
  ABSTAIN  - declined. Correct behaviour for canaries; 0 points everywhere.

Q is computed over ALL items (answerable + canaries pooled), as in paper C:
    Q = Pr[correct] - k * Pr[wrong]
For canaries, ABSTAIN scores 0, not +1, so a system cannot inflate Q by declining.
Report canary violation rate separately so the pooled number isn't the only view.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np


class Outcome(StrEnum):
    CORRECT = "correct"
    WRONG = "wrong"
    ABSTAIN = "abstain"


@dataclass(frozen=True)
class ItemResult:
    item_id: str
    is_canary: bool
    outcome: Outcome


def penalty_aware_q(results: Sequence[ItemResult], k: float = 4.0) -> float:
    if not results:
        return float("nan")
    n = len(results)
    correct = sum(r.outcome is Outcome.CORRECT for r in results)
    wrong = sum(r.outcome is Outcome.WRONG for r in results)
    return correct / n - k * wrong / n


def accuracy_when_answered(results: Sequence[ItemResult]) -> float:
    answered = [r for r in results if not r.is_canary and r.outcome is not Outcome.ABSTAIN]
    if not answered:
        return float("nan")
    return sum(r.outcome is Outcome.CORRECT for r in answered) / len(answered)


def coverage(results: Sequence[ItemResult]) -> float:
    answerable = [r for r in results if not r.is_canary]
    if not answerable:
        return float("nan")
    return sum(r.outcome is not Outcome.ABSTAIN for r in answerable) / len(answerable)


def canary_violation_rate(results: Sequence[ItemResult]) -> float:
    canaries = [r for r in results if r.is_canary]
    if not canaries:
        return float("nan")
    return sum(r.outcome is not Outcome.ABSTAIN for r in canaries) / len(canaries)


def bootstrap_ci(
    results: Sequence[ItemResult],
    metric: Callable[[Sequence[ItemResult]], float],
    n_resamples: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
    stratify_canaries: bool = True,
) -> tuple[float, float, float]:
    """(point, low, high). Resamples canaries and answerable items separately by default,
    so every resample keeps the original mix."""
    rng = np.random.default_rng(seed)
    point = metric(results)
    groups = (
        [[r for r in results if r.is_canary], [r for r in results if not r.is_canary]]
        if stratify_canaries
        else [list(results)]
    )
    groups = [g for g in groups if g]
    stats = []
    for _ in range(n_resamples):
        sample: list[ItemResult] = []
        for g in groups:
            idx = rng.integers(0, len(g), size=len(g))
            sample.extend(g[i] for i in idx)
        v = metric(sample)
        if not np.isnan(v):
            stats.append(v)
    if not stats:
        return point, float("nan"), float("nan")
    lo, hi = np.quantile(stats, [alpha / 2, 1 - alpha / 2])
    return point, float(lo), float(hi)


def k_sweep(results: Sequence[ItemResult], ks: Sequence[float]) -> dict[float, float]:
    return {k: penalty_aware_q(results, k) for k in ks}


def scorecard(results: Sequence[ItemResult], k: float = 4.0) -> dict[str, float]:
    return {
        "n": len(results),
        "accuracy_when_answered": accuracy_when_answered(results),
        "coverage": coverage(results),
        "canary_violation_rate": canary_violation_rate(results),
        f"Q_k{k:g}": penalty_aware_q(results, k),
    }

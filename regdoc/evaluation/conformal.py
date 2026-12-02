"""Conformal risk control (CRC) for the abstention threshold (decision D-005).

Policy: answer iff confidence score s >= lambda, otherwise abstain. The score is whatever
the guard exposes (top retrieval score, self-check support score, ...); higher = more
confident.

Loss on a calibration canary i:  L_i(lambda) = 1[s_i >= lambda]  (answered a canary).
This is non-increasing in lambda and bounded by B = 1, so CRC (Angelopoulos et al., 2022,
"Conformal Risk Control") gives

    lambda_hat = inf{ lambda : (n * R_hat(lambda) + B) / (n + 1) <= alpha }
    =>  E[ violation rate on a new canary ] <= alpha

What the guarantee does NOT cover, and must be reported alongside it:
- It is marginal, in expectation over the calibration draw, not per question.
- It assumes new canaries are exchangeable with the calibration canaries. If we calibrate
  on a mix of tiers and deploy against mostly in-domain near-misses, the bound can fail.
  Report the realised violation rate per tier on the test split.
- It bounds canary violations only. The price is coverage on answerable questions, which
  is reported next to it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CRCResult:
    threshold: float          # lambda_hat; math.inf means "always abstain"
    alpha: float
    n_calibration: int
    calibration_violation_rate: float
    min_feasible_alpha: float  # 1 / (n + 1): smallest alpha this n can certify


def crc_threshold(canary_scores: Sequence[float], alpha: float) -> CRCResult:
    """Smallest threshold whose CRC-adjusted canary violation risk is <= alpha."""
    s = np.asarray(canary_scores, dtype=float)
    n = len(s)
    if n == 0:
        raise ValueError("Need at least one calibration canary")
    min_alpha = 1.0 / (n + 1)
    candidates = np.append(np.unique(s), np.inf)  # ascending; inf = abstain on everything
    for lam in candidates:
        violations = int(np.sum(s >= lam))
        if (violations + 1.0) / (n + 1) <= alpha:
            return CRCResult(float(lam), alpha, n, violations / n, min_alpha)
    # Only reachable when alpha < 1/(n+1): even "always abstain" can't be certified.
    raise ValueError(f"alpha={alpha} is below 1/(n+1)={min_alpha:.3f}; need more calibration canaries")


def coverage_at(answerable_scores: Sequence[float], threshold: float) -> float:
    """Share of answerable questions the system would still attempt at this threshold."""
    s = np.asarray(answerable_scores, dtype=float)
    return float(np.mean(s >= threshold)) if len(s) else float("nan")

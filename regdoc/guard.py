"""Abstention guards (RQ2, RQ3 / E1).

- none            : always answer (unless the model itself sets abstain=true)
- score_threshold : abstain if top_cosine(hits) < threshold, tuned on dev to maximise Q.
                    Uses the local query-chunk cosine, never the engine score: hybrid (RRF)
                    scores are rank-based and rank an off-topic question above in-domain ones (D-008)
- abstain_prompt  : system prompt tells the model to set abstain=true if chunks don't support an answer
- self_check      : second LLM call scores how well each claim is supported; abstain if any isn't
- conformal       : abstain if the confidence score < CRC threshold calibrated on dev canaries
                    (regdoc.evaluation.conformal, D-005), giving E[violation rate] <= alpha
"""

from __future__ import annotations

ABSTAIN_MESSAGE = "I can't answer that from the FCA texts I have."


def should_abstain_pre(hits, strategy: str, threshold: float | None) -> bool:
    raise NotImplementedError("Phase 3")

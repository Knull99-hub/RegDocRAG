"""Abstention guards (RQ2 / E1).

- none            : always answer
- score_threshold : abstain if top hit score < threshold (tuned on dev only)
- abstain_prompt  : system prompt tells the model to output ABSTAIN if chunks don't support an answer
- self_check      : second LLM call verifies each claim is supported by a cited chunk; abstain if not
"""

from __future__ import annotations

ABSTAIN_MESSAGE = "I can't answer that from the FCA texts I have."


def should_abstain_pre(hits, strategy: str, threshold: float | None) -> bool:
    raise NotImplementedError("Phase 3")

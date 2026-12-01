"""LLM-as-a-judge (pointwise and pairwise) with repeated trials (paper D / E2).

Phase 2 (pointwise, used by E1) and Phase 4 (pairwise + reliability audit).
- Pointwise: given question, reference answer, expected refs and system answer ->
  {verdict: correct|wrong|abstain, rationale}. Majority vote over N trials.
- Pairwise: answers in slots A/B, run both orders to measure position bias.
- Log every raw judge response to results/runs/<run_id>/judge.jsonl for the audit.
"""

from __future__ import annotations


def judge_pointwise(question, reference_answer, expected_refs, answer, trials: int = 5):
    raise NotImplementedError("Phase 2")


def judge_pairwise(question, answer_a, answer_b, trials: int = 20):
    raise NotImplementedError("Phase 4")

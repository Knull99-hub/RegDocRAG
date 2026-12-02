# D-005: Conformal abstention, structured output, cost-derived k, pre-registered hypotheses
Date: 2026-12-02 · Status: accepted

## Context
A review of the objectives found the project read as three paper reproductions side by side, without one central claim. Three further weaknesses:
- The abstention threshold was "tuned", with no statement of what it guarantees.
- The LLM judge decided whether an answer was an abstention, which adds judge noise exactly where the headline metric lives.
- k = 4 was taken from paper C without a reason for this domain.

## Decision
1. **Central claim.** Guardrails that look good on out-of-domain canaries miss in-domain near-misses. A conformally calibrated threshold gives a stated bound on canary violations, at a measured cost in coverage, and we show where the bound breaks.
2. **Conformal risk control (CRC) guard.** The threshold is set on dev canaries so that E[violation rate] ≤ α (default α = 0.10); see `regdoc/evaluation/conformal.py` (tested, including a simulation showing the bound holds on exchangeable data). We report its limits openly: the guarantee is marginal, assumes exchangeability with the calibration canaries, and covers violations only (coverage is the price). The test split checks the bound per tier.
3. **Structured output.** The generator returns `{abstain, answer, citations}`. Abstention is read from that field, so canaries are scored without a judge. The judge grades correctness only. A hedged answer with `abstain=false` counts as answered. A side measurement in E3 checks how often a judge would have mislabelled abstentions.
4. **k from a cost model.** k = (rework + risk cost of a wrong answer) / (time saved by a correct one). Three named scenarios in config: internal triage (k=1), compliance desk (k=4, the headline), customer-facing (k=9). Results say which config wins in which scenario.
5. **Hypotheses written in advance.** `docs/hypotheses.md` is drafted now and frozen when the eval set is tagged `eval-v1` (P2.7), before any guard tuning. Config comparisons use paired exact McNemar tests on the same items (`mcnemar_exact`, tested).

## Scope cuts to make room
- Judge audit (now E3): 10 trials per item instead of 20; judges are `gpt-4o-mini`, `gpt-4o` and 1 cross-provider model. About 2.7k calls instead of 5.4k.
- Retrieval ablations (now E4): retrieval-only metrics for all variants; end-to-end Q only for the top 2.
- Proposals considered but **not adopted** for now: a two-tier synthetic eval set, a cost–quality Pareto front across generator models, showing the closest provisions on refusal. Revisit in Phase 7 if time allows.

## Consequences
- Experiments renumbered: E1 guards × canary tiers, E2 conformal calibration, E3 judge audit, E4 retrieval ablations, E5 held-out test + deployment.
- RQs rewritten (README §3); config gains `guard.conformal_*`, `generation.structured_output`, `evaluation.cost_scenarios`.

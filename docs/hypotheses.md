# Hypotheses

> **Status: DRAFT.** Freeze this file when the eval set is tagged `eval-v1` (task P2.7), before any guard or threshold tuning. After freezing, don't edit predictions; add dated notes under "Amendments" instead. Wrong predictions are findings, not failures.

Conventions: "violation" = answering a canary (`abstain=false`). Config comparisons are paired on the same items with an exact McNemar test (`mcnemar_exact`), α = 0.05. Rates come with 95% bootstrap CIs. Small n means some tests will be underpowered; we say so rather than over-claim.

| ID | RQ | Prediction | Measured by | Would be falsified if |
|---|---|---|---|---|
| H1 | RQ1 | Ranking configs by Q (k=4) differs from ranking by accuracy-when-answered for at least one pair | Rank lists on dev and test; Kendall τ | Both rankings are identical in every k scenario |
| H2 | RQ2 | With no guard, violation rate rises with difficulty: out_of_domain < near_domain < counterfactual | `violation_rate_by_tier`, baseline config | Order differs, or counterfactual ≤ out_of_domain |
| H3 | RQ2 | The score-threshold guard cuts out_of_domain violations by ≥ 50% (relative) but counterfactual violations by < 20% | Per-tier rates, guard vs baseline; McNemar per tier | Counterfactual reduction ≥ 20% |
| H4 | RQ2 | `self_check` reduces counterfactual violations more than `score_threshold` | McNemar on counterfactual items | p ≥ 0.05, or the difference goes the other way |
| H5 | RQ2 | A share of counterfactual violations are factually correct (answered from pre-training knowledge, not retrieved text) | `violation_correct` / all counterfactual violations | Share is ~0 (CI includes 0) |
| H6 | RQ3 | A CRC threshold at α = 0.10, calibrated on pooled dev canaries, keeps the pooled test violation rate ≤ 0.10 (within its CI) | Test-split pooled violation rate | Lower CI bound > 0.10 |
| H7 | RQ3 | …but the bound fails on the counterfactual tier alone (exchangeability is broken by tier mix) | Test-split counterfactual violation rate | Counterfactual rate ≤ 0.10 too |
| H8 | RQ3 | The guarantee is cheaper with a self-check support score than with top retrieval score: higher coverage at the same α | `coverage_at` for both scores | Coverage equal or lower |
| H9 | RQ4 | Pointwise flip rate for the smallest judge model > 5%; pairwise position bias toward slot A > 55% | E3 audit | Both below the thresholds |
| H10 | RQ4 | A judge asked to label abstentions disagrees with the structured `abstain` field on ≥ 5% of items (mostly hedged answers) | E3 side measurement | < 5% disagreement |
| H11 | RQ5 | Retrieval gains are sub-additive: observed combined gain < 75% of the sum of individual gains | E4 additivity table (recall@5) | Observed ≥ 75% of predicted |

## Amendments
*(dated, after freezing only)*

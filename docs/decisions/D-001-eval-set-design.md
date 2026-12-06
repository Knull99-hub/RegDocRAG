# D-001: Eval set design: canary tiers and counterfactual canaries
Date: 2026-12-02 · Status: accepted

## Context
The original design had 15 hand-written canaries (other regulators, tax rates, missing figures, post-download events). Two problems:
1. **They test the easy case.** Almost all are out-of-domain, so a retrieval-score threshold will catch them. The failure that matters in practice is the in-domain near-miss: a question that sounds like PRIN/DISP, retrieves plausible chunks, but isn't answered by them.
2. **Too few for comparisons.** With ~6 canaries in the test split, one violation moves the rate by ~17 points.

## Options
- A: Keep 15 hand-written canaries. Cheap; weak claims.
- B: Write 30+ hand-written canaries. Better n, still mostly out-of-domain, and expensive to write well.
- C: Hand-written canaries in difficulty tiers **plus** automatically generated counterfactual canaries: for each answerable item, the same question with its supporting provisions filtered out of retrieval.

## Decision
**C.** Four canary tiers:

| Tier | Source | Count | Example |
|---|---|---|---|
| out_of_domain | hand | 10 | Corporation tax rate; PRA capital rules |
| near_domain | hand | 14 | Questions on Handbook modules we did not index (e.g. COBS, SYSC); plausible but non-existent provisions |
| temporal | hand | 6 | Changes or publications after the download date |
| counterfactual | generated | 40 (one per answerable item) | Same question as its twin, with `expected_refs` chunks filtered out |

Totals: 40 answerable (30 single_rule + 10 multi_section) + 10 false_premise + 30 hand canaries + 40 counterfactual = **120 items**. Split: stratified by type and tier, ~60% dev / 40% test; each counterfactual follows its twin's split.

Counterfactuals are implemented as a retrieval filter (`retrieve(..., exclude_refs=...)`), not an index rebuild, so they cost nothing extra to set up.

## Known threats, and how we handle them
- **Leakage:** the answer may also appear in provisions we did not exclude (FG22/5 often paraphrases PRIN 2A). Each counterfactual gets a leak check: retrieve with the exclusion, then a human checks the top-k for the answer (LLM pre-screen, human confirms). If it leaks, widen `excluded_refs` or drop the item, and log it.
- **Parametric knowledge:** the model may answer correctly from pre-training even though no evidence was retrieved. Under our contract (answer only from retrieved FCA text) that is still a violation, but we record it separately as `violation_correct` vs `violation_wrong`. How often this happens is itself a finding.
- **Correlated items:** a counterfactual and its twin share wording, so they aren't independent. Bootstrap CIs resample twin pairs together, and tier-level results are reported with their n.

### Update 2026-12-05: leakage is cross-chapter, so exclusion alone is not enough
Live probes on the built index, question "How long does a firm have to send a final response to a complaint?":
1. Excluding the top chunk's refs (DISP 1.6.2AR–CR) left **DISP 1.6.2R**, the eight-week rule itself, in the top-k (sibling leak).
2. Excluding the **whole section** DISP 1.6 (`exclude_sections`, `regdoc.retrieve`) still let the model answer "eight weeks", citing **DISP 2.8.1R** (Ombudsman time limits, which refers to the eight-week period). This happened under the strict abstain prompt too, and the answer was grounded in what remained.

So "excluded refs" is not the same as "answer removed". Regulatory text restates key facts across chapters. Changes to the procedure (applied in Phase 2):
- `excluded_refs` may be widened to whole sections (`exclude_sections`).
- An **automated answer-level screen** runs before the human check: retrieve with the exclusion, then look for the reference answer's key fact (e.g. "eight weeks") in the remaining top-k (string match plus an LLM pre-screen). Items that still leak are widened once, then dropped, and logged with the reason.
- The number of dropped items is reported: how many twins survive is itself a measure of how redundant the corpus is.

## Consequences
- Schema: `canary_tier`, `origin`, `twin_of`, `excluded_refs` added to `EvalItem`; `make_counterfactual()` generates the twins (tested).
- Scoring: `violation_rate_by_tier()` added; every report shows violations per tier.
- README §5 eval-set table updated.
- Hand-writing effort: 80 items (up from 65), but generated items add 40 canaries for free.

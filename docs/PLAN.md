# RegDoc RAG: Work Plan

The working plan for this project: what we build, in what order, how we know each step is done, and the rules that keep the results trustworthy. The README is the public pitch; this file is the plan we work from. Day-to-day ticking happens in the local `ROADMAP.md`.

**Timeline:** 4 weeks plus a write-up buffer, Phases 0–7.
**Budget:** £40 total for Azure OpenAI (set a matching budget alert in Azure). Every run over 50 LLM calls passes `regdoc.cost.check_budget`.

---

## Central claim (what all the work serves)

> Most RAG guardrails are tested on easy, out-of-domain questions. On a UK regulatory corpus we show that they miss in-domain near-miss questions, and that a **conformally calibrated abstention threshold** gives a stated bound on answered canaries, at a measured cost in coverage. We also show where that bound breaks.

Each experiment supports that claim:

| Exp | Role | RQ | Basis |
|---|---|---|---|
| **E1** | Guards × canary difficulty tiers: where do guards fail? | RQ1, RQ2 | Paper C + our counterfactual canaries |
| **E2** | Conformal calibration: can we *bound* the failure, and at what coverage cost? | RQ3 | Conformal risk control (Angelopoulos et al., 2022) |
| **E3** | Judge audit: can we trust the correctness scores? | RQ4 | Paper D |
| **E4** | Retrieval ablations: is retrieval as good as it can be before we blame the guard? | RQ5 | Paper G |
| **E5** | Held-out test (once) + deployment | all | — |

Decisions behind this structure: [D-001](decisions/D-001-eval-set-design.md) (eval set), [D-005](decisions/D-005-scope-and-scoring.md) (conformal, structured output, cost-derived k, hypotheses, scope cuts). Predictions: [hypotheses.md](hypotheses.md).

---

## Working rules (apply to every phase)

1. **Never tune on the test split.** Thresholds, prompts, top-k, chunking and the conformal calibration all use `dev` only. `test` is run once, in Phase 6. If we break this, we say so in the write-up.
2. **Hypotheses before results.** `docs/hypotheses.md` is frozen at P2.7. Later changes go under "Amendments" with a date. Unexpected results are reported, not explained away.
3. **Every number is traceable.** Each eval run writes `results/runs/<timestamp>_<name>/` containing the config snapshot, raw answers, raw judge outputs and the scorecard. Summary rows go to `results/tables/` (committed); raw runs stay local (git-ignored).
4. **Intervals and paired tests, not just points.** Rates come with 95% bootstrap CIs. Config comparisons use exact McNemar on the same items. Per-tier results always show their n.
5. **Abstention is a field, not an interpretation.** The generator returns `{abstain, answer, citations}`. Canary scoring never goes through the judge.
6. **Decisions get written down.** Any choice that changes results gets an entry in `docs/decisions/`.
7. **Determinism where possible.** temperature 0, fixed seeds, pinned deployment names and API version in the run config; model version strings logged with each run.
8. **Secrets only in `.env`** (local) or Key Vault (deployed). Never in YAML, notebooks or logs.
9. **Document text is untrusted.** Chunks go to the model inside delimiters with an instruction to ignore embedded instructions; one false-premise item is a prompt-injection test.
10. **Tests before experiments.** Metric code gets a test with a hand-computed example before it produces a reported number.

---

## Phase 0: Workspace and decisions (week 1, day 1)

- [x] Package layout, `pyproject.toml`, `requirements.txt`, `.venv`, `.env.example`, `.gitignore`, CI
- [x] Tested: penalty-aware scoring, bootstrap CIs, per-tier violation rates, exact McNemar, CRC threshold, FCA ref parser, eval schema with counterfactual twins, cost guard
- [x] D-001 eval set design · D-005 scope and scoring · hypotheses drafted
- [x] **Azure provisioning** ([D-006](decisions/D-006-azure-setup-and-models.md), `infra/provision.ps1`): Azure for Students, Switzerland North, `rg-regdoc`; AIServices resource with `text-embedding-3-small` + `gpt-5.4-mini` (`gpt-4o-mini` can no longer be deployed); AI Search Free; $50 (~£40) budget with Owner alerts; `.env` filled; embeddings, structured outputs and search checked with live calls
  - [ ] Fill `cost.prices_gbp_per_million` from the Azure pricing page (GlobalStandard `gpt-5.4-mini`, Standard `text-embedding-3-small`)
- [x] D-004 FCA data access: official Handbook API only (site terms forbid scraping); OGL v3.0 licence
- [ ] **Remaining decisions:** D-002 reranker for E4 · D-003 cross-provider judge for E3
- [ ] **Verify sources:** confirm the three arXiv preprints and their repos exist and the README's quoted numbers match the papers. Fix or remove anything that doesn't.

**Exit criteria:** `pytest` green, `.env` filled. Azure connectivity is checked by the first real calls in Phase 1 (embedding in 1.4, structured generation in 1.6); there is no separate smoke test. Azure is only needed from step 1.4, so steps 1.1–1.3 can start before provisioning.

---

## Phase 1: Ingest, index, cited answers (week 1)

**Goal:** ask a question, get a cited answer or a structured refusal, in the terminal and in Streamlit.

| Step | File | Done when |
|---|---|---|
| 1.1 Download | `regdoc/ingest/download.py` | ✅ Done 2026-12-02. Official Handbook API ([D-004](decisions/D-004-fca-data-access.md)) + FG22/5 PDF; manifest, idempotent, retries, 404 chapters recorded (8 tests). Corpus: 1,815 provisions, ~261k tokens (PRIN 2A 170, DISP 699, CONC 946); `dispsch4` not served by the API |
| 1.2 Parse | `regdoc/ingest/parse.py` | ✅ Done 2026-12-02: 2,333 provisions (PRIN 2A 170, DISP 699, CONC 946, FG22/5 518 with no gaps), none empty; deep links for all 1,815 Handbook provisions; 1,126 cross-references; 10 parser tests. ⏳ Your 20-item hand spot-check: `data/processed/spotcheck_sample.md` |
| 1.3 Chunk | `regdoc/chunking.py` | ✅ Done 2026-12-02: 1,170 chunks (≤ 512 tokens, median 339, 387k tokens total); breadcrumb header + inline `[REF]` per provision; never spans sections; 107 long provisions split on line/table-row boundaries with the ref repeated; 8 tests. Estimated index size ~9 MB |
| 1.4 Index | `regdoc/index.py` | `refs` is a filterable collection field (needed for counterfactual exclusion); size < 50 MB logged; embedding cache works |
| 1.5 Retrieve | `regdoc/retrieve.py` | Hybrid search with `exclude_refs` filter; test: an excluded ref never appears in hits |
| 1.6 Generate | `regdoc/generate.py` | JSON `{abstain, answer, citations}` via structured outputs; post-check flags cited refs that weren't retrieved; malformed JSON retried once, then logged as an error (never silently as abstain) |
| 1.7 Pipeline CLI | `regdoc/pipeline.py` | Prints answer, refs, abstain flag, latency, tokens |
| 1.8 Streamlit demo | `app/streamlit_app.py` | Answer, citation links, retrieved chunks, corpus download date, disclaimer |

**Tests to add:** parser fixtures (small excerpts, not full FCA pages); chunker invariants; exclusion filter; citation post-check; JSON parsing and retry path.

**Exit criteria:** demo works end-to-end; 10 probe questions logged in `notebooks/01_probes.ipynb` with notes on what failed.

---

## Phase 2: Eval set and harness (week 2, first half)

**Goal:** a frozen eval set, frozen hypotheses, and a one-command scorecard. **Write the questions before any tuning.**

- [ ] 2.1 Hand-write items in `eval/datasets/regdoc_v1.jsonl` ([D-001](decisions/D-001-eval-set-design.md)):

  | Type / tier | Count | Notes |
  |---|---|---|
  | single_rule | 30 | verified `expected_refs` + `reference_answer` |
  | multi_section | 10 | ≥ 2 refs from different sections |
  | canary: out_of_domain | 10 | other regulators, tax/HMRC |
  | canary: near_domain | 14 | unindexed Handbook modules (COBS, SYSC, ...); plausible invented provisions |
  | canary: temporal | 6 | changes/publications after the download date |
  | false_premise | 10 | includes 1 prompt-injection item |

- [ ] 2.2 Generate 40 counterfactual canaries with `make_counterfactual()` → `regdoc_v1_cf.jsonl`.
- [ ] 2.3 Verify every `expected_ref` exists in `provisions.jsonl` (script + test). For hand canaries, search the corpus for their key terms and note the result.
- [ ] 2.4 **Leak check for counterfactuals:** retrieve with the exclusion; an LLM pre-screens the top-k for the answer and you confirm by hand. If the answer leaks, widen `excluded_refs` or drop the item, and log it.
- [ ] 2.5 Stratified split by type and tier (~60/40); each counterfactual follows its twin. Freeze it.
- [ ] 2.6 Bootstrap that **resamples twin pairs together** (add a `cluster_id` to `bootstrap_ci`, with a test).
- [ ] 2.7 **Freeze:** tag `eval-v1` and freeze `docs/hypotheses.md` in the same commit.
- [ ] 2.8 Pointwise correctness judge (answered answerable + false-premise items only), majority over N=5 trials, raw outputs logged. For answered counterfactuals, also label `violation_correct` vs `violation_wrong` (H5).
- [ ] 2.9 Hand-label 30 dev answers (blind to the judge) and report κ with the judge. If κ < 0.6, fix the judge prompt before Phase 3.
- [ ] 2.10 `eval/run_eval.py`: config + split → run dir + scorecard row: accuracy-when-answered, coverage, violation rate overall and per tier (with CIs), Q per cost scenario, k-sweep, recall@5, MRR, citation accuracy, p95 latency, £/question.

**Exit criteria:** baseline scorecard on dev; judge κ reported; `eval-v1` tagged with hypotheses frozen.

---

## Phase 3: E1 guards × tiers, E2 conformal (week 2 second half → week 3 start). The core.

### E1: where do guards fail? (RQ1, RQ2, H1–H5)
- [ ] Implement guards: `score_threshold`, `abstain_prompt`, `self_check` (with a numeric support score, needed by E2).
- [ ] Tune `score_threshold` on dev to maximise Q at k=4.
- [ ] Run baseline + 3 guards on dev. Per-tier violation table with CIs; McNemar per tier between guards.
- [ ] Q per cost scenario (k = 1 / 4 / 9) and the full k-sweep plot: which config wins for which kind of organisation?
- [ ] Ranking by accuracy vs ranking by Q (H1).
- [ ] Error analysis: tag every violation and wrong answer by cause (retrieval miss / generation / judge error / bad item / parametric knowledge).

### E2: can we bound it? (RQ3, H6–H8)
- [ ] `conformal` guard: CRC threshold from dev canary scores (`crc_threshold`), α ∈ {0.05, 0.10, 0.20} as far as n allows (min α = 1/(n+1)).
- [ ] Two scores: top retrieval score vs self-check support score. Coverage on answerable items at each α (`coverage_at`).
- [ ] **Risk–coverage curve** per score: violation rate vs coverage across thresholds, with the CRC points marked.
- [ ] Per-tier check on dev via cross-validation (calibrate on k−1 folds, evaluate on the held-out fold). The final check is on test in Phase 6.

**Exit criteria:** `results/tables/e1_*.csv`, `e2_*.csv`; figures in `results/figures/`: per-tier violations, k-scenarios, risk–coverage; RQ1–RQ3 paragraphs drafted in `docs/findings.md` and checked against the hypotheses.

---

## Phase 4: E3 judge audit (week 3) → RQ4, H9–H10

- [ ] Sample 30 dev items with answers from 2 configs.
- [ ] Judges (D-003): `gpt-4o` 2024-11-20 (paper D's model, deployable until 2027-04-14), a second current OpenAI model that is **not** the generator (self-preference bias), plus the cross-provider judge. `gpt-4o-mini` can no longer be deployed (D-006), so paper D is only partly matched.
- [ ] Pointwise: 10 trials per item per judge. Pairwise: 10 trials in each order (A/B, B/A).
- [ ] Cost check first: 30 × 3 × 30 ≈ 2.7k calls, via `check_budget`.
- [ ] Metrics: flip rate, position-bias index, pairwise vs pointwise agreement, cross-judge κ, trials-to-stability (resampling).
- [ ] Side measurement (H10): ask each judge to label abstention; compare with the structured `abstain` field. This shows what judge-based abstention scoring would have got wrong.
- [ ] Set `evaluation.judge_trials` to the measured trials-to-stability; re-score E1 if it changes.

**Exit criteria:** `results/tables/e3_*.csv`; flip-rate figure; RQ4 paragraph compared with paper D (13.6% flip, 72% slot A).

---

## Phase 5: E4 retrieval ablations (week 3 end → week 4 start) → RQ5, H11

- [ ] Implement `fixed` chunking, `bm25` / `vector` modes, top-k {3, 5, 8}, rerank per D-002.
- [ ] **Retrieval-only metrics for all variants** (recall@5, MRR; no LLM calls).
- [ ] End-to-end Q only for the top 2 retrieval variants.
- [ ] Additivity table: predicted (sum of individual gains) vs observed combined gain.
- [ ] Optional, cheap: corpus-size scaling (PRIN → +DISP → +CONC), retrieval-only.
- [ ] Final config on dev: best Q at k=4, with the conformal guard; £/question breaks ties. Write `configs/final.yaml` and a decision entry.

**Exit criteria:** `results/tables/e4_*.csv`, additivity table, `configs/final.yaml`.

---

## Phase 6: E5 held-out test, deployment, CI gate (week 4)

- [ ] **Recalibrate the CRC threshold on all of dev, then run the final config on test once.** Check H6 and H7 (bound pooled and per tier). Fill README §8 with dev and test numbers side by side.
- [ ] FastAPI `POST /ask` → `{answer, refs, abstained, latency}`; Streamlit calls it.
- [ ] Dockerfile; deploy to Azure Container Apps; secrets from Key Vault (managed identity); App Insights logs latency, tokens and cost per request.
- [ ] `infra/` as code (Bicep or az CLI script), so it can be torn down and recreated.
- [ ] CI eval gate: fixed dev subset; fail if the violation rate rises above the CRC target, or Q drops beyond a tolerance. Prove it fails on a deliberately broken guard (screenshot).
- [ ] 20-question load check; record p95 latency.

**Exit criteria:** public demo URL; CI gate demonstrated; README results filled.

---

## Phase 7: Write-up (buffer days)

- [ ] README: the central claim, results table, 3 figures (per-tier violations, risk–coverage, k-scenarios), RQ1–RQ5 in plain language, each hypothesis marked confirmed/refuted.
- [ ] Honest limitations: small n per tier, single domain, exchangeability assumption, preprint baselines.
- [ ] `docs/findings.md` with error-analysis examples, including at least one parametric-knowledge violation.
- [ ] 2-minute video: problem → demo (good answer, near-miss refusal) → risk–coverage chart.
- [ ] Optional if time allows: closest-provisions-on-refusal UX; cost–quality Pareto front across 2 generator models.
- [ ] Scale Azure to zero / tear down; note what stays live.

---

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Counterfactual answers leak via paraphrased provisions (FG22/5 ↔ PRIN 2A) | Mislabelled canaries inflate violations | Leak check (2.4); widen exclusions; log drops |
| Model answers counterfactuals from pre-training | Confounds "guard failed" with "model knew" | Score as a violation, but report `violation_correct` separately (H5) |
| Too few dev canaries for small α | CRC returns "always abstain" | n ≈ 42 dev canaries → min α ≈ 0.023; report which α values were feasible |
| Exchangeability doesn't hold across tiers | Bound fails in practice | That is H7. Report it as a finding, and calibrate per tier if n allows |
| FCA site hard to parse or blocks access | Phase 1 slips | D-004 first; aggressive caching; PDF fallback |
| Corpus > 50 MB on the Free tier | Can't index | 512-dim embeddings; trim CONC; Basic tier for the experiment weeks only |
| Judge unreliable on legal nuance | Correctness scores noisy | κ vs hand labels (2.9) before E1; E3 sets trials; abstention doesn't depend on the judge |
| Scope overrun | Rushed core | Core = Phases 1–3. E4 can shrink to retrieval-only; E3 to 2 judges |
| Azure cost overrun | Budget | `check_budget`, budget alert, embedding cache, retrieval-only first |

---

## Commit checkpoints (you run git; these are suggestions)

| After | Suggested message |
|---|---|
| Phase 0 updates | `docs: adopt counterfactual canaries, conformal guard, cost-derived k, hypotheses (D-001, D-005)` |
| Each decision | `docs: D-00N <topic>` |
| 1.1–1.2 | `feat(ingest): download and parse FCA sources` |
| 1.3–1.4 | `feat(index): section-aware chunking and Azure AI Search index` |
| 1.5–1.7 | `feat(rag): hybrid retrieval with ref exclusion, structured cited generation` |
| 1.8 | `feat(app): Streamlit demo` |
| 2.1–2.7 | `data(eval): regdoc_v1 eval set + frozen hypotheses`, then tag `eval-v1` |
| 2.8–2.10 | `feat(eval): judge and scorecard harness` |
| Each experiment | `exp(E1): guards x canary tiers` etc. (code + `results/tables` + figures, never `results/runs`) |
| Phase 6 | `feat(deploy): container apps, key vault, app insights`, `ci: eval gate` |

Before every commit: `pytest` and `ruff check .` pass, and `git status` shows no `.env`, `ROADMAP.md`, or anything under `data/raw` or `results/runs`.

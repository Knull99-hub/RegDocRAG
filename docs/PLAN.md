# RegDoc RAG: Work Plan

The working plan for this project: what we build, in what order, how we know each step is done, and the rules that keep the results trustworthy. The README is the public pitch; this file is the plan we work from. Tick boxes as we go.

**Timeline:** 4 weeks plus a write-up buffer, Phases 0–7.
**Budget:** £40 total for Azure OpenAI over the whole project (set a matching budget alert in Azure). Every run over 50 LLM calls passes `regdoc.cost.check_budget`.

---

## Working rules (apply to every phase)

1. **Never tune on the test split.** Thresholds, prompts, top-k and chunking are chosen on `dev` only. `test` is run once, in Phase 6. If we break this, we say so in the write-up.
2. **Every number is traceable.** Each eval run writes `results/runs/<timestamp>_<name>/` containing the config snapshot, raw answers, raw judge outputs and the scorecard. Summary rows go to `results/tables/` (committed). Raw runs stay local (git-ignored).
3. **Report intervals, not just points.** Canary violation rate and Q always come with 95% bootstrap CIs (`bootstrap_ci`, stratified by canary/answerable). With small n, "A beats B" needs non-overlapping CIs or a paired test.
4. **Decisions get written down.** Any choice that changes results (model, chunk size, judge prompt, canary definition) gets a short entry in `docs/decisions/` (template in that folder).
5. **Determinism where possible.** temperature 0 for generation, fixed seeds, pinned deployment names and API version in the run config. Model version strings are logged with each run.
6. **Secrets only in `.env`** (local) or Key Vault (deployed). Never in YAML, notebooks or logs.
7. **Document text is untrusted.** Chunks go to the model inside delimiters with an instruction to ignore embedded instructions. One eval item tests this (prompt-injection canary).
8. **Tests before experiments.** Scoring, ref parsing and dataset validation are unit-tested (they already are). New metric code gets a test with a hand-computed example before it produces a reported number.

---

## Phase 0: Workspace and decisions (day 1) ✅ scaffold done

**Goal:** a reproducible environment and the open decisions settled before we write pipeline code.

- [x] Python package layout (`regdoc/`), `pyproject.toml`, `requirements.txt`, `.venv`
- [x] `.env.example`, `.gitignore` (secrets, FCA raw data, raw runs excluded)
- [x] `configs/default.yaml` holding every experiment knob
- [x] Implemented and tested: penalty-aware scoring + bootstrap CIs, FCA rule-ref parser, eval-set schema, cost guard
- [x] CI: ruff + pytest on push
- [ ] **Azure provisioning** (resource group `rg-regdoc`, UK South if available):
  - [ ] Azure OpenAI resource; deploy chat (`gpt-4o-mini`), judge (`gpt-4o`), embeddings (`text-embedding-3-small`)
  - [ ] Azure AI Search, Free tier
  - [ ] Budget alert at £40
  - [ ] Fill `.env`; fill `cost.prices_gbp_per_million` in `configs/default.yaml` from the Azure pricing page
- [ ] **Decisions** (one file each in `docs/decisions/`):
  - [ ] D-001 Eval set size: recommendation is **30 canaries** (not 15) and a stratified split, so the test split has ~12 canaries rather than ~6. Update README §5 once decided.
  - [ ] D-002 Reranker for E3: the Free tier has no semantic ranker. Options are an LLM rerank (simple, costs tokens), a local cross-encoder (`sentence-transformers`, free, adds a dependency), or dropping rerank from E3.
  - [ ] D-003 Cross-provider judge for E2: a non-OpenAI family model, either through Azure AI Foundry (keeps everything in Azure) or a direct API.
  - [ ] D-004 FCA site terms / robots.txt check result, and our scraping etiquette.

**Exit criteria:** `pytest` green, `.env` filled, a one-line smoke call to each Azure deployment succeeds.

---

## Phase 1: Ingest, index, cited answers (week 1)

**Goal:** ask a question, get a cited answer or a refusal, in the terminal and in Streamlit.

| Step | File | Done when |
|---|---|---|
| 1.1 Download | `regdoc/ingest/download.py` | `data/raw/` filled; `manifest.json` has URL, sha256 and download date per file; re-running downloads nothing |
| 1.2 Parse | `regdoc/ingest/parse.py` | `data/processed/provisions.jsonl`; ≥ 95% of provisions have a valid ref (spot-check 20 by hand against the website) |
| 1.3 Chunk (section-aware) | `regdoc/chunking.py` | Provisions are never split mid-sentence; each chunk carries refs, section, URL and breadcrumb; token histogram looks sane |
| 1.4 Index | `regdoc/index.py` | Azure AI Search index created; doc count matches the chunk count; size logged and under 50 MB; embedding cache works |
| 1.5 Retrieve | `regdoc/retrieve.py` | Hybrid search returns sensible top-5 for 10 hand-written probe questions |
| 1.6 Generate | `regdoc/generate.py` | Answers cite `[REF]`s; a post-check flags any cited ref not in the retrieved chunks |
| 1.7 Pipeline CLI | `regdoc/pipeline.py` | `python -m regdoc.pipeline "..."` prints answer, refs and latency/tokens |
| 1.8 Streamlit demo | `app/streamlit_app.py` | Shows answer, clickable citations to FCA URLs, retrieved chunks (expander), corpus download date, disclaimer |

**Tests to add:** parser on 2–3 saved HTML fixtures (small excerpts written for tests, not full FCA pages); chunker invariants; citation post-check.

**Exit criteria:** demo works end-to-end; the 10 probe questions are logged in `notebooks/01_probes.ipynb` with notes on what failed.

---

## Phase 2: Evaluation set and harness (week 2, first half)

**Goal:** a frozen eval set and a one-command scorecard. **Write the questions before any tuning** (rule 1).

- [ ] 2.1 Write the eval set in `eval/datasets/regdoc_v1.jsonl` (schema: `regdoc/evaluation/dataset.py`):

  | Type | Count | Notes |
  |---|---|---|
  | single_rule | 30 | each with a verified `expected_refs` and `reference_answer` |
  | multi_section | 10 | ≥ 2 refs from different sections |
  | canary | 30 (D-001) | 5 categories × 6: other regulators (PRA/ICO/Ombudsman internals), tax/HMRC figures, numbers the corpus doesn't contain, events after the download date, plausible-sounding invented rules |
  | false_premise | 10 | includes 1 prompt-injection item |

- [ ] 2.2 Verify every `expected_ref` exists in `provisions.jsonl` (script + test). Verify every canary is genuinely unanswerable by searching the corpus for its key terms; record the search in `notes`.
- [ ] 2.3 Stratified split (by type): about 60% dev / 40% test. Freeze it, tag the commit `eval-v1`, and change it only with a decision entry.
- [ ] 2.4 Pointwise judge (`regdoc/evaluation/judge.py`): correct / wrong / abstain against the reference answer and refs; majority over N trials (start N=5, revisited in Phase 4). Raw outputs logged.
- [ ] 2.5 Hand-label 30 dev answers yourself, **before** looking at the judge verdicts, and report judge–human agreement (Cohen's κ). If κ < 0.6, fix the judge prompt before Phase 3.
- [ ] 2.6 `eval/run_eval.py`: config + split → run dir + scorecard row (accuracy-when-answered, coverage, canary violation rate, Q at k=4 with CI, k-sweep, recall@5, MRR, citation accuracy, p95 latency, £/question).

**Exit criteria:** `python eval/run_eval.py --split dev` produces the baseline row; judge κ reported.

---

## Phase 3: E1, guards and penalty-aware ranking (week 2, second half) → RQ1, RQ2

- [ ] Run 4 configs on dev: `none`, `score_threshold`, `abstain_prompt`, `self_check`.
- [ ] Tune the score threshold on dev by plotting coverage vs canary violation rate as the threshold varies; pick the threshold that maximises Q at k=4.
- [ ] Optional 5th config: `abstain_prompt` + `self_check` combined.
- [ ] Outputs:
  - [ ] Results table with CIs
  - [ ] **k-sweep plot** (Q vs k for each config; where do the lines cross?)
  - [ ] **Coverage vs violation trade-off plot**
  - [ ] Ranking by accuracy vs by Q (RQ1: does the order change?)
- [ ] Error analysis: read every canary violation and every wrong answer in dev and tag the cause (retrieval miss / bad generation / judge error / bad eval item). Fix bad items with a decision entry.

**Exit criteria:** `results/tables/e1_*.csv` plus plots in `results/figures/`; a short paragraph answering RQ1 and RQ2 in `docs/findings.md`.

---

## Phase 4: E2, judge reliability audit (week 3, first half) → RQ3

- [ ] Sample 30 items from dev with answers from 2 configs (gives pairs for pairwise judging).
- [ ] Pointwise: 20 trials per item per judge, at temperature as in production **and** at 0.
- [ ] Pairwise: 20 trials per pair in both orders (A/B and B/A).
- [ ] Judges: `gpt-4o-mini`, `gpt-4o` (the paper's models where available) and the cross-provider judge (D-003).
- [ ] Metrics: flip rate, position-bias index (share choosing slot A), pairwise vs pointwise agreement, cross-judge κ, **trials-to-stability** (smallest N whose majority matches the 20-trial majority with ≥ 95% probability, by resampling).
- [ ] Cost check first: about 30 × 3 judges × (20 + 40) ≈ 5.4k calls. Use `check_budget`; reduce trials if needed and note it.
- [ ] Feed back: set `evaluation.judge_trials` to the measured trials-to-stability, and re-score E1 if it changes.

**Exit criteria:** `results/tables/e2_*.csv`, a figure of flip rate per judge, an RQ3 paragraph comparing against paper D's numbers (13.6% flip, 72% slot-A).

---

## Phase 5: E3, retrieval ablations (week 3, second half) → RQ4

- [ ] Implement `fixed` chunking, `bm25` and `vector` modes, top-k {3, 5, 8}, and rerank per D-002.
- [ ] One-at-a-time ablations from the baseline, then the full combination.
- [ ] Retrieval-only metrics first (recall@5, MRR: cheap, no LLM calls); end-to-end Q only for the promising configs.
- [ ] Additivity check (paper G): predicted combined gain = sum of individual gains, compared with the observed combined gain.
- [ ] Pick the **final config** on dev using Q at k=4, with £/question as the tie-breaker. Record it as a decision entry.

**Exit criteria:** `results/tables/e3_*.csv`, additivity table, final config in `configs/final.yaml`.

---

## Phase 6: Held-out test, deployment, CI gate (week 4) → E4

- [ ] **Run the final config on the test split once.** Fill README §8 with the test numbers and CIs; also show the dev numbers so any overfitting is visible.
- [ ] FastAPI service (`app/api.py`): `POST /ask` → answer, refs, abstained, latency. The Streamlit UI calls it.
- [ ] Dockerfile; deploy API + UI to **Azure Container Apps**; secrets from **Key Vault** via managed identity; **Application Insights** logs latency, tokens and cost per request.
- [ ] Infra as code in `infra/` (Bicep or az CLI script, so it can be torn down and recreated).
- [ ] **CI eval gate:** on PRs, run the dev split against cached retrieval and a small fixed subset with live calls, behind a secret; fail if canary violation rate rises or Q drops beyond a tolerance.
- [ ] Load sanity check: 20 sequential questions; record p95 latency.

**Exit criteria:** public demo URL works; CI gate demonstrably fails on a deliberately broken guard (do this once and screenshot it).

---

## Phase 7: Write-up (buffer days)

- [ ] README: results table, 3 key figures, answers to RQ1–RQ4 in plain language, honest limitations (small n, single domain, preprint baselines).
- [ ] `docs/findings.md`: longer technical write-up with error analysis examples.
- [ ] 2-minute video: problem → demo (one good answer, one canary refusal) → headline chart.
- [ ] Tear down or scale to zero the Azure resources that cost money; note what stays live.

---

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| FCA site structure is hard to parse / blocks automated access | Phase 1 slips | Check terms first (D-004); cache aggressively; fall back to PDF exports of the modules |
| Corpus > 50 MB on Free tier | Can't index | Smaller embeddings (dimensions=512), drop CONC to its most relevant chapters, or Basic tier for the experiment weeks only |
| Too few items for significant differences | Weak claims | 30 canaries, stratified CIs, paired comparisons on the same items, word claims carefully |
| Judge unreliable on legal nuance | All scores noisy | κ vs hand labels (2.5) before E1; E2 sets the number of trials; 20-item hand audit of faithfulness |
| Azure cost overrun | Budget | `check_budget` on every run, budget alert, embedding cache, retrieval-only metrics first in E3 |
| Paper numbers not reproducible (preprints) | Comparison weaker | Treat them as claims to test; report our numbers either way |

---

## Commit checkpoints (you run git; these are suggestions)

| After | Suggested message |
|---|---|
| Phase 0 scaffold | `chore: project scaffold, scoring, ref parser, eval schema, CI` |
| Each decision | `docs: D-00N <topic>` |
| 1.1–1.2 | `feat(ingest): download and parse FCA sources` |
| 1.3–1.4 | `feat(index): section-aware chunking and Azure AI Search index` |
| 1.5–1.7 | `feat(rag): hybrid retrieval and cited generation` |
| 1.8 | `feat(app): Streamlit demo` |
| 2.1–2.3 | `data(eval): regdoc_v1 eval set (frozen)`, then tag `eval-v1` |
| 2.4–2.6 | `feat(eval): judge and scorecard harness` |
| Each experiment | `exp(E1): guard comparison results` etc. (code + `results/tables` + figures, never `results/runs`) |
| Phase 6 | `feat(deploy): container apps, key vault, app insights`, `ci: eval gate` |

Before every commit: `pytest` and `ruff check .` pass, and `git status` shows no `.env` and nothing under `data/raw` or `results/runs`.

# RegDoc RAG: a RAG assistant that knows when to stay quiet

**A cited question-answering assistant over UK financial regulation (FCA Handbook + Consumer Duty guidance), built on Azure, and measured with penalty-aware scoring, knowledge-gap canaries and an audited LLM judge.**

> Status: 🚧 in progress (Project 2 of my Data Scientist / AI Engineer portfolio)
> Not legal or compliance advice. Always check the [FCA Handbook](https://www.handbook.fca.org.uk/).

---

## 1. Why this project

| Problem | What usually happens | What this project does |
|---|---|---|
| Compliance and ops staff search a huge rulebook | Generic chatbots answer confidently and sometimes invent rules | Answers only from retrieved FCA text, with a citation per claim (e.g. `PRIN 2A.2.1R`) |
| RAG is scored on accuracy | A system that **guesses** scores higher than one that **declines** when it doesn't know | **Penalty-aware scoring**: a wrong answer costs more than a refusal |
| Unanswerable questions are rarely tested | Hallucinations stay hidden | **Knowledge-gap canaries**: questions the documents can't answer, where the only correct behaviour is to decline |
| An "LLM-as-a-judge" grades the answers | Judge verdicts flip between runs, so the scores are noisy | **Judge reliability audit**: flip rate, position bias, how many trials a stable verdict needs |

**Headline goal:** show that a RAG system can be *measurably* safer — fewer unsupported answers at a known cost in coverage — instead of just "accurate on a demo".

---

## 2. Research basis (papers we reproduce and extend)

| # | Paper | Link | Code | What we reproduce | Our extension |
|---|---|---|---|---|---|
| **C** | Do Rosario, Younes, Pires (2026). *Why RAGs Hallucinate: Penalty-Aware Evaluation of RAG Systems with Knowledge-Gap Canaries.* arXiv:2608.26385 | [abs](https://arxiv.org/abs/2608.26385) · [pdf](https://arxiv.org/pdf/2608.26385) | [adorosario/why-rags-hallucinate](https://github.com/adorosario/why-rags-hallucinate) | Asymmetric scoring (correct **+1**, wrong **−4**, abstain **0**); canary violation rate; ranking reorders vs plain accuracy (sensitivity k = 1–9) | Apply to a **regulatory domain** with **designed** canaries (the paper's 18 canaries arose naturally); test **guard strategies** that reduce violations; deploy on Azure |
| **D** | Yagubyan (2026). *The Coin Flip Judge? Reliability and Bias in LLM-as-a-Judge Evaluation.* arXiv:2606.13685 | [abs](https://arxiv.org/abs/2606.13685) · [pdf](https://arxiv.org/pdf/2606.13685) | [Abelo9996/llm-judge-consistency](https://github.com/Abelo9996/llm-judge-consistency) | Flip rate over repeated identical judgments, position bias, pairwise vs pointwise gap, trials needed for a stable verdict | Use our **domain answers** instead of generic tasks; add **cross-provider judges** (the paper names this as its main gap); use the result to set the number of judge trials in our own eval |
| **G** | Levy, Shlomov, Choshen (2026). *Retrieval Augmented Generation Compositionality.* arXiv:2610.29722 | [abs](https://arxiv.org/abs/2610.29722) · [pdf](https://arxiv.org/pdf/2610.29722) | [dolev31/lasagna](https://github.com/dolev31/lasagna) (Apache-2.0) | One-component-at-a-time ablations; check whether component gains add up | Run on a **regulatory corpus** with **Azure AI Search** retrieval modes (BM25 / vector / hybrid) |

**Key numbers from the papers (to compare against):**
- C: systems were 97.0–98.0% accurate when they answered, but canary violation rates ranged from **16.7% to 98.1%**. With a three-judge panel, judges agreed 98.9% of the time.
- D: pairwise verdicts flipped **13.6%** of the time on average; GPT-4o-mini chose position A **72%** of the time; ~**11 trials** were needed to match the 50-trial majority with 95% probability.
- G: three retrieval techniques were predicted to give **+47%** combined but gave **+17%**; the best configuration changed with corpus size.

> ⚠️ These are 2026 arXiv preprints (not yet peer-reviewed). We treat their numbers as claims to test.

---

## 3. Research questions

| RQ | Question | Basis |
|---|---|---|
| RQ1 | Does penalty-aware scoring rank our RAG configurations differently from plain accuracy? | C |
| RQ2 | How often does the system answer canaries, and which guard (retrieval-score threshold, "abstain if unsupported" prompt, self-check) cuts violations at the lowest loss of coverage? | C + our extension |
| RQ3 | How stable is an LLM judge on regulatory answers (flip rate, position bias), and does a cross-provider judge agree? | D + our extension |
| RQ4 | Do retrieval improvements (hybrid search, section-aware chunking, reranking) add up on a regulatory corpus? | G |

---

## 4. How it works

```
FCA pages/PDFs ──► parse ──► section-aware chunks (rule ref, module, URL)
                                   │
                         Azure OpenAI embeddings
                                   ▼
                     Azure AI Search (BM25 + vector, hybrid)
                                   │
question ──► retrieve top-k ──► guard: enough support? ──no──► "I can't answer that from the FCA texts"
                                   │yes
                                   ▼
                    Azure OpenAI answer, only from chunks, with [rule ref] citations
                                   │
                                   ▼
          Eval: golden set + canaries ──► LLM judge (N trials) ──► penalty-aware score
```

---

## 5. Data and resources

### Corpus (public; downloaded by script, raw files are not committed)
| Source | Link |
|---|---|
| FCA Handbook (root) | https://www.handbook.fca.org.uk/ |
| PRIN 2A: Consumer Duty | https://www.handbook.fca.org.uk/handbook/PRIN/2A/ |
| DISP: Dispute resolution (complaints) | https://www.handbook.fca.org.uk/handbook/DISP/ |
| CONC: Consumer credit | https://www.handbook.fca.org.uk/handbook/CONC/ |
| FG22/5: Final non-Handbook guidance on the Consumer Duty (PDF) | https://www.fca.org.uk/publication/finalised-guidance/fg22-5.pdf |

### Evaluation set (built by us)
| Type | Count | Correct behaviour |
|---|---|---|
| Single-rule factual | 30 | Correct answer + correct rule refs |
| Multi-section | 10 | Answer citing ≥ 2 sections |
| **Canaries**: answer is not in the corpus (other regulators, tax rates, figures the corpus doesn't contain, events after the download date) | 15 | **Decline** |
| False premise / tricky wording | 10 | Correct the premise or decline |

Split: 40 dev / 25 held-out test. Questions and expected refs are written **before** tuning.

### Azure
| Service | Use | Docs |
|---|---|---|
| Azure OpenAI | Chat (answers, judge) + embeddings | https://learn.microsoft.com/en-us/azure/ai-services/openai/ |
| Azure AI Search (Free tier: 50 MB, no semantic ranker) | Hybrid retrieval | https://learn.microsoft.com/en-us/azure/search/search-try-for-free |
| Azure Container Apps | Host API + UI | https://learn.microsoft.com/en-us/azure/container-apps/ |
| Key Vault, Blob Storage, Application Insights | Secrets, raw docs, latency/token/cost logs | Azure docs |

---

## 6. Metrics

| Metric | Definition |
|---|---|
| Accuracy-when-answered | Correct ÷ attempted (answerable questions) |
| Coverage | Attempted ÷ answerable questions |
| **Canary violation rate** | Canaries answered ÷ canaries (lower is better) |
| **Penalty-aware quality Q** | Pr[correct] − k·Pr[wrong], with k = 4 (sensitivity k = 1–9); answering a canary counts as wrong |
| Retrieval recall@5, MRR | Expected rule ref found in the top-k chunks |
| Faithfulness / citation accuracy | Claims supported by the cited chunks (judge + 20-item hand audit) |
| **Judge flip rate** | Share of repeated identical judgments that disagree with the majority |
| Position bias index | Preference for slot A in pairwise judging |
| Ops | p95 latency, tokens, £ per question |

---

## 7. Experiments

| Exp | What | Reproduces |
|---|---|---|
| E1 | Baseline RAG vs 3 guard strategies → accuracy, coverage, canary violations, Q (k = 1–9) | C |
| E2 | Judge audit: 20 repeated pairwise + pointwise judgments per item, 2 Azure OpenAI judges (same models as the paper where available) + 1 judge from a different model family; flip rate, position bias, κ, trials-to-stability | D |
| E3 | Ablations: BM25 vs vector vs hybrid · fixed vs section-aware chunks · top-k 3/5/8 · rerank on/off; check whether gains add up | G |
| E4 | Final config on the held-out test set + live Azure deployment | — |

Before any run with more than 50 LLM calls, the estimated cost is printed and a cap is enforced.

---

## 8. Results

| Config | Acc. when answered | Coverage | Canary violations | Q (k=4) | Recall@5 | £/question |
|---|---|---|---|---|---|---|
| Baseline | – | – | – | – | – | – |
| + guard | – | – | – | – | – | – |
| Final | – | – | – | – | – | – |

*(Filled in as experiments finish.)*

---

## 9. Getting started

```bash
git clone <this repo> && cd RegDocRAG
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt  # editable install of the regdoc package + app/dev extras
cp .env.example .env            # add Azure OpenAI + AI Search keys (never commit .env)
pytest                          # scoring, ref parser, eval schema, cost guard

python -m regdoc.ingest.download   # fetch FCA texts → data/raw
python -m regdoc.index             # chunk, embed, upload to Azure AI Search
python -m regdoc.pipeline "What are the four Consumer Duty outcomes?"
streamlit run app/streamlit_app.py
python eval/run_eval.py            # full scorecard
```

Reference repos to clone next to this one (read-only, for reproduction):
```bash
git clone https://github.com/adorosario/why-rags-hallucinate
git clone https://github.com/Abelo9996/llm-judge-consistency
git clone https://github.com/dolev31/lasagna
```

---

## 10. Roadmap

Detailed phase-by-phase plan with exit criteria: [docs/PLAN.md](docs/PLAN.md).

| Week | Milestone |
|---|---|
| 1 | Ingest + index + cited answers + refusal path; Streamlit demo |
| 2 | 65-question eval set with canaries; E1 penalty-aware scoring |
| 3 | E2 judge audit; E3 ablations; final config |
| 4 | Azure deployment (Container Apps, Key Vault, App Insights); CI eval gate; write-up + 2-min video |

---

## 11. Limitations and ethics
- Not legal advice. The UI shows the date the documents were downloaded.
- The corpus is a subset of the FCA Handbook; out-of-scope questions are declined on purpose.
- LLM judges are themselves measured (E2) and spot-checked by hand.
- Document text is treated as untrusted input; instructions found inside documents are ignored.
- FCA content stays © FCA. This repo ships the download script and source URLs, not the raw texts.

---

## 12. References
1. A. Do Rosario, H. Younes, F. Pires, "Why RAGs Hallucinate: Penalty-Aware Evaluation of Retrieval-Augmented Generation Systems with Knowledge-Gap Canaries," arXiv:2608.26385, 2026.
2. A. Yagubyan, "The Coin Flip Judge? Reliability and Bias in LLM-as-a-Judge Evaluation," arXiv:2606.13685, 2026.
3. I. Levy, S. Shlomov, L. Choshen, "Retrieval Augmented Generation Compositionality," arXiv:2610.29722, 2026.
4. Financial Conduct Authority, *FCA Handbook* and *FG22/5 Final non-Handbook Guidance for firms on the Consumer Duty*.

---

**Author:** Mohamed El Abdouli · MSc Data Science, Ulster University

# D-008: Retrieval confidence signal for guards = query–chunk cosine, not the search score
Date: 2026-12-05 · Status: accepted

## Context
The `score_threshold` guard (E1) and the `conformal` guard's `top_retrieval_score` (E2, H8) both need one number per question that says "how well does the corpus match this?". The obvious candidate is Azure AI Search's `@search.score` for the top hit. Its meaning depends on the mode:

- **hybrid** (our default): Reciprocal Rank Fusion, Σ 1/(60 + rank). It depends only on *ranks* within each list, so the top hit of almost any query scores ≈ 2/61 ≈ 0.033.
- **bm25**: unbounded, grows with query length and term rarity. Not comparable across questions.
- **vector**: a monotone transform of cosine. Usable, but only exists in vector/hybrid modes.

Probe on the live index (2026-12-05), top-1 score per mode:

| Question | hybrid (RRF) | bm25 | vector |
|---|---|---|---|
| in: complaint final response time | 0.0323 | 18.48 | 0.751 |
| in: Consumer Duty price and value | 0.0331 | 17.04 | 0.766 |
| near: MiFID best execution (COBS, not indexed) | 0.0325 | 15.51 | 0.678 |
| near: invented rule "DISP 9.4.2R" | 0.0323 | 16.79 | 0.702 |
| out: vegetarian lasagne recipe | 0.0258 | 7.11 | 0.529 |
| out: reverse a list in Python | **0.0333** | 7.98 | 0.524 |

The off-topic Python question gets the **highest** hybrid score of all six. A threshold on it would be close to random.

## Decision
Every `Hit` carries both `score` (engine, for ranking only) and `cosine` = exact cos(query, chunk). The cosine is computed locally from the embedding cache: the index doesn't return vectors (D-007). The guard signal is `top_cosine(hits)`, the best cosine among the returned top-k. The query is embedded in every mode, including bm25, so E4's retrieval variants don't change the guard's input scale. Query embeddings are cached (`*.queries.jsonl`), so repeated eval runs cost nothing.

## Consequences
- The signal responds to exclusion as the counterfactual design needs. "Final response to a complaint": top cosine 0.668, then 0.565 with section DISP 1.6 excluded (about the off-topic level).
- The near-domain gap is small (0.68–0.70 vs 0.75–0.77 on the vector scale above). A pure similarity guard will likely struggle on near-domain and counterfactual canaries, as H3 predicts. This is a prediction to test, not a reason to change the signal.
- The cosine is over the top-k *after* fusion. If hybrid ranking pushes the best-matching chunk out of the top-k, the signal underestimates. Noted for E4: in the probe, the best-cosine chunk (DISP 1.6.2R) ranked 3rd under RRF.
- Deployment needs the corpus embedding cache next to the app (~10 MB jsonl). Acceptable.

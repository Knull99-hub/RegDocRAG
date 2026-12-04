# D-007: Index vector storage (float16, not stored)
Date: 2026-12-04 · Status: accepted

## Context
The Azure AI Search Free tier allows **50 MB** of storage and 3 indexes per service (D-006). The first index used float32 vectors (`Collection(Edm.Single)`, the default) with the retrievable copy stored. Measured on a clean build of 1,170 chunks (387,248 tokens):

| Schema | Storage | of which vector index | Share of 50 MB |
|---|---|---|---|
| float32, stored (default) | **46.4 MB** | 21.8 MB | 93% |
| float16, `stored=False` | **16.8 MB** | 11.0 MB | 34% |

My pre-build estimate (~9 MB) only counted raw vectors (1,170 × 1,536 × 4 B ≈ 7.2 MB). It missed HNSW graph overhead and the second, retrievable copy of every vector. At 93% there was no room for the fixed-chunking index E4 needs (P5.1), and any corpus growth would have failed the upload.

## Options
1. **float16 + not stored** (chosen): halves vector bytes, drops the duplicate copy. float16 keeps ~3 significant digits; cosine rankings of 1,536-dim unit vectors are effectively unchanged.
2. Scalar (int8) or binary quantization: smaller HNSW, but rescoring needs the originals kept (more storage), or else there's a measurable recall loss. More moving parts for no need at this size.
3. Basic tier (~£60/month): breaks the budget (£40 total).
4. Fewer/larger chunks: changes the retrieval experiment to fit the infra. Rejected.

## Decision
`embedding` is `Collection(Edm.Half)`, `stored=False`, `hidden=True`; HNSW cosine (m=4, efConstruction=400, efSearch=500). Vectors can't be read back from the index. The local cache (`data/processed/embeddings/<deployment>.jsonl`, float32, keyed by sha256 of the text) is the source of truth, so rebuilds cost nothing.

## Consequences
- Room for the E4 fixed-chunking index (~17 MB more) inside one Free service: two indexes ≈ 34 MB.
- All configs in E1–E5 use the same float16 index, so comparisons are unaffected. Absolute recall may differ from a float32 index by a negligible, unmeasured amount; stated as a limitation, not tested.
- `python -m regdoc.index` refuses to run against an index whose schema differs and asks for `--recreate`, so a stale float32 index can't silently persist.
- Embedding the corpus cost 387,248 tokens (exactly the tiktoken count from chunking: a free check that chunk token counts are right).

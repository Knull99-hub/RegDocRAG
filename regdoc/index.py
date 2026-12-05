"""Embed chunks and sync them into Azure AI Search.

Run: python -m regdoc.index              # create index if missing, embed (cached), upload, prune stale docs
     python -m regdoc.index --recreate   # drop and rebuild the index (needed after a schema change)

- Index schema: searchable `text` (en.microsoft analyzer, for BM25), filterable `refs` collection
  (used to exclude provisions for counterfactual canaries, D-001), filterable source/module/section,
  and a 1,536-dim `embedding` field (HNSW, cosine, float16, not stored: Free-tier size, D-007).
- Embedding cache: data/processed/embeddings/<deployment>.jsonl, keyed by sha256 of the exact text,
  vectors stored as base64 float32. Re-running after a re-chunk only embeds chunks whose text changed.
- Sync: upload (merge-or-upload) every chunk, then delete index docs whose id is no longer produced
  by the chunker, so the index always equals chunks.jsonl.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from regdoc.chunking import Chunk, load_chunks
from regdoc.config import DATA_PROCESSED, get_settings, load_config

EMBED_DIMS = 1536
EMBED_BATCH = 64
UPLOAD_BATCH = 100
VECTOR_PROFILE = "vprofile"
HNSW_CONFIG = "hnsw"


# ---- Embedding cache -----------------------------------------------------------------------


def text_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class EmbeddingCache:
    """Append-only jsonl: {"k": sha256(text), "v": base64(float32[dims])}. Exact round-trip."""

    def __init__(self, path: Path):
        self.path = path
        self._mem: dict[str, list[float]] = {}
        if path.exists():
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        rec = json.loads(line)
                        self._mem[rec["k"]] = np.frombuffer(base64.b64decode(rec["v"]), dtype=np.float32).tolist()

    def get(self, text: str) -> list[float] | None:
        return self._mem.get(text_key(text))

    def put_many(self, texts: Sequence[str], vectors: Sequence[Sequence[float]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            for t, v in zip(texts, vectors, strict=True):
                arr = np.asarray(v, dtype=np.float32)
                k = text_key(t)
                self._mem[k] = arr.tolist()
                f.write(json.dumps({"k": k, "v": base64.b64encode(arr.tobytes()).decode("ascii")}) + "\n")

    def items(self):
        return self._mem.items()

    def __len__(self) -> int:
        return len(self._mem)


EmbedFn = Callable[[list[str]], tuple[list[list[float]], int]]  # texts -> (vectors, tokens used)


def azure_embed_fn(deployment: str) -> EmbedFn:
    from regdoc.azure_clients import openai_client

    client = openai_client()

    def embed(texts: list[str]) -> tuple[list[list[float]], int]:
        r = client.embeddings.create(model=deployment, input=texts)
        vecs = [d.embedding for d in sorted(r.data, key=lambda d: d.index)]
        return vecs, r.usage.total_tokens

    return embed


def embed_all(texts: Sequence[str], embed: EmbedFn, cache: EmbeddingCache, batch: int = EMBED_BATCH,
              verbose: bool = True):
    """Vectors for all texts, calling `embed` only for cache misses. Returns (vectors, stats)."""
    todo = list(dict.fromkeys(t for t in texts if cache.get(t) is None))
    tokens = calls = 0
    for i in range(0, len(todo), batch):
        part = todo[i : i + batch]
        vecs, used = embed(part)
        if len(vecs) != len(part) or any(len(v) != EMBED_DIMS for v in vecs):
            raise ValueError(f"Embedding API returned {len(vecs)} vectors for {len(part)} texts, or wrong dims")
        cache.put_many(part, vecs)
        tokens += used
        calls += 1
        if verbose:
            print(f"  embedded {min(i + batch, len(todo))}/{len(todo)}")
    vectors = [cache.get(t) for t in texts]
    return vectors, {"embedded": len(todo), "cached": len(texts) - len(todo), "calls": calls, "tokens": tokens}


# ---- Index schema --------------------------------------------------------------------------


def build_index(name: str):
    from azure.search.documents.indexes.models import (
        HnswAlgorithmConfiguration,
        HnswParameters,
        SearchableField,
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SimpleField,
        VectorSearch,
        VectorSearchAlgorithmMetric,
        VectorSearchProfile,
    )

    S = SearchFieldDataType.String
    fields = [
        SimpleField(name="id", type=S, key=True, filterable=True),
        SearchableField(name="text", type=S, analyzer_name="en.microsoft"),
        SearchField(name="refs", type=SearchFieldDataType.Collection(S), searchable=True, filterable=True,
                    facetable=False),
        SimpleField(name="source_id", type=S, filterable=True, facetable=True),
        SimpleField(name="module", type=S, filterable=True, facetable=True),
        SimpleField(name="chapter", type=S, filterable=True),
        SimpleField(name="section", type=S, filterable=True),
        SimpleField(name="url", type=S),
        SimpleField(name="download_date", type=S, filterable=True),
        SimpleField(name="part", type=S),
        SimpleField(name="n_tokens", type=SearchFieldDataType.Int32, filterable=True),
        # float16 + stored=False: measured 46.4 MB -> see D-007. Vectors stay searchable; the local
        # cache is the source of truth if they are ever needed again.
        SearchField(name="embedding", type=SearchFieldDataType.Collection(SearchFieldDataType.HALF),
                    searchable=True, hidden=True, stored=False, vector_search_dimensions=EMBED_DIMS,
                    vector_search_profile_name=VECTOR_PROFILE),
    ]
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name=HNSW_CONFIG, parameters=HnswParameters(
            metric=VectorSearchAlgorithmMetric.COSINE, m=4, ef_construction=400, ef_search=500))],
        profiles=[VectorSearchProfile(name=VECTOR_PROFILE, algorithm_configuration_name=HNSW_CONFIG)],
    )
    return SearchIndex(name=name, fields=fields, vector_search=vector_search)


def schema_signature(index) -> list[tuple]:
    """Comparable summary of an index's fields (name, type, key, filterable, searchable, stored, dims)."""
    return sorted(
        (f.name, str(f.type), bool(f.key), bool(f.filterable), bool(f.searchable), f.stored is not False,
         f.vector_search_dimensions)
        for f in index.fields
    )


def to_document(c: Chunk, vector: list[float]) -> dict:
    return {
        "id": c.id, "text": c.text, "refs": c.refs, "source_id": c.source_id, "module": c.module,
        "chapter": c.chapter, "section": c.section, "url": c.url, "download_date": c.download_date,
        "part": c.part, "n_tokens": c.n_tokens, "embedding": vector,
    }


def stale_ids(existing: set[str], current: set[str]) -> list[str]:
    return sorted(existing - current)


# ---- Sync ----------------------------------------------------------------------------------


def ensure_index(index_client, name: str, recreate: bool) -> str:
    from azure.core.exceptions import ResourceNotFoundError

    wanted = build_index(name)
    try:
        existing = index_client.get_index(name)
    except ResourceNotFoundError:
        existing = None
    if existing is not None and recreate:
        index_client.delete_index(name)
        existing = None
    if existing is None:
        index_client.create_index(wanted)
        return "created"
    if schema_signature(existing) != schema_signature(wanted):
        raise RuntimeError(f"Index '{name}' exists with a different schema: rerun with --recreate")
    return "exists"


def upload(search, docs: list[dict]) -> None:
    for i in range(0, len(docs), UPLOAD_BATCH):
        results = search.merge_or_upload_documents(documents=docs[i : i + UPLOAD_BATCH])
        failed = [r.key for r in results if not r.succeeded]
        if failed:
            raise RuntimeError(f"Upload failed for {len(failed)} docs, e.g. {failed[:3]}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Embed chunks and sync Azure AI Search")
    ap.add_argument("--recreate", action="store_true", help="drop and rebuild the index")
    args = ap.parse_args(argv)

    from regdoc.azure_clients import search_client, search_index_client

    s = get_settings()
    cfg = load_config()
    chunks = load_chunks()
    print(f"{len(chunks)} chunks from {DATA_PROCESSED / 'chunks.jsonl'}")

    cache = EmbeddingCache(DATA_PROCESSED / "embeddings" / f"{s.azure_openai_embed_deployment}.jsonl")
    vectors, st = embed_all([c.text for c in chunks], azure_embed_fn(s.azure_openai_embed_deployment), cache)
    price = cfg.cost.prices_gbp_per_million.get("embedding")
    cost = f"£{st['tokens'] * price / 1e6:.4f}" if price is not None else "price not set (P0.20)"
    print(f"embeddings: {st['embedded']} new ({st['tokens']:,} tokens, {st['calls']} calls, {cost}), "
          f"{st['cached']} cached")

    index_client = search_index_client()
    status = ensure_index(index_client, s.azure_search_index, args.recreate)
    print(f"index '{s.azure_search_index}': {status}")

    search = search_client()
    upload(search, [to_document(c, v) for c, v in zip(chunks, vectors, strict=True)])
    existing = {d["id"] for d in search.search(search_text="*", select=["id"], include_total_count=True)}
    stale = stale_ids(existing, {c.id for c in chunks})
    if stale:
        search.delete_documents(documents=[{"id": i} for i in stale])
    print(f"uploaded {len(chunks)} docs, deleted {len(stale)} stale")

    stats = index_client.get_index_statistics(s.azure_search_index)
    get = stats.get if isinstance(stats, dict) else lambda k, d=None: getattr(stats, k, d)
    mb = lambda key: (get(key) or 0) / 1e6  # noqa: E731
    print(f"index stats (may lag ~1 min): {get('document_count')} docs, "
          f"storage {mb('storage_size'):.1f} MB, vectors {mb('vector_index_size'):.1f} MB (Free tier limit 50 MB)")


if __name__ == "__main__":
    main()

"""Retrieval: bm25 | vector | hybrid (RRF in Azure AI Search). Rerank arrives in Phase 5 (E4).

Two scores per hit (D-008):
- `score`: the engine's ranking score. Mode-specific and, for hybrid, rank-based (RRF): an
  off-topic question can score higher than an in-domain one, so it is never used as a guard signal.
- `cosine`: exact cosine(query, chunk), computed locally from the embedding cache (the index
  stores no retrievable vectors, D-007). Comparable across modes and queries; this is what the
  score_threshold and conformal guards read via `top_cosine(hits)`.

`exclude_refs` / `exclude_sections` (counterfactual canaries, D-001): an OData pre-filter drops
every chunk containing any excluded ref, so no rebuild per item. Section ids ('DISP 1.6') expand to
all corpus refs in that section: sibling provisions often restate the excluded rule (see P2.9).

CLI: python -m regdoc.retrieve "question" [--mode hybrid] [--k 5] [--exclude "DISP 1.6.2R" ...]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, fields
from functools import lru_cache

import numpy as np

from regdoc.chunking import Chunk
from regdoc.config import DATA_PROCESSED, get_settings
from regdoc.index import EmbeddingCache, azure_embed_fn, embed_all, text_key
from regdoc.refs import section_of

MODES = ("bm25", "vector", "hybrid")
HYBRID_KNN = 50  # vector candidates fed into RRF; Azure's BM25 side also contributes up to 50
CHUNK_FIELDS = [f.name for f in fields(Chunk)]
_SIMPLE_QUERY_SPECIALS = set('+-&|!(){}[]^"~*?:\\/')


@dataclass
class Hit:
    chunk: Chunk
    score: float   # engine score (mode-specific; RRF for hybrid)
    rank: int      # 1-based
    cosine: float  # cosine(query, chunk), comparable across modes


def top_cosine(hits: list[Hit]) -> float:
    """Guard signal: best query-chunk similarity among the hits (0.0 if nothing was retrieved)."""
    return max((h.cosine for h in hits), default=0.0)


# ---- Query building ------------------------------------------------------------------------


def escape_query(text: str) -> str:
    """Escape Lucene simple-syntax operators so a question like 'non-advised -> ?' is plain text."""
    return "".join("\\" + ch if ch in _SIMPLE_QUERY_SPECIALS else ch for ch in text)


def _odata_in(field: str, values: list[str]) -> str:
    for v in values:
        if "|" in v:
            raise ValueError(f"Value contains the '|' delimiter: {v!r}")
    joined = "|".join(v.replace("'", "''") for v in values)
    return f"search.in({field}, '{joined}', '|')"


def _section_or_none(ref: str) -> str | None:
    try:
        return section_of(ref)
    except (ValueError, AssertionError, TypeError):  # Annex/Sch/TP ids have no section (refs.py)
        return None


def expand_sections(sections: list[str], corpus_refs) -> list[str]:
    """Section ids ('DISP 1.6', 'FG22/5 7') -> every corpus ref inside them."""
    wanted = {" ".join(s.split()) for s in sections}
    out = sorted({r for r in corpus_refs if _section_or_none(r) in wanted})
    missing = wanted - {_section_or_none(r) for r in out}
    if missing:
        raise ValueError(f"No corpus refs in section(s) {sorted(missing)}")
    return out


@lru_cache(maxsize=1)
def _corpus_refs() -> frozenset[str]:
    from regdoc.chunking import load_chunks

    return frozenset(r for c in load_chunks() for r in c.refs)


def exclusion_filter(refs: list[str] | None = None) -> str | None:
    if not refs:
        return None
    return f"not refs/any(r: {_odata_in('r', sorted(set(refs)))})"


def search_kwargs(question: str, qvec: list[float], mode: str, top_k: int, filt: str | None) -> dict:
    from azure.search.documents.models import VectorizedQuery

    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    kw: dict = {"top": top_k, "filter": filt, "select": CHUNK_FIELDS}
    if mode in ("bm25", "hybrid"):
        kw["search_text"] = escape_query(question)
    else:
        kw["search_text"] = None
    if mode in ("vector", "hybrid"):
        k = top_k if mode == "vector" else max(top_k, HYBRID_KNN)
        kw["vector_queries"] = [VectorizedQuery(vector=qvec, k_nearest_neighbors=k, fields="embedding")]
        kw["vector_filter_mode"] = "preFilter"  # filter before kNN, so exclusions never shrink the result
    return kw


# ---- Vectors -------------------------------------------------------------------------------


class Vectors:
    """Unit-normalised chunk vectors keyed by sha256(text), from the indexer's cache."""

    def __init__(self, cache: EmbeddingCache):
        self._by_key = {k: _unit(v) for k, v in cache.items()}

    def cosine(self, q: np.ndarray, text: str) -> float:
        v = self._by_key.get(text_key(text))
        if v is None:
            raise KeyError("Chunk text has no cached embedding: rerun `python -m regdoc.index`")
        return float(q @ v)


def _unit(v) -> np.ndarray:
    a = np.asarray(v, dtype=np.float32)
    return a / (np.linalg.norm(a) or 1.0)


def _embeddings_dir():
    return DATA_PROCESSED / "embeddings"


@lru_cache(maxsize=1)
def _default_vectors() -> Vectors:
    dep = get_settings().azure_openai_embed_deployment
    return Vectors(EmbeddingCache(_embeddings_dir() / f"{dep}.jsonl"))


@lru_cache(maxsize=1)
def _query_cache() -> EmbeddingCache:
    # Eval runs ask the same questions many times; cache their embeddings too.
    dep = get_settings().azure_openai_embed_deployment
    return EmbeddingCache(_embeddings_dir() / f"{dep}.queries.jsonl")


def embed_query(question: str, embed=None, cache: EmbeddingCache | None = None) -> list[float]:
    cache = cache if cache is not None else _query_cache()
    embed = embed or azure_embed_fn(get_settings().azure_openai_embed_deployment)
    vecs, _ = embed_all([question], embed, cache, verbose=False)
    return vecs[0]


# ---- Retrieve ------------------------------------------------------------------------------


def to_hits(results, q: np.ndarray, vectors: Vectors) -> list[Hit]:
    hits = []
    for i, doc in enumerate(results, start=1):
        chunk = Chunk(**{f: doc[f] for f in CHUNK_FIELDS})
        hits.append(Hit(chunk=chunk, score=float(doc["@search.score"]), rank=i, cosine=vectors.cosine(q, chunk.text)))
    return hits


def retrieve(
    question: str,
    mode: str = "hybrid",
    top_k: int = 5,
    rerank: str = "none",
    exclude_refs: list[str] | None = None,
    exclude_sections: list[str] | None = None,
    *,
    search=None,
    embed=None,
    vectors: Vectors | None = None,
    query_cache: EmbeddingCache | None = None,
) -> list[Hit]:
    """Top-k chunks for `question`. The query is always embedded (even for bm25) so every mode
    reports the same `cosine` guard signal; E4 can then vary retrieval without changing the guard."""
    if rerank != "none":
        raise NotImplementedError("Reranking arrives with E4 (Phase 5, D-002)")
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    if search is None:
        from regdoc.azure_clients import search_client

        search = search_client()
    excluded = list(exclude_refs or [])
    if exclude_sections:
        excluded += expand_sections(exclude_sections, _corpus_refs())
    qvec = embed_query(question, embed, query_cache)
    kw = search_kwargs(question, qvec, mode, top_k, exclusion_filter(excluded))
    return to_hits(search.search(**kw), _unit(qvec), vectors or _default_vectors())


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Retrieve chunks for a question")
    ap.add_argument("question")
    ap.add_argument("--mode", choices=MODES, default="hybrid")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--exclude", nargs="*", default=[], help="refs to exclude, e.g. 'DISP 1.6.2R'")
    ap.add_argument("--exclude-section", nargs="*", default=[], help="sections to exclude, e.g. 'DISP 1.6'")
    args = ap.parse_args(argv)

    hits = retrieve(args.question, args.mode, args.k, exclude_refs=args.exclude,
                    exclude_sections=args.exclude_section)
    print(f"top cosine {top_cosine(hits):.3f}")
    for h in hits:
        refs = ", ".join(h.chunk.refs[:4]) + (" …" if len(h.chunk.refs) > 4 else "")
        print(f"{h.rank}. cos {h.cosine:.3f}  score {h.score:.4f}  [{refs}]")
        print(f"   {h.chunk.text[:160].replace(chr(10), ' ')}")
        print(f"   {h.chunk.url}")


if __name__ == "__main__":
    main()

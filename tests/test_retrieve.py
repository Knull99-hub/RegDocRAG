import random
from dataclasses import asdict

import numpy as np
import pytest

from regdoc.chunking import Chunk
from regdoc.index import EMBED_DIMS, EmbeddingCache
from regdoc.retrieve import (
    HYBRID_KNN,
    Vectors,
    escape_query,
    exclusion_filter,
    expand_sections,
    retrieve,
    top_cosine,
)


def unit(i: int) -> list[float]:
    v = np.zeros(EMBED_DIMS, dtype=np.float32)
    v[i] = 1.0
    return v.tolist()


def chunk(cid: str, text: str, refs: list[str]) -> Chunk:
    return Chunk(id=cid, text=text, refs=refs, source_id="DISP", module="DISP", chapter="DISP 1",
                 section="DISP 1.6 Complaints time limit rules", url="u", download_date="d", n_tokens=3)


class FakeSearch:
    def __init__(self, docs):
        self.docs, self.kwargs = docs, None

    def search(self, **kw):
        self.kwargs = kw
        return iter(self.docs)


@pytest.fixture
def setup(tmp_path):
    chunks = [chunk("a", "alpha text", ["DISP 1.6.2R"]), chunk("b", "beta text", ["DISP 1.6.4R"])]
    corpus = EmbeddingCache(tmp_path / "c.jsonl")
    corpus.put_many(["alpha text", "beta text"], [unit(0), unit(1)])
    docs = [{**asdict(c), "@search.score": s} for c, s in zip(chunks, [0.033, 0.031], strict=True)]
    qcache = EmbeddingCache(tmp_path / "q.jsonl")
    calls = []

    def embed(texts):
        calls.append(texts)
        q = np.array(unit(0)) * 0.8 + np.array(unit(1)) * 0.6  # cos 0.8 with a, 0.6 with b
        return [q.tolist() for _ in texts], 1

    return dict(search=FakeSearch(docs), embed=embed, vectors=Vectors(corpus), query_cache=qcache), calls


def test_hybrid_returns_ranked_hits_with_local_cosine(setup):
    deps, _ = setup
    hits = retrieve("q", mode="hybrid", top_k=2, **deps)
    assert [h.chunk.id for h in hits] == ["a", "b"]
    assert [h.rank for h in hits] == [1, 2]
    assert [round(h.cosine, 3) for h in hits] == [0.8, 0.6]
    assert hits[0].score == pytest.approx(0.033)
    assert top_cosine(hits) == pytest.approx(0.8)
    kw = deps["search"].kwargs
    assert kw["search_text"] == "q" and kw["vector_queries"][0].k_nearest_neighbors == HYBRID_KNN
    assert kw["vector_filter_mode"] == "preFilter" and kw["filter"] is None


@pytest.mark.parametrize("mode,has_text,has_vec", [("bm25", True, False), ("vector", False, True)])
def test_modes_build_the_right_query(setup, mode, has_text, has_vec):
    deps, _ = setup
    retrieve("q", mode=mode, top_k=2, **deps)
    kw = deps["search"].kwargs
    assert (kw["search_text"] is not None) == has_text
    assert ("vector_queries" in kw) == has_vec


def test_query_embedding_is_cached(setup):
    deps, calls = setup
    retrieve("same question", **deps)
    retrieve("same question", **deps)
    assert len(calls) == 1


def test_exclude_refs_becomes_prefilter(setup):
    deps, _ = setup
    retrieve("q", exclude_refs=["DISP 1.6.2R", "DISP 1.6.2R"], **deps)
    assert deps["search"].kwargs["filter"] == "not refs/any(r: search.in(r, 'DISP 1.6.2R', '|'))"


def test_exclusion_filter_escaping_and_delimiter():
    assert exclusion_filter([]) is None
    assert exclusion_filter(["O'Brien R"]) == "not refs/any(r: search.in(r, 'O''Brien R', '|'))"
    with pytest.raises(ValueError):
        exclusion_filter(["a|b"])


def test_expand_sections_skips_annex_ids_and_rejects_unknown():
    corpus = ["DISP 1.6.1R", "DISP 1.6.2AR", "DISP 1.7.1R", "DISP 1 Annex 1", "FG22/5 7.1", "FG22/5 7.2"]
    assert expand_sections(["DISP 1.6"], corpus) == ["DISP 1.6.1R", "DISP 1.6.2AR"]
    assert expand_sections(["FG22/5 7"], corpus) == ["FG22/5 7.1", "FG22/5 7.2"]
    with pytest.raises(ValueError):
        expand_sections(["DISP 9.9"], corpus)


def test_escape_query_neutralises_operators():
    assert escape_query("non-advised (A|B)?") == "non\\-advised \\(A\\|B\\)\\?"
    assert escape_query("DISP 1.6.2R") == "DISP 1.6.2R"


def test_rerank_and_bad_args_rejected(setup):
    deps, _ = setup
    with pytest.raises(NotImplementedError):
        retrieve("q", rerank="llm", **deps)
    with pytest.raises(ValueError):
        retrieve("q", mode="fuzzy", **deps)


def test_missing_vector_is_a_clear_error(tmp_path):
    with pytest.raises(KeyError, match="regdoc.index"):
        Vectors(EmbeddingCache(tmp_path / "e.jsonl")).cosine(np.ones(EMBED_DIMS), "unknown")


@pytest.mark.azure
def test_live_excluded_refs_never_returned():
    """Counterfactual guarantee on the real index: query with a chunk's own text, exclude its refs
    (or its whole section); no returned hit may contain an excluded ref."""
    from regdoc.chunking import load_chunks
    from regdoc.retrieve import _section_or_none

    chunks = [c for c in load_chunks() if c.refs]
    sample = random.Random(42).sample(chunks, 20)
    self_found = 0
    for c in sample:
        query = c.text[:500]
        self_found += c.id in [h.chunk.id for h in retrieve(query, top_k=5)]
        hits = retrieve(query, top_k=5, exclude_refs=c.refs)
        assert len(hits) == 5
        assert not any(set(h.chunk.refs) & set(c.refs) for h in hits), c.id
    assert self_found >= 18  # sanity: unfiltered, a chunk's own text should retrieve it

    c = next(x for x in chunks if x.module == "DISP" and _section_or_none(x.refs[0]))
    sec = _section_or_none(c.refs[0])
    hits = retrieve(c.text[:500], top_k=5, exclude_sections=[sec])
    assert len(hits) == 5
    assert all(_section_or_none(r) != sec for h in hits for r in h.chunk.refs)

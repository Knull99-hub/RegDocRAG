import numpy as np
import pytest

from regdoc.chunking import Chunk
from regdoc.index import (
    EMBED_DIMS,
    VECTOR_PROFILE,
    EmbeddingCache,
    build_index,
    embed_all,
    schema_signature,
    stale_ids,
    to_document,
)


def vec(seed: float) -> list[float]:
    return list(np.full(EMBED_DIMS, seed, dtype=np.float32))


class FakeEmbed:
    def __init__(self):
        self.calls: list[list[str]] = []

    def __call__(self, texts):
        self.calls.append(list(texts))
        return [vec(len(t) / 100) for t in texts], 10 * len(texts)


def test_cache_round_trip_is_exact(tmp_path):
    p = tmp_path / "emb.jsonl"
    v = list(np.random.default_rng(0).standard_normal(EMBED_DIMS).astype(np.float32))
    EmbeddingCache(p).put_many(["hello"], [v])
    reloaded = EmbeddingCache(p)
    assert len(reloaded) == 1
    assert reloaded.get("hello") == [float(x) for x in v]
    assert reloaded.get("other") is None


def test_embed_all_only_calls_api_for_misses_and_dedupes(tmp_path):
    cache = EmbeddingCache(tmp_path / "emb.jsonl")
    fake = FakeEmbed()
    vecs, st = embed_all(["a", "bb", "a"], fake, cache, batch=1)
    assert fake.calls == [["a"], ["bb"]]  # duplicate "a" embedded once
    assert st == {"embedded": 2, "cached": 1, "calls": 2, "tokens": 20}
    assert vecs[0] == vecs[2]

    fake2 = FakeEmbed()
    _, st2 = embed_all(["a", "bb", "ccc"], fake2, EmbeddingCache(tmp_path / "emb.jsonl"), batch=8)
    assert fake2.calls == [["ccc"]]  # cache survived a reload
    assert st2["cached"] == 2


def test_embed_all_rejects_wrong_dims(tmp_path):
    def bad(texts):
        return [[0.0] * 3 for _ in texts], 1

    with pytest.raises(ValueError):
        embed_all(["x"], bad, EmbeddingCache(tmp_path / "e.jsonl"))


def test_schema_has_filterable_refs_and_vector_field():
    idx = build_index("t")
    f = {x.name: x for x in idx.fields}
    assert f["id"].key
    assert f["refs"].filterable and "Collection" in str(f["refs"].type)
    assert f["embedding"].vector_search_dimensions == EMBED_DIMS
    assert f["embedding"].vector_search_profile_name == VECTOR_PROFILE
    assert schema_signature(idx) == schema_signature(build_index("t"))


def test_vectors_are_half_precision_and_not_stored():
    """Free-tier budget (D-007): a float32 stored copy measured 46.4 MB of the 50 MB cap."""
    emb = next(x for x in build_index("t").fields if x.name == "embedding")
    assert "Edm.Half" in str(emb.type)
    assert emb.stored is False


def test_document_matches_schema_fields():
    c = Chunk(id="PRIN_2A-abc", text="t", refs=["PRIN 2A.1.1R"], source_id="PRIN_2A", module="PRIN",
              chapter="2A", section="2A.1", url="u", download_date="2026-12-03", n_tokens=5, part="")
    doc = to_document(c, vec(0.1))
    assert set(doc) == {x.name for x in build_index("t").fields}


def test_stale_ids():
    assert stale_ids({"a", "b", "c"}, {"b", "c", "d"}) == ["a"]
    assert stale_ids(set(), {"x"}) == []

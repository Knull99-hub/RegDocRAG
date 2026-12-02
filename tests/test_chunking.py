import pytest

from regdoc.chunking import chunk, chunk_section_aware, n_tokens, split_long
from regdoc.ingest.parse import Provision


def prov(ref, text, section="X 1.1 Sec", sub="", source="X", chapter="X 1 Chap"):
    return Provision(ref=ref, source_id=source, module="X", kind="rule", chapter=chapter, section=section,
                     subsection=sub, text=text, url=f"https://h/{ref}")


SHORT = "A firm must treat customers fairly."


def test_groups_same_section_with_header_and_inline_refs():
    chunks = chunk_section_aware([prov("X 1.1.1R", SHORT), prov("X 1.1.2G", SHORT)], max_tokens=200)
    assert len(chunks) == 1
    c = chunks[0]
    assert c.refs == ["X 1.1.1R", "X 1.1.2G"]
    assert c.text == f"X 1 Chap | X 1.1 Sec\n\n[X 1.1.1R] {SHORT}\n\n[X 1.1.2G] {SHORT}"
    assert c.url == "https://h/X 1.1.1R" and c.n_tokens == n_tokens(c.text)


def test_never_spans_sections_and_respects_budget():
    ps = [prov(f"X 1.1.{i}R", SHORT) for i in range(1, 30)] + [prov("X 1.2.1R", SHORT, section="X 1.2 Other")]
    chunks = chunk_section_aware(ps, max_tokens=80)
    assert all(c.n_tokens <= 80 for c in chunks)
    assert chunks[-1].refs == ["X 1.2.1R"]
    assert [r for c in chunks for r in c.refs] == [p.ref for p in ps]  # complete, in order, no duplicates


def test_subsection_break_only_once_chunk_is_big_enough():
    a = [prov("X 1.1.1R", SHORT, sub="First"), prov("X 1.1.2R", SHORT, sub="Second")]
    assert len(chunk_section_aware(a, max_tokens=400, subsection_break_tokens=150)) == 1  # small: keep together
    assert len(chunk_section_aware(a, max_tokens=400, subsection_break_tokens=5)) == 2    # big enough: break
    merged = chunk_section_aware(a, max_tokens=400, subsection_break_tokens=150)[0]
    assert merged.text.startswith("X 1 Chap | X 1.1 Sec | First / Second\n\n")


def test_long_provision_split_on_lines_with_ref_repeated():
    rows = "\n".join(f"{i} | row {i} of the transitional table with some words" for i in range(60))
    p = prov("X TP 1", rows)
    texts = split_long(p, max_tokens=120)
    assert len(texts) > 1
    assert all(n_tokens(t) <= 120 for t in texts)
    assert all(f"[X TP 1] (part {i}/{len(texts)}) " in t for i, t in enumerate(texts, 1))
    body = "\n".join(t.split(") ", 1)[1] for t in texts)
    assert all(f"{i} | row {i} of" in body for i in range(60))  # nothing lost, rows intact


def test_split_falls_back_to_sentences_then_tokens():
    one_line = " ".join(f"Sentence number {i} says something about credit." for i in range(80))
    assert all(n_tokens(t) <= 100 for t in split_long(prov("X 1.1.1R", one_line), max_tokens=100))
    no_breaks = "word" * 2000  # no lines, no sentences
    assert all(n_tokens(t) <= 100 for t in split_long(prov("X 1.1.1R", no_breaks), max_tokens=100))


def test_split_parts_get_their_own_chunks_between_neighbours():
    long_text = "\n".join(["long line of text here"] * 80)
    ps = [prov("X 1.1.1R", SHORT), prov("X 1.1.2R", long_text), prov("X 1.1.3R", SHORT)]
    chunks = chunk_section_aware(ps, max_tokens=100)
    assert chunks[0].refs == ["X 1.1.1R"] and chunks[-1].refs == ["X 1.1.3R"]
    middle = chunks[1:-1]
    assert all(c.refs == ["X 1.1.2R"] and c.part for c in middle)
    assert len({c.id for c in chunks}) == len(chunks)


def test_ids_are_deterministic():
    ps = [prov("X 1.1.1R", SHORT), prov("X 1.1.2R", SHORT)]
    assert [c.id for c in chunk(ps)] == [c.id for c in chunk(ps)]
    assert chunk(ps)[0].id.startswith("X-")


def test_fixed_strategy_not_yet_implemented():
    with pytest.raises(NotImplementedError):
        chunk([prov("X 1.1.1R", SHORT)], strategy="fixed")

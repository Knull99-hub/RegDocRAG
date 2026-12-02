"""Provisions -> retrieval chunks (data/processed/chunks.jsonl).

Run: python -m regdoc.chunking

section_aware (default):
  - Consecutive provisions of the same section are packed into one chunk up to max_tokens
    (cl100k tokens, header included). A chunk never spans two sections. Inside a section, a
    sub-heading change starts a new chunk once the current one has >= subsection_break_tokens.
  - Every chunk starts with a breadcrumb header (chapter | section | sub-heading) and every
    provision inside it is prefixed with its citable ref: '[PRIN 2A.2.1R] A firm must ...'.
    The header helps retrieval; the inline refs let the model cite exactly.
  - A provision longer than the budget is split on line boundaries (then sentences, then
    tokens as a last resort) into parts that each repeat the ref: '[CONC TP 5] (part 2/3) ...'.
    Table rows are lines, so tables split between rows, never inside a cell.
  - No overlap: provisions are natural units, so overlap would only duplicate text.
  - Trade-off: grouping means excluding one ref for a counterfactual canary (D-001) also
    removes its neighbours in that chunk. That only makes the canary more unanswerable;
    it never leaks the answer.
fixed: plain token windows over each source's text, ignoring structure (E4 ablation, Phase 5).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

from regdoc.config import DATA_PROCESSED, load_config
from regdoc.ingest.parse import Provision, load_provisions

SENTENCE_END = re.compile(r"(?<=[.;:?!])\s+")


@lru_cache(maxsize=1)
def _encoder():
    import tiktoken

    return tiktoken.get_encoding("cl100k_base")  # tokenizer of text-embedding-3-*


def n_tokens(text: str) -> int:
    return len(_encoder().encode(text))


@dataclass
class Chunk:
    id: str
    text: str
    refs: list[str] = field(default_factory=list)
    source_id: str = ""
    module: str = ""
    chapter: str = ""
    section: str = ""
    url: str = ""                 # link of the first provision in the chunk
    download_date: str = ""
    n_tokens: int = 0
    part: str = ""                # '2/3' when a long provision was split, else ''


def header_for(group: list[Provision]) -> str:
    first = group[0]
    parts = [first.chapter]
    if first.section and first.section != first.chapter:
        parts.append(first.section)
    subs = list(dict.fromkeys(p.subsection for p in group if p.subsection))
    if subs:
        parts.append(" / ".join(subs))
    return " | ".join(parts)


def block(p: Provision) -> str:
    return f"[{p.ref}] {p.text}"


def render(group: list[Provision]) -> str:
    return header_for(group) + "\n\n" + "\n\n".join(block(p) for p in group)


def _units(text: str, budget: int) -> list[str]:
    """Pieces of text that each fit the budget: lines, else sentences, else token windows."""
    out: list[str] = []
    for line in text.splitlines():
        if n_tokens(line) <= budget:
            out.append(line)
            continue
        for sent in SENTENCE_END.split(line):
            if n_tokens(sent) <= budget:
                out.append(sent)
            else:
                toks = _encoder().encode(sent)
                out += [_encoder().decode(toks[i : i + budget]) for i in range(0, len(toks), budget)]
    return out


def split_long(p: Provision, max_tokens: int) -> list[str]:
    """Split one oversized provision into chunk texts, each <= max_tokens, ref repeated."""
    header = header_for([p])
    overhead = n_tokens(f"{header}\n\n[{p.ref}] (part 99/99) ") + 2
    budget = max_tokens - overhead
    if budget < 32:
        raise ValueError(f"max_tokens={max_tokens} too small for header of {p.ref}")
    pieces: list[str] = []
    cur: list[str] = []
    for unit in _units(p.text, budget):
        if cur and n_tokens("\n".join([*cur, unit])) > budget:
            pieces.append("\n".join(cur))
            cur = []
        cur.append(unit)
    if cur:
        pieces.append("\n".join(cur))
    n = len(pieces)
    return [f"{header}\n\n[{p.ref}] (part {i}/{n}) {piece}" for i, piece in enumerate(pieces, 1)]


def _make_chunk(text: str, group: list[Provision], part: str = "") -> Chunk:
    first = group[0]
    refs = list(dict.fromkeys(p.ref for p in group))
    digest = hashlib.sha1(f"{first.source_id}|{'|'.join(refs)}|{part}".encode()).hexdigest()[:16]
    return Chunk(
        id=f"{first.source_id}-{digest}",  # Azure Search keys allow letters, digits, _ - =
        text=text,
        refs=refs,
        source_id=first.source_id,
        module=first.module,
        chapter=first.chapter,
        section=first.section,
        url=first.url,
        download_date=first.download_date,
        n_tokens=n_tokens(text),
        part=part,
    )


def chunk_section_aware(
    provisions: Iterable[Provision], max_tokens: int = 512, subsection_break_tokens: int = 150
) -> list[Chunk]:
    chunks: list[Chunk] = []
    cur: list[Provision] = []

    def emit() -> None:
        if cur:
            chunks.append(_make_chunk(render(cur), list(cur)))
            cur.clear()

    for p in provisions:
        if cur:
            same_section = (p.source_id, p.section) == (cur[-1].source_id, cur[-1].section)
            new_sub = p.subsection != cur[-1].subsection
            if not same_section or (new_sub and n_tokens(render(cur)) >= subsection_break_tokens):
                emit()
        if n_tokens(render([p])) > max_tokens:
            emit()
            texts = split_long(p, max_tokens)
            for i, t in enumerate(texts, 1):
                chunks.append(_make_chunk(t, [p], part=f"{i}/{len(texts)}"))
            continue
        if cur and n_tokens(render([*cur, p])) > max_tokens:
            emit()
        cur.append(p)
    emit()
    return chunks


def chunk(provisions: list[Provision], strategy: str = "section_aware", max_tokens: int = 512,
          overlap: int = 64, subsection_break_tokens: int = 150) -> list[Chunk]:
    if strategy == "section_aware":
        return chunk_section_aware(provisions, max_tokens, subsection_break_tokens)
    raise NotImplementedError(f"chunking strategy {strategy!r}: 'fixed' arrives with the E4 ablations (Phase 5)")


def write_chunks(chunks: list[Chunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")


def load_chunks(path: Path = DATA_PROCESSED / "chunks.jsonl") -> list[Chunk]:
    with open(path, encoding="utf-8") as f:
        return [Chunk(**json.loads(line)) for line in f if line.strip()]


def histogram(values: list[int], edges: list[int]) -> str:
    rows = []
    for lo, hi in pairwise(edges):
        n = sum(lo <= v < hi for v in values)
        rows.append(f"  {lo:>4}-{hi - 1:<4} {n:>5} {'#' * max(1 if n else 0, round(60 * n / len(values)))}")
    return "\n".join(rows)


def main() -> None:
    cfg = load_config().chunking
    provisions = load_provisions()
    chunks = chunk(provisions, cfg.strategy, cfg.max_tokens, cfg.overlap_tokens, cfg.subsection_break_tokens)
    out = DATA_PROCESSED / "chunks.jsonl"
    write_chunks(chunks, out)
    toks = [c.n_tokens for c in chunks]
    print(f"{len(provisions)} provisions -> {len(chunks)} chunks ({cfg.strategy}, max {cfg.max_tokens}) -> {out}")
    print(f"tokens: total {sum(toks):,} | p50 {sorted(toks)[len(toks) // 2]} | max {max(toks)}")
    print(f"split provisions: {len({c.refs[0] for c in chunks if c.part})} | "
          f"chunks per source: {dict(Counter(c.source_id for c in chunks))}")
    print(histogram(toks, [0, 64, 128, 192, 256, 320, 384, 448, cfg.max_tokens + 1]))


if __name__ == "__main__":
    main()

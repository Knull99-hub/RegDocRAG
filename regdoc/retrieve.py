"""Retrieval: bm25 | vector | hybrid (RRF in Azure AI Search), optional rerank.

Phase 1 (hybrid), Phase 5 (all modes + rerank for E3).
Returns hits with the raw search score so the score_threshold / conformal guards can use it.

`exclude_refs` (counterfactual canaries, D-001): drop every chunk whose `refs` contains any
of these, via an OData filter (`not refs/any(r: search.in(r, '...'))`), so no index rebuild
is needed per item. Phase 2 verifies the exclusion really removes the answer (see PLAN 2.4).
"""

from __future__ import annotations

from dataclasses import dataclass

from regdoc.chunking import Chunk


@dataclass
class Hit:
    chunk: Chunk
    score: float
    rank: int


def retrieve(
    question: str,
    mode: str = "hybrid",
    top_k: int = 5,
    rerank: str = "none",
    exclude_refs: list[str] | None = None,
) -> list[Hit]:
    raise NotImplementedError("Phase 1")

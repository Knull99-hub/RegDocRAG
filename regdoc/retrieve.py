"""Retrieval: bm25 | vector | hybrid (RRF in Azure AI Search), optional rerank.

Phase 1 (hybrid), Phase 5 (all modes + rerank for E3).
Returns hits with the raw search score so the score_threshold guard can use it.
"""

from __future__ import annotations

from dataclasses import dataclass

from regdoc.chunking import Chunk


@dataclass
class Hit:
    chunk: Chunk
    score: float
    rank: int


def retrieve(question: str, mode: str = "hybrid", top_k: int = 5, rerank: str = "none") -> list[Hit]:
    raise NotImplementedError("Phase 1")

"""Chunking strategies (an E3 ablation axis).

Phase 1: section_aware — keep provisions whole, group consecutive provisions of the same
section up to max_tokens, prefix each chunk with "MODULE section — heading" breadcrumbs.
Phase 5: fixed — plain sliding window over the concatenated text, as the ablation baseline.
Every chunk carries: id, text, refs (list), section, module, url, download_date.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Chunk:
    id: str
    text: str
    refs: list[str] = field(default_factory=list)
    section: str = ""
    module: str = ""
    url: str = ""
    download_date: str = ""


def chunk(provisions, strategy: str = "section_aware", max_tokens: int = 512, overlap: int = 64):
    raise NotImplementedError("Phase 1 (section_aware) / Phase 5 (fixed)")

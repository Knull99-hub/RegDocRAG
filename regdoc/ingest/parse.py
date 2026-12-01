"""Turn raw HTML/PDF into structured provisions.

Phase 1. Output: data/processed/provisions.jsonl, one record per provision:
    {"ref": "PRIN 2A.2.1R", "module": "PRIN", "chapter": "2A", "section": "2A.2",
     "heading": "...", "text": "...", "url": "...", "source_id": "PRIN_2A",
     "kind": "R|G|E|...", "download_date": "YYYY-MM-DD"}
FG22/5 has no rule refs: use paragraph numbers ("FG22/5 5.12") as its ref.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Provision:
    ref: str
    module: str
    section: str
    heading: str
    text: str
    url: str
    source_id: str
    download_date: str


def parse_all() -> list[Provision]:
    raise NotImplementedError("Phase 1")

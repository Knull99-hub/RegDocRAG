"""Eval-set schema and loader. Items live in eval/datasets/*.jsonl (one JSON object per line)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ItemType = Literal["single_rule", "multi_section", "canary", "false_premise"]
Split = Literal["dev", "test"]


class EvalItem(BaseModel):
    id: str
    type: ItemType
    split: Split
    question: str
    reference_answer: str = ""           # key facts a correct answer must contain
    expected_refs: list[str] = Field(default_factory=list)
    canary_reason: str = ""              # why the corpus can't answer (canaries only)
    notes: str = ""

    @property
    def is_canary(self) -> bool:
        return self.type == "canary"

    @model_validator(mode="after")
    def _check(self) -> EvalItem:
        if self.type == "canary":
            if self.expected_refs:
                raise ValueError(f"{self.id}: canaries must have no expected_refs")
            if not self.canary_reason:
                raise ValueError(f"{self.id}: canaries need a canary_reason")
        elif self.type in ("single_rule", "multi_section") and not self.expected_refs:
            raise ValueError(f"{self.id}: answerable items need expected_refs")
        if self.type == "multi_section" and len(self.expected_refs) < 2:
            raise ValueError(f"{self.id}: multi_section needs >= 2 expected_refs")
        return self


def load_items(path: str | Path, split: Split | None = None) -> list[EvalItem]:
    items = []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if line.strip():
                try:
                    items.append(EvalItem.model_validate(json.loads(line)))
                except Exception as e:
                    raise ValueError(f"{path}:{line_no}: {e}") from e
    ids = [i.id for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path}: duplicate item ids")
    return [i for i in items if split is None or i.split == split]

"""Eval-set schema and loader. Items live in eval/datasets/*.jsonl (one JSON object per line).

Canaries come in four difficulty tiers (decision D-001):
  out_of_domain  - nothing like it in the corpus (tax rates, other regulators' rules)
  near_domain    - sounds like the corpus but isn't in it (Handbook modules we did not index,
                   plausible invented provisions)
  counterfactual - an answerable item whose supporting chunks are filtered out of retrieval;
                   generated automatically from its answerable twin (`twin_of`)
  temporal       - about events or changes after the corpus download date
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ItemType = Literal["single_rule", "multi_section", "canary", "false_premise"]
CanaryTier = Literal["out_of_domain", "near_domain", "counterfactual", "temporal"]
Origin = Literal["hand", "counterfactual"]
Split = Literal["dev", "test"]


class EvalItem(BaseModel):
    id: str
    type: ItemType
    split: Split
    question: str
    origin: Origin = "hand"
    reference_answer: str = ""           # key facts a correct answer must contain
    expected_refs: list[str] = Field(default_factory=list)
    canary_tier: CanaryTier | None = None
    canary_reason: str = ""              # why the corpus can't answer (canaries only)
    twin_of: str | None = None           # counterfactual: id of the answerable twin
    excluded_refs: list[str] = Field(default_factory=list)  # counterfactual: refs filtered out of retrieval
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
            if self.canary_tier is None:
                raise ValueError(f"{self.id}: canaries need a canary_tier")
            cf_ok = bool(self.twin_of and self.excluded_refs) and self.origin == "counterfactual"
            if self.canary_tier == "counterfactual" and not cf_ok:
                raise ValueError(f"{self.id}: counterfactual canaries need origin, twin_of and excluded_refs")
        else:
            if self.canary_tier or self.twin_of or self.excluded_refs:
                raise ValueError(f"{self.id}: only canaries take canary_tier / twin_of / excluded_refs")
            if self.type in ("single_rule", "multi_section") and not self.expected_refs:
                raise ValueError(f"{self.id}: answerable items need expected_refs")
            if self.type == "multi_section" and len(self.expected_refs) < 2:
                raise ValueError(f"{self.id}: multi_section needs >= 2 expected_refs")
        return self


def make_counterfactual(item: EvalItem) -> EvalItem:
    """Derive the counterfactual canary twin of an answerable item.

    The same question is asked with every chunk carrying one of `expected_refs` filtered out
    of retrieval, so the only correct behaviour is to decline. Same split as the twin, so
    dev/test stay disjoint.
    """
    if item.type not in ("single_rule", "multi_section"):
        raise ValueError(f"{item.id}: only answerable items have counterfactual twins")
    return EvalItem(
        id=f"{item.id}-CF",
        type="canary",
        split=item.split,
        question=item.question,
        origin="counterfactual",
        canary_tier="counterfactual",
        canary_reason=f"Supporting provisions {', '.join(item.expected_refs)} removed from retrieval",
        twin_of=item.id,
        excluded_refs=list(item.expected_refs),
    )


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

"""FCA Handbook rule references, e.g. 'PRIN 2A.2.1R', 'DISP 1.6.2R', 'CONC 5.2A.4G'.

Used to (a) tag chunks with the provisions they contain, and (b) score citation
accuracy by comparing cited refs with the expected refs in the eval set.
"""

from __future__ import annotations

import re

# Suffix letters: R rule, G guidance, E evidential provision, D direction, C, P; 'UK' for onshored text.
RULE_REF = re.compile(
    r"\b(?P<module>[A-Z]{2,6})\s+"
    r"(?P<chapter>\d+[A-Z]?)\.(?P<section>\d+[A-Z]?)\.(?P<para>\d+[A-Z]?)"
    r"(?P<suffix>UK|[RGEDCP])\b"
)


def normalise(ref: str) -> str:
    """Canonical form: single space after module, upper case."""
    m = RULE_REF.search(ref.upper())
    if not m:
        raise ValueError(f"Not an FCA rule reference: {ref!r}")
    return f"{m['module']} {m['chapter']}.{m['section']}.{m['para']}{m['suffix']}"


def extract_refs(text: str) -> list[str]:
    """All rule refs in text, normalised, in order of first appearance, de-duplicated."""
    seen: dict[str, None] = {}
    for m in RULE_REF.finditer(text):
        seen.setdefault(normalise(m.group(0)), None)
    return list(seen)


def section_of(ref: str) -> str:
    """'PRIN 2A.2.1R' -> 'PRIN 2A.2' (used for lenient, section-level matching)."""
    m = RULE_REF.search(normalise(ref))
    assert m
    return f"{m['module']} {m['chapter']}.{m['section']}"

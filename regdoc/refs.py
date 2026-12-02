"""References to FCA provisions, e.g. 'PRIN 2A.2.1R', 'DISP App 3.1.2G', 'CONC 3.5.9-AR', 'FG22/5 5.12'.

Used to (a) tag chunks with the provisions they contain, and (b) score citation
accuracy by comparing cited refs with the expected refs in the eval set.

Canonical form: MODULE [App ]CHAPTER.SECTION.PARA+SUFFIX, no space before the suffix.
Handbook text often writes 'CONC 10.2.5 R (1)'; that normalises to 'CONC 10.2.5R'
(sub-paragraph numbers are dropped: we cite at provision level).
Intro/Schedule/TP/Annex provisions ('DISP INTRO 1.1', 'CONC Sch 1', 'DISP 1 Annex 1R') are
stored as-is and not matched by RULE_REF (about 70 of ~2,300). The generator cites in
[brackets]; bracketed citations are matched against the corpus's own ref list, so these
still score correctly.
"""

from __future__ import annotations

import re

# Suffix letters: R rule, G guidance, E evidential provision, D direction, C, P; 'UK' for onshored text.
RULE_REF = re.compile(
    r"\b(?P<module>[A-Z]{2,6})\s+(?:(?P<app>App)\s+)?"
    r"(?P<chapter>\d+[A-Z]?)\.(?P<section>\d+[A-Z]?)\.(?P<para>-?\d+[A-Z]{0,2}(?:-[A-Z])?)"
    r"\s?(?P<suffix>UK|[RGEDCP])\b"
)
# Paragraphs of the non-Handbook guidance FG22/5, e.g. 'FG22/5 5.12' or 'FG 22/5 paragraph 5.12'.
FG_REF = re.compile(r"\bFG\s?22/5\s+(?:para(?:graph)?s?\.?\s+)?(?P<chapter>\d{1,2})\.\s?(?P<para>\d{1,3})\b")


def _rule(m: re.Match) -> str:
    app = " App" if m["app"] else ""
    return f"{m['module']}{app} {m['chapter']}.{m['section']}.{m['para']}{m['suffix']}"


def _fg(m: re.Match) -> str:
    return f"FG22/5 {m['chapter']}.{m['para']}"


def normalise(ref: str) -> str:
    """Canonical form of one reference."""
    s = ref.strip()
    m = RULE_REF.fullmatch(s) or RULE_REF.fullmatch(s.upper().replace("APP ", "App "))
    if m:
        return _rule(m)
    m = FG_REF.fullmatch(s) or FG_REF.fullmatch(s.upper())
    if m:
        return _fg(m)
    raise ValueError(f"Not an FCA provision reference: {ref!r}")


def extract_refs(text: str) -> list[str]:
    """All provision refs in text, normalised, in order of first appearance, de-duplicated."""
    hits = [(m.start(), _rule(m)) for m in RULE_REF.finditer(text)]
    hits += [(m.start(), _fg(m)) for m in FG_REF.finditer(text)]
    seen: dict[str, None] = {}
    for _, ref in sorted(hits):
        seen.setdefault(ref, None)
    return list(seen)


def section_of(ref: str) -> str:
    """'PRIN 2A.2.1R' -> 'PRIN 2A.2'; 'FG22/5 5.12' -> 'FG22/5 5' (lenient, section-level matching)."""
    r = normalise(ref)
    m = RULE_REF.fullmatch(r)
    if m:
        app = " App" if m["app"] else ""
        return f"{m['module']}{app} {m['chapter']}.{m['section']}"
    m = FG_REF.fullmatch(r)
    assert m
    return f"FG22/5 {m['chapter']}"

"""Raw FCA sources -> data/processed/provisions.jsonl (one provision per line).

Run: python -m regdoc.ingest.parse

Handbook (API JSON, D-004): one record per API provision. ref = ProvisionName + type suffix
  (Rules R, Guidance G, Evidential Provisions E, Directions D); untyped intro / schedule /
  transitional provisions keep the bare name. HTML -> text keeps paragraph and list breaks,
  renders tables as 'cell | cell' rows, marks diagrams, drops '(x) [deleted]' items.
  Outgoing cross-references come from the Handbook's own xref links.
FG22/5 (PDF): split on numbered paragraphs ('5.12'), page headers stripped, sub-headings kept.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup

from regdoc.config import DATA_PROCESSED, DATA_RAW
from regdoc.refs import RULE_REF, extract_refs

HANDBOOK_WEB = "https://handbook.fca.org.uk/handbook"
FG22_5_URL = "https://www.fca.org.uk/publication/finalised-guidance/fg22-5.pdf"
SUFFIX = {"Rules": "R", "Guidance": "G", "Evidential Provisions": "E", "Directions": "D"}
KIND = {"R": "rule", "G": "guidance", "E": "evidential", "D": "direction", "": "other"}
DELETED_ITEM = re.compile(r"\(?[a-z0-9]{1,4}\)?\s*\[deleted\]\.?", re.I)
LIST_MARKERS_ONLY = re.compile(r"(?:\([a-z0-9]{1,5}\) ?)+", re.I)


@dataclass
class Provision:
    ref: str                     # citable id, e.g. 'PRIN 2A.2.1R', 'FG22/5 5.12'
    source_id: str               # PRIN_2A | DISP | CONC | FG22_5
    module: str                  # PRIN | DISP | CONC | FG22/5
    kind: str                    # rule | guidance | evidential | direction | other | non_handbook_guidance
    chapter: str                 # 'PRIN 2A The Consumer Duty'
    section: str                 # 'PRIN 2A.1 Application and purpose'
    subsection: str              # heading inside the section, may be ''
    text: str
    url: str
    cross_refs: list[str] = field(default_factory=list)  # provisions this one points to
    effective_from: str = ""     # Handbook TimeLine (in force since)
    last_changed: str = ""       # Handbook ProvisionDate
    page: int | None = None      # FG22/5 only
    download_date: str = ""


# ---- Handbook -----------------------------------------------------------------------------


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")  # html.parser copes with the stray </br> in TP tables
    for li in soup.find_all("li"):
        if DELETED_ITEM.fullmatch(li.get_text(" ", strip=True)):
            li.decompose()
    for img in soup.find_all("img"):
        img.replace_with(f"[Diagram: {img.get('alt') or 'figure'}]")
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["td", "th"])]
            if any(cells):
                rows.append(" | ".join(cells))
        table.replace_with("\n" + "\n".join(rows) + "\n")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for block in soup.find_all(["p", "li", "div", "figure", "ol", "ul"]):
        block.insert_before("\n")
        block.insert_after("\n")
    lines = [" ".join(line.split()) for line in soup.get_text("").splitlines()]
    lines = [line for line in lines if line]
    merged: list[str] = []  # '(1)' + 'make or cause…' -> '(1) make or cause…'; '(ca)' + '(i)' + '…' chains too
    for line in lines:
        if merged and LIST_MARKERS_ONLY.fullmatch(merged[-1]):
            merged[-1] = f"{merged[-1]} {line}"
        else:
            merged.append(line)
    return "\n".join(merged)


def xref_targets(html: str, own_ref: str) -> list[str]:
    soup = BeautifulSoup(html or "", "html.parser")
    text = " ; ".join(s.get_text(" ", strip=True) for s in soup.select("span.xref"))
    return [r for r in extract_refs(text) if r != own_ref]


def section_ids(tree: list[dict]) -> dict[tuple[str, str], str]:
    """(chapter entityId, section name) -> section entityId, for building web URLs."""
    out = {}
    for block in tree:
        for book in block.get("parts", []):
            for chapter in book.get("parts", []):
                for sec in chapter.get("parts", []):
                    if sec.get("name") and sec.get("entityId"):
                        out[(chapter["entityId"], sec["name"].strip())] = sec["entityId"]
    return out


def handbook_provision(raw: dict, source_id: str, chapter_id: str, sections: dict, download_date: str) -> Provision:
    name = " ".join(raw["ProvisionName"].split())
    ptype = (raw.get("ProvisionType") or "").strip()
    suffix = SUFFIX.get(ptype, "")
    if ptype and not suffix:
        raise ValueError(f"{name}: unknown ProvisionType {ptype!r}")
    ref = f"{name}{suffix}"
    section = (raw.get("SectionName") or "").strip()
    sec_id = sections.get((chapter_id, section))
    url = f"{HANDBOOK_WEB}/{chapter_id}/{sec_id}#{raw['ProvisionId']}" if sec_id else f"{HANDBOOK_WEB}/{chapter_id}"
    return Provision(
        ref=ref,
        source_id=source_id,
        module=name.split()[0],
        kind=KIND[suffix],
        chapter=(raw.get("ChapterName") or "").strip(),
        section=section,
        subsection=(raw.get("SubSectionName") or "").strip(),
        text=html_to_text(raw.get("Content") or ""),
        url=url,
        cross_refs=xref_targets(raw.get("Content") or "", ref),
        effective_from=(raw.get("TimeLine") or "")[:10],
        last_changed=(raw.get("ProvisionDate") or "")[:10],
        download_date=download_date,
    )


def parse_handbook(raw_root: Path = DATA_RAW, download_date: str = "") -> list[Provision]:
    tree = json.loads((raw_root / "handbook" / "tree.json").read_text(encoding="utf-8"))["tree"]
    sections = section_ids(tree)
    out = []
    for f in sorted((raw_root / "handbook").glob("*/*.json")):
        for raw in json.loads(f.read_text(encoding="utf-8"))["provision"]:
            out.append(handbook_provision(raw, f.parent.name, f.stem, sections, download_date))
    return out


# ---- FG22/5 -------------------------------------------------------------------------------

PARA_START = re.compile(r"^(\d{1,2})\.\s?(\d(?: ?\d){0,2})\s+(\S.*)$")  # PDF can split digits: '7. 4 0'
PAGE_HEADER = [
    re.compile(r"^\d{1,3}$"),
    re.compile(r"^FG22/5( Financial Conduct Authority)?$"),
    re.compile(r"^Chapter \d{1,2}$"),
    re.compile(r"^Financial Conduct Authority$"),
    re.compile(r"^FG22/5 Final non-Handbook Guidance for firms on the.Consumer Duty$"),
]
TOC_LINE = re.compile(r"^(\d{1,2}) (.+?) (\d{1,3})$")
END_MARKER = "All our publications are available"
TERMINAL = tuple(".:;!?)")


def _clean_page(text: str) -> list[str]:
    lines = [" ".join(line.replace(" ", " ").split()) for line in text.splitlines()]
    lines = [line for line in lines if line]
    while lines and any(p.fullmatch(lines[0]) for p in PAGE_HEADER):
        lines.pop(0)
    return lines


def _chapter_titles(pages: list[str]) -> dict[int, str]:
    """Chapter titles from the contents page (titles may wrap onto a second line)."""
    titles, pending = {}, ""
    for line in _clean_page(pages[1]):
        m = TOC_LINE.fullmatch((pending + " " + line).strip() if pending else line)
        if m and int(m[1]) not in titles:
            titles[int(m[1])], pending = m[2], ""
        elif re.match(r"^\d{1,2} \S", line):
            pending = line
        elif pending:
            pending += " " + line
    return titles


def _split_heading(buf: list[str]) -> tuple[list[str], str]:
    """A sub-heading sits between paragraphs: up to 2 trailing lines with no terminal
    punctuation, preceded by a line that does end a sentence. Returns (body, heading)."""
    for n in (1, 2):
        if len(buf) <= n:
            break
        tail, before = buf[-n:], buf[-n - 1]
        if (
            all(not t.endswith(TERMINAL) and not t.startswith(("•", "-", "–")) for t in tail)
            and tail[0][:1].isupper()
            and before.endswith(TERMINAL)
            and sum(len(t) for t in tail) < 120
        ):
            joined = " ".join(tail)
            if n == 1 or not tail[0].endswith("-"):
                return buf[:-n], joined
    return buf, ""


def _join(lines: list[str]) -> str:
    out = ""
    for line in lines:
        bullet = line.startswith(("•", "–"))
        if bullet:
            line = "- " + line.lstrip("•– ").strip()
        if not out:
            out = line
        elif bullet:
            out += "\n" + line
        elif out.endswith("-") and not out.endswith(" -"):
            out += line          # 'non-' + 'Handbook' -> 'non-Handbook'
        else:
            out += " " + line
    return out


def parse_fg22_5(pdf_path: Path, download_date: str = "") -> list[Provision]:
    from pypdf import PdfReader

    return parse_fg22_5_pages([p.extract_text() or "" for p in PdfReader(str(pdf_path)).pages], download_date)


def parse_fg22_5_pages(pages: list[str], download_date: str = "") -> list[Provision]:
    """Core of the FG22/5 parser, on extracted page texts (page 2 = contents)."""
    titles = _chapter_titles(pages)
    out: list[Provision] = []
    cur_ch, cur_n, heading = 0, 0, ""
    buf: list[str] = []
    start_page = 0
    meta: tuple[int, int, str, int] | None = None  # chapter, para, subsection, page

    def flush(next_heading: str = "") -> None:
        if meta is None:
            return
        ch, n, sub, page = meta
        out.append(
            Provision(
                ref=f"FG22/5 {ch}.{n}",
                source_id="FG22_5",
                module="FG22/5",
                kind="non_handbook_guidance",
                chapter=f"FG22/5 {ch} {titles.get(ch, '')}".strip(),
                section=f"FG22/5 {ch} {titles.get(ch, '')}".strip(),
                subsection=sub,
                text=_join(buf),
                url=f"{FG22_5_URL}#page={page}",
                cross_refs=[r for r in extract_refs(_join(buf)) if RULE_REF.fullmatch(r)],
                page=page,
                download_date=download_date,
            )
        )

    done = False
    for page_no, page in enumerate(pages, start=1):
        if done:
            break
        for line in _clean_page(page):
            if END_MARKER in line:
                done = True
                break
            m = PARA_START.match(line)
            accepted = None
            if m:
                ch = int(m[1])
                digits = m[2]
                # '7. 4 0 Firms' -> try 40 first; '1.2 3 firms' -> fall back to 2 with '3 firms' as text
                candidates = [(int(digits.replace(" ", "")), m[3])]
                if " " in digits:
                    first, rest = digits.split(" ", 1)
                    candidates.append((int(first), f"{rest} {m[3]}"))
                for n, first_text in candidates:
                    if (ch == cur_ch and cur_n < n <= cur_n + 15) or (ch == cur_ch + 1 and n == 1):
                        accepted = (n, first_text)
                        break
            if accepted:
                n, first_text = accepted
                if ch != cur_ch:  # drop the chapter title line(s), e.g. '2 Scope of the Consumer Duty'
                    for i in range(len(buf) - 1, max(len(buf) - 3, 0) - 1, -1):
                        if buf[i].startswith(f"{ch} "):
                            del buf[i:]
                            break
                body, next_heading = _split_heading(buf)
                buf[:] = body
                flush()
                if ch != cur_ch:
                    next_heading = ""  # chapter title line, not a sub-heading
                heading = next_heading or (heading if ch == cur_ch else "")
                cur_ch, cur_n, start_page = ch, n, page_no
                meta = (ch, n, heading, start_page)
                buf = [first_text]
                continue
            if meta is not None:
                buf.append(line)
    flush()
    return out


# ---- Entry point --------------------------------------------------------------------------


def write_jsonl(provisions: list[Provision], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for p in provisions:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")


def load_provisions(path: Path = DATA_PROCESSED / "provisions.jsonl") -> list[Provision]:
    with open(path, encoding="utf-8") as f:
        return [Provision(**json.loads(line)) for line in f if line.strip()]


def parse_all(raw_root: Path = DATA_RAW) -> list[Provision]:
    manifest = json.loads((raw_root / "manifest.json").read_text(encoding="utf-8"))
    date = manifest.get("download_date") or ""
    provisions = parse_handbook(raw_root, date)
    pdf = raw_root / "FG22_5" / "fg22-5.pdf"
    if pdf.exists():
        provisions += parse_fg22_5(pdf, date)
    dupes = [r for r, n in Counter(p.ref for p in provisions).items() if n > 1]
    if dupes:
        raise ValueError(f"Duplicate refs after parsing: {dupes[:10]}")
    return provisions


def main() -> None:
    provisions = parse_all()
    out = DATA_PROCESSED / "provisions.jsonl"
    write_jsonl(provisions, out)
    by_src = Counter(p.source_id for p in provisions)
    print(f"wrote {len(provisions)} provisions -> {out}")
    for src, n in sorted(by_src.items()):
        group = [p for p in provisions if p.source_id == src]
        kinds = Counter(p.kind for p in group)
        nonstd = [p.ref for p in group if p.module != "FG22/5" and not RULE_REF.fullmatch(p.ref)]
        empty = sum(not p.text for p in group)
        print(f"  {src}: {n} | kinds {dict(kinds)} | non-standard refs {len(nonstd)} | empty text {empty}")


if __name__ == "__main__":
    main()

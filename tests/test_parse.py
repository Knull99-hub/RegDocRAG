"""Parser tests on small hand-written fixtures shaped like the real API / PDF output."""

from regdoc.ingest.parse import handbook_provision, html_to_text, parse_fg22_5_pages, xref_targets


def test_list_markers_merge_and_deleted_items_drop():
    html = (
        '<div class="section-content"><div class="rule"><p>A firm must not:</p><ol>'
        '<li class="subpara1">(1) <p>make unsolicited calls;</p></li>'
        '<li class="subpara1 deleted">(2) [deleted]</li>'
        '<li class="subpara1">(3) <p>other than where:</p><ol>'
        '<li class="subpara2">(a) <p>the customer agreed.</p></li></ol></li></ol></div></div>'
    )
    assert html_to_text(html) == (
        "A firm must not:\n(1) make unsolicited calls;\n(3) other than where:\n(a) the customer agreed."
    )


def test_table_rows_image_and_stray_br():
    html = (
        '</br></br><figure class="table"><table><thead><tr><th>(1)</th><th>(2) Material</th></tr></thead>'
        "<tbody><tr><td>5.1</td><td>CONC 10.3.3 R</td></tr></tbody></table></figure>"
        '<p>The equation is</p><img alt="CONCApp119print" src="/files/graphic/1.png"/>'
    )
    assert html_to_text(html) == "(1) | (2) Material\n5.1 | CONC 10.3.3 R\nThe equation is\n[Diagram: CONCApp119print]"


def test_inline_links_keep_spacing():
    html = '<p>The definition of a <a class="autodeftext" href="/glossary/G1">product</a> includes services.</p>'
    assert html_to_text(html) == "The definition of a product includes services."


def test_xrefs_exclude_self_and_section_level():
    html = (
        '<p>See <a href="/handbook/conc1/conc1s2#p1"><span class="xref xrefout">CONC 1.2.8R</span></a>, '
        '<a><span class="xref">CONC 10.2.5 R (1)</span></a>, <a><span class="xref">CONC 1.2</span></a> and '
        '<a><span class="xref">PRIN 2A.2.1R</span></a>.</p>'
    )
    assert xref_targets(html, own_ref="PRIN 2A.2.1R") == ["CONC 1.2.8R", "CONC 10.2.5R"]


RAW = {
    "Id": 1, "ProvisionName": "PRIN 2A.2.1", "ProvisionType": "Rules", "ProvisionId": "p43789",
    "Content": "<p>A firm must act in good faith towards retail customers.</p>",
    "ProvisionDate": "2023-07-31", "SubSectionName": "Act in good faith",
    "SectionName": "PRIN 2A.2 Cross-cutting obligations", "ChapterName": "PRIN 2A The Consumer Duty",
    "TimeLine": "2023-07-31",
}


def test_handbook_provision_ref_kind_and_url():
    sections = {("prin2a", "PRIN 2A.2 Cross-cutting obligations"): "prin2as2"}
    p = handbook_provision(RAW, "PRIN_2A", "prin2a", sections, "2026-12-02")
    assert (p.ref, p.kind, p.module) == ("PRIN 2A.2.1R", "rule", "PRIN")
    assert p.url == "https://handbook.fca.org.uk/handbook/prin2a/prin2as2#p43789"
    assert p.effective_from == "2023-07-31" and p.download_date == "2026-12-02"


def test_untyped_provision_keeps_bare_name_and_unknown_type_fails():
    p = handbook_provision({**RAW, "ProvisionName": "DISP INTRO 1.1", "ProvisionType": ""}, "DISP", "dispintro", {}, "")
    assert (p.ref, p.kind) == ("DISP INTRO 1.1", "other")
    assert p.url == "https://handbook.fca.org.uk/handbook/dispintro"  # no section match -> chapter URL
    try:
        handbook_provision({**RAW, "ProvisionType": "Mystery"}, "X", "x", {}, "")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


CONTENTS = "2\nFG22/5 Financial Conduct Authority\nContents\n1 Introduction 3\n2 Scope of the Consumer Duty 8\n"
PAGE3 = (
    "3\nFG22/5\nChapter 1\nFinancial Conduct Authority\n"
    "FG22/5 Final non-Handbook Guidance for firms on the Consumer Duty\n"
    "1 Introduction\n"
    "1.1 The Consumer Duty sets the standard of care that firms\nshould give to customers.\n"
    "1.2 It applies to new non-\nHandbook products.\n"
    "Interaction with other rules\n"
    "1.3 The Duty has these parts:\n• A Consumer Principle\n• cross-cutting rules\n"
)
PAGE4 = (
    "4\nFG22/5\nChapter 2\nFinancial Conduct Authority\n"
    "FG22/5 Final non-Handbook Guidance for firms on the Consumer Duty\n"
    "2 Scope of the Consumer Duty\n"
    "2.1 Scope is set out in PRIN 3 and PRIN 2A.1.17G.\n"
    "2. 2 Second paragraph with a split number. It covers\n"
    "1.5 million firms in total.\n"
    "All our publications are available to download from www.fca.org.uk.\n"
    "trailing footer text\n"
)


def test_fg22_5_paragraphs_headings_and_footer():
    paras = {p.ref: p for p in parse_fg22_5_pages(["cover", CONTENTS, PAGE3, PAGE4], "2026-12-02")}
    assert list(paras)[:5] == ["FG22/5 1.1", "FG22/5 1.2", "FG22/5 1.3", "FG22/5 2.1", "FG22/5 2.2"]
    assert paras["FG22/5 1.1"].text.startswith("The Consumer Duty sets the standard of care that firms should give")
    assert paras["FG22/5 1.2"].text == "It applies to new non-Handbook products."  # heading split off, hyphen joined
    assert paras["FG22/5 1.3"].subsection == "Interaction with other rules"
    assert paras["FG22/5 1.3"].text == "The Duty has these parts:\n- A Consumer Principle\n- cross-cutting rules"
    assert paras["FG22/5 2.1"].chapter == "FG22/5 2 Scope of the Consumer Duty"
    assert paras["FG22/5 2.1"].subsection == ""  # new chapter resets the heading
    assert paras["FG22/5 2.1"].cross_refs == ["PRIN 2A.1.17G"]
    assert paras["FG22/5 2.1"].page == 4 and paras["FG22/5 2.1"].url.endswith("#page=4")
    assert paras["FG22/5 2.2"].text == "Second paragraph with a split number. It covers 1.5 million firms in total."
    assert len(paras) == 5  # '1.5 million' is out of sequence, so it stays text
    assert all("trailing footer" not in p.text for p in paras.values())

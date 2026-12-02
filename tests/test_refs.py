import pytest

from regdoc.refs import extract_refs, normalise, section_of


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("PRIN 2A.2.1R", "PRIN 2A.2.1R"),
        ("prin  2a.2.1r", "PRIN 2A.2.1R"),
        ("DISP 1.6.2R", "DISP 1.6.2R"),
        ("CONC 5.2A.4G", "CONC 5.2A.4G"),
        ("SYSC 4.1.1UK", "SYSC 4.1.1UK"),
        ("CONC 10.2.5 R", "CONC 10.2.5R"),         # space before suffix, as written in Handbook text
        ("DISP App 3.1.2G", "DISP App 3.1.2G"),   # appendix
        ("CONC 3.5.9-AR", "CONC 3.5.9-AR"),       # inserted provision
        ("CONC 1.2.3AG", "CONC 1.2.3AG"),         # lettered paragraph
        ("FG22/5 5.12", "FG22/5 5.12"),
        ("FG 22/5 paragraph 11. 37", "FG22/5 11.37"),
    ],
)
def test_normalise(raw, expected):
    assert normalise(raw) == expected


def test_extract_dedupes_and_keeps_order():
    text = "See [PRIN 2A.2.1R] and [DISP 1.6.2R]; also PRIN 2A.2.1R again, and FG22/5 1.21."
    assert extract_refs(text) == ["PRIN 2A.2.1R", "DISP 1.6.2R", "FG22/5 1.21"]


def test_extract_drops_subparagraphs_and_ignores_section_refs():
    text = "under CONC 10.2.5 R (1) and CONC 4.4.2R(4); see also CONC 1.2 generally"
    assert extract_refs(text) == ["CONC 10.2.5R", "CONC 4.4.2R"]


def test_no_false_positive_on_following_word():
    assert extract_refs("PRIN 2A.2.1 Consumer Duty") == []


def test_section_of():
    assert section_of("PRIN 2A.2.1R") == "PRIN 2A.2"
    assert section_of("DISP App 3.1.2G") == "DISP App 3.1"
    assert section_of("FG22/5 5.12") == "FG22/5 5"


def test_rejects_non_refs():
    with pytest.raises(ValueError):
        normalise("FG22/5")
    with pytest.raises(ValueError):
        normalise("DISP INTRO 1.1")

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
    ],
)
def test_normalise(raw, expected):
    assert normalise(raw) == expected


def test_extract_dedupes_and_keeps_order():
    text = "See [PRIN 2A.2.1R] and [DISP 1.6.2R]; also PRIN 2A.2.1R again."
    assert extract_refs(text) == ["PRIN 2A.2.1R", "DISP 1.6.2R"]


def test_section_of():
    assert section_of("PRIN 2A.2.1R") == "PRIN 2A.2"


def test_rejects_non_refs():
    with pytest.raises(ValueError):
        normalise("FG22/5")

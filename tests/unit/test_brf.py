import pytest

from en_braille_formats.common import brf


def test_roundtrip_all_cells():
    uni = "".join(chr(0x2800 + i) for i in range(64))
    assert brf.to_unicode(brf.to_brf(uni)) == uni


def test_lowercase_is_same_cell():
    assert brf.to_unicode(",r#a") == brf.to_unicode(",R#A") == "⠠⠗⠼⠁"


def test_errors():
    with pytest.raises(brf.BrfError):
        brf.to_unicode("~")
    with pytest.raises(brf.BrfError):
        brf.to_brf("⣿")

"""줄 만들기 (할 일 1-6 약속, 2-1·2-2). 쪽 채우기가 줄마다 쓸 칸 수를 정해 부른다."""
import inspect

import pytest

from en_braille_formats import lines
from en_braille_formats.brf import to_unicode as U

B = "⠀"


def test_contract_signature():
    sig = inspect.signature(lines.make_line)
    assert list(sig.parameters)[:3] == ["text", "start_col", "width"]
    r = lines.make_line(U("ab cd"), 1, 40)
    assert isinstance(r, lines.Line)
    assert (r.text, r.rest, r.split) == (U("ab cd"), "", None)


@pytest.mark.rule("R01-088")
def test_r01_088_breaks_only_at_blank_cell():
    r = lines.make_line(U("aaa bbb ccc"), 1, 9)
    assert r.text == U("aaa bbb")
    assert r.rest == U("ccc")
    assert r.joiner == B


@pytest.mark.rule("R01-079")
def test_start_col_counts_in_width():
    r = lines.make_line(U("aaa bbb"), 3, 8)
    assert r.text == B * 2 + U("aaa")
    assert r.rest == U("bbb")


def test_start_col_beyond_width_is_error():
    with pytest.raises(ValueError):
        lines.make_line(U("a"), 10, 9)

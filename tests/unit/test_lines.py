"""줄 만들기 (할 일 1-6 약속, 2-1·2-2). 쪽 채우기가 줄마다 쓸 칸 수를 정해 부른다."""
import inspect

import pytest

from en_braille_formats.layout import lines
from en_braille_formats.common.brf import to_unicode as U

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


# ---- 2-1: 줄을 바꿀 수 있는 자리 (R01-088·089, UEB §7.4.1) ---------------------
SLASH = U("_/")      # ⠸⠌
DASH = U(",-")       # ⠠⠤ 줄표
HYPHEN = U("-")      # ⠤


def assert_allowed(text, width, start_col=1, hyphen_break=False):
    """줄 끝이 빈칸·빗금 뒤·(켜졌을 때) 하이픈 뒤가 아니면 실패한다. 글을 잃지 않았는지도 본다."""
    rest, got = text, []
    first = True
    while rest:
        ln = lines.make_line(rest, start_col if first else 1, width, hyphen_break=hyphen_break)
        content = ln.text.lstrip(B)
        assert len(ln.text) <= width
        if ln.rest:
            end_ok = (ln.joiner == B) or content.endswith(SLASH) or (
                hyphen_break and content.endswith(HYPHEN) and not content.endswith(DASH))
            assert end_ok, f"허용되지 않은 줄 끝: {content!r}"
            assert not content.endswith(DASH), "줄표에서 줄을 바꿈"
        got.append(content + ln.joiner)
        rest, first = ln.rest, False
    assert "".join(got).rstrip(B) == text


@pytest.mark.rule("R01-088")
def test_slash_is_a_break_point():
    text = U("aaaa") + SLASH + U("bbbb")
    r = lines.make_line(text, 1, 7)
    assert r.text == U("aaaa") + SLASH and r.rest == U("bbbb") and r.joiner == ""


@pytest.mark.rule("R01-089")
def test_r01_089_hyphen_only_when_enabled():
    text = U("well-known")
    off = lines.make_line(text, 1, 6)                    # 끄면 하이픈 뒤에서 바꾸지 않음 → 긴 낱말
    assert off.split is not None and off.split.forced
    r = lines.make_line(text, 1, 6, hyphen_break=True)
    assert r.text == U("well-") and r.rest == U("known")


def test_never_breaks_after_dash():
    text = U("aaaa") + DASH + U("bbbb cc")
    r = lines.make_line(text, 1, 12, hyphen_break=True)   # 줄표 뒤(6칸)가 아니라 빈칸에서 바꿈
    assert r.text == U("aaaa") + DASH + U("bbbb") and r.joiner == B


@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("width", [10, 17, 23, 40])
def test_line_ends_are_always_allowed(width):
    words = ["abc", "de" + "_/" + "fgh", "ijklm", "no-pq", "r", "stu,-vw", "xyz", "ab_/cd_/ef", "ghij"]
    text = U(" ".join(words * 3))
    assert_allowed(text, width)
    assert_allowed(text, width, start_col=3)
    assert_allowed(text, width, hyphen_break=True)


@pytest.mark.rule("R01-088")
def test_word_that_fits_a_full_line_is_not_split_on_a_short_line():
    word = "⠭" * 38
    ln = lines.make_line(word, 1, 35, full_width=40)                  # 25줄: 쪽 번호 자리 때문에 35칸
    assert ln.text == "" and ln.rest == word and ln.split is None
    ln = lines.make_line(word + "⠭" * 3, 1, 35, full_width=40)        # 한 줄보다 긴 낱말은 그대로 나눔
    assert ln.split is not None and ln.split.forced


@pytest.mark.rule("R01-089")
def test_g7_no_break_after_com_contraction_at_word_start():
    """낱말 첫머리 com 약자 ⠤(computer ⠤⠏⠥⠞⠻)는 하이픈이 아니다 — 그 뒤에서 줄을 바꾸지 않는다 (12-15 검토 G7)."""
    for word in ("⠤⠏⠥⠞⠻⠎", "⠦⠤⠏⠥⠞⠻⠎", "⠠⠤⠏⠥⠞⠻⠎"):         # computers, “computers, Computers
        r = lines.make_line("⠁⠁⠁⠁⠁⠁⠀" + word, 1, 8, hyphen_break=True)
        assert r.text == "⠁⠁⠁⠁⠁⠁" and r.rest == word, word


@pytest.mark.rule("R01-089")
def test_g7_still_breaks_after_real_hyphen_inside_word():
    r = lines.make_line("⠺⠑⠇⠇⠤⠅⠝⠪⠝", 1, 6, hyphen_break=True)    # well-known
    assert (r.text, r.rest) == ("⠺⠑⠇⠇⠤", "⠅⠝⠪⠝")

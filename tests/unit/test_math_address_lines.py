"""수식(Nemeth)·컴퓨터 주소의 줄 바꾸기 (12-17 M4·U1, 사용자 결정 12-17).

M4 근거: Nemeth 2022 4.8.2(04-code-switching-partb.md:68-85) — 수식과 switch 지시자를 한 줄에 두는 것이 먼저,
안 되면 수식을 나누지 않는 것이 먼저. 여는 지시자는 앞 줄 끝에, 닫는 지시자는 다음 줄 첫머리에 와도 된다.
26.2(26-format-parta.md:579-600) — 꼭 나눠야 하면 a. 비교 기호 앞 … (연산 기호 앞 b 이하는 [확인 필요]).
U1 근거: GTM 2014 Part 17.2(gtm14_section17_computer_notation.md:43-51) — 컴퓨터 표기(이메일·URL·파일 이름,
같은 파일 19줄)를 나눌 때는 줄 이음 지시자 ⠐(빈칸 자리면 ⠐⠐), 되도록 글자 사이는 피함.
UEB Technical 2023 Practice N(uebTech23_partN_computer_notation.md:13-18): URL을 / 뒤에서 나누고 줄 끝에 ⠐.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.check import lint
from en_braille_formats.common.brf import BLANK
from en_braille_formats.layout import lines
from en_braille_formats.layout.lines import make_line

B = BLANK
OPEN, CLOSE, EQ = "⠸⠩", "⠸⠱", "⠨⠅"


def fail_divide(word, cap):
    raise AssertionError("수식·주소 안에서는 원문을 다시 점역하는 나누기를 쓰지 않는다")


# ---- M4: Nemeth 수식 구간 ------------------------------------------------------------------------

SPAN = OPEN + B + "⠁" + B + EQ + B + "⠃⠬⠉" + B + CLOSE          # 15칸: \(a = b+c\)


def test_m4_span_that_fits_a_line_moves_whole():
    """한 줄에 들어가는 수식은 그 안에서 줄을 바꾸지 않고 통째로 다음 줄로 (4.8.2)."""
    text = "⠁⠁⠁⠁" + B + "⠁⠁⠁⠁" + B + SPAN + B + "⠃⠃"
    ln = make_line(text, 1, 20, full_width=20)
    assert OPEN not in ln.text and ln.rest.startswith(SPAN)


def test_m4_long_span_breaks_before_comparison_not_after():
    """한 줄보다 긴 수식은 비교 기호 앞 빈칸에서 (26.2 a). 비교 기호 뒤 빈칸에서는 바꾸지 않는다."""
    left, right = "⠁⠬⠁⠬⠁⠬⠁⠬⠁", "⠃⠬⠃⠬⠃⠬⠃⠬⠃"
    text = OPEN + B + left + B + EQ + B + right + B + CLOSE
    ln = make_line(text, 1, 16, full_width=16)
    assert ln.text == OPEN + B + left and ln.rest.startswith(EQ + B + right)


def test_m4_closing_switch_may_start_next_line():
    """닫는 지시자는 다음 줄 첫머리에 와도 된다 (4.8.2, Example 4-56)."""
    text = OPEN + B + "⠁⠬⠁⠬⠁⠬⠁⠬⠁⠬⠁" + B + CLOSE + B + "⠁⠝⠙"
    ln = make_line(text, 1, 15, full_width=15)
    assert ln.rest.startswith(CLOSE)


def test_m4_rest_inside_span_keeps_the_rule():
    """줄을 넘긴 나머지(여는 지시자 없이 닫는 지시자만 있는 글)도 수식 안으로 본다."""
    text = "⠁⠬⠁⠬⠁⠬⠁" + B + EQ + B + "⠃⠬⠃⠬⠃" + B + "⠉" + B + CLOSE + B + "⠁⠝⠙"
    ln = make_line(text, 1, 14, full_width=14)
    assert ln.text == "⠁⠬⠁⠬⠁⠬⠁" and ln.rest.startswith(EQ)


def test_m4_no_allowed_point_is_forced_with_note():
    """비교 기호도 지시자 옆 빈칸도 쓸 수 없으면 수식 안 빈칸에서 나누고 그 까닭을 남긴다 (FORCED_SPLIT용)."""
    text = "⠁⠰⠊" + B + "⠃⠰⠊" + B + "⠉⠰⠊" + B + "⠙⠰⠊" + B + "⠑⠰⠊" + B + CLOSE
    ln = make_line(text, 1, 12, full_width=12)
    assert ln.joiner == B and ln.note and "Nemeth" in ln.note
    assert ln.text == "⠁⠰⠊" + B + "⠃⠰⠊" + B + "⠉⠰⠊"


def test_m4_long_token_in_span_is_not_retranslated_and_gets_no_hyphen():
    """수식 안 낱말이 줄보다 길면 원문 다시 점역(divide)을 쓰지 않고, ⠤(Nemeth에서는 빼기)를 붙이지 않는다."""
    tok = "⠁⠬⠃" * 8
    ln = make_line(OPEN + B + tok + B + CLOSE, 1, 12, divide=fail_divide, full_width=12)
    ln2 = make_line(ln.rest, 1, 12, divide=fail_divide, full_width=12)
    assert ln2.split is not None and ln2.split.forced and not ln2.text.endswith("⠤")
    assert ln2.text + ln2.rest == tok + B + CLOSE


# ---- U1: 컴퓨터 주소 -----------------------------------------------------------------------------

PRACTICE_N = [
    "⠀⠀⠠⠹⠀⠑⠭⠁⠍⠏⠇⠑⠀⠷⠀⠁⠀⠠⠉⠐⠖⠐⠖⠀⠏⠗⠕⠛⠗⠁⠍⠀⠴⠀⠋⠨⠙⠀⠁⠞",
    "⠓⠞⠞⠏⠒⠸⠌⠸⠌⠺⠺⠺⠲⠉⠎⠲⠔⠙⠊⠁⠝⠁⠲⠫⠥⠸⠌⠈⠔⠎⠁⠃⠗⠽⠸⠌⠐",
    "⠞⠂⠡⠬⠸⠌⠔⠞⠗⠕⠸⠌⠋⠁⠼⠊⠋⠸⠌⠉⠕⠙⠑⠸⠌⠏⠗⠊⠍⠑⠲⠠⠉⠲⠀⠠⠭⠀⠊⠎",
    "⠥⠎⠫⠀⠞⠕⠀⠡⠑⠉⠅⠀⠊⠋⠀⠁⠀⠝⠥⠍⠃⠻⠀⠊⠎⠀⠏⠗⠊⠍⠑⠲",
]


def test_u1_practice_n_url_continuation():
    """UEB Technical 2023 Practice N 그대로: URL은 통째로 다음 줄, / 뒤에서 나누고 줄 끝에 ⠐ (40칸)."""
    text = "".join(PRACTICE_N[0][2:] + B + PRACTICE_N[1][:-1] + PRACTICE_N[2] + B + PRACTICE_N[3])
    out, col = [], 3
    while text:
        ln = make_line(text, col, 40, divide=fail_divide, full_width=40)
        out.append(ln.text)
        text, col = ln.rest, 1
    assert out == PRACTICE_N


def test_u1_address_that_fits_a_line_is_not_broken_after_slash():
    """한 줄에 들어가는 주소는 / 뒤에서 나누지 않고 통째로 다음 줄로."""
    url = "⠺⠺⠺⠲⠁⠃⠸⠌⠭⠽⠵⠭⠽⠵⠭⠽"                     # 16칸, / 뒤 자리가 이 줄 안(12칸)에 있음
    ln = make_line("⠁⠁⠁" + B + url, 1, 12, full_width=20)
    assert ln.text == "⠁⠁⠁" and ln.rest == url


def test_u1_email_breaks_after_at_sign_with_continuation():
    mail = "⠏⠗⠑⠎⠎⠲⠕⠋⠋⠊⠉⠑" + "⠈⠁" + "⠊⠝⠞⠻⠝⠁⠰⠝⠁⠇⠲⠕⠗⠛"
    ln = make_line(mail, 1, 16, divide=fail_divide, full_width=16)
    assert ln.text == "⠏⠗⠑⠎⠎⠲⠕⠋⠋⠊⠉⠑⠈⠁⠐" and ln.rest.startswith("⠊⠝⠞")
    assert ln.split is not None and not ln.split.forced
    assert lines.rejoin([ln.text, ln.rest], [ln.joiner, ""], [ln.split, None]) == mail


def test_u1_no_symbol_point_breaks_between_letters_and_is_forced():
    url = "⠺⠺⠺⠲" + "⠁" * 30 + "⠲⠉⠕⠍"
    ln = make_line(url, 1, 16, divide=fail_divide, full_width=16)
    assert ln.text.endswith("⠐") and not ln.text.endswith("⠤") and len(ln.text) <= 16
    assert ln.split is not None and ln.split.forced and ln.split.note


def test_u1_plain_words_with_slash_unchanged():
    """주소가 아닌 낱말의 빗금 뒤 줄 바꿈은 그대로 (UEB §7.4.1)."""
    ln = make_line("⠁⠝⠙⠸⠌⠕⠗⠸⠌⠝⠕⠞⠸⠌⠽⠑⠎", 1, 10)
    assert ln.text == "⠁⠝⠙⠸⠌⠕⠗⠸⠌" and ln.split is None
    path = "⠸⠌⠥⠎⠗⠸⠌⠇⠕⠉⠁⠇⠸⠌⠇⠊⠃⠸⠌⠏⠽⠹⠕⠝"           # // · @ 없는 경로도 지금은 같음 ([확인 필요], decisions 12-17)
    assert make_line(path, 1, 16).text.endswith("⠸⠌")


# ---- 엔진 끝까지: 알림·lint·보존 ---------------------------------------------------------------------

class Fixed:
    """원문 → 정해 둔 점자."""

    def __init__(self, table):
        self.table = table

    def translate(self, texts):
        return [self.table[t] for t in texts]


def ir_of(text):
    return {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": "1"}, {"type": "para", "style": "blocked", "text": text}]}


def test_u1_format_ir_address_lines_pass_lint_and_preserve():
    url = "⠺⠺⠺⠲" + "⠁⠃⠉⠸⠌" * 12 + "⠭⠽⠵"
    res = api.format_ir(ir_of("u"), Fixed({"u": "⠎⠑⠑" + B + url}), end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    body = [ln for ln in res.pages[0] if ln.strip(B)]
    assert any(ln.rstrip(B).endswith("⠸⠌⠐") for ln in body)


def test_m4_format_ir_forced_math_break_is_a_finding():
    math = "⠁⠰⠊" + (B + "⠁⠰⠊") * 14
    res = api.format_ir(ir_of("m"), Fixed({"m": OPEN + B + math + B + CLOSE}), end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    assert "FORCED_SPLIT" in [a.code for a in res.findings]



def test_u1_address_rest_keeps_continuation_after_first_split():
    """앞 줄을 ⠐로 끝낸 주소의 나머지(// · @ 없음)도 주소: ⠤를 넣지 않고 ⠐로 이어 나눈다."""
    rest = "⠺⠕⠗⠇⠙⠸⠌" + "⠁" * 40
    ln = make_line(rest, 1, 16, divide=fail_divide, full_width=16, cont_address=True)
    assert ln.text.endswith("⠐") and not ln.text.endswith("⠤")


def test_u1_format_ir_url_remainder_has_no_hyphen():
    url = "⠓⠞⠞⠏⠒⠸⠌⠸⠌⠺⠺⠺⠲⠑⠭⠸⠌" + "⠁" * 60
    res = api.format_ir(ir_of("u"), Fixed({"u": url}), end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    body = [ln.rstrip(B) for ln in res.pages[0] if ln.strip(B)]
    assert not any(ln.endswith("⠤") for ln in body)

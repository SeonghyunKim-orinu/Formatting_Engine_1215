"""4차 예외 검증에서 나온 것 (12-17, 사용자 지시: 규정대로).

F1: 인쇄 쪽 경계가 수식 구간 가장자리(닫는 지시자 뒤·여는 지시자 앞)이고 빈칸이 없으면(join none) 나뉜 낱말이 아니다 —
    Nemeth 4.8.2는 지시자 옆에서 줄을 바꿀 때 아무 표시도 붙이지 않는다. ⠤(Nemeth 빼기)나 주소 줄 이음 ⠐를 붙이지 않음.
    LaTeX 역빗금을 컴퓨터 주소(\\)로 보지도 않음.
F2: 원고 글자 \\( \\)가 ueb에서 수식으로 읽히는지 표제·running head도 본다 (N2·E 보강, MATH_UNREAD).
F3: 가운데 제목 줄 끝에 여는 지시자를 두지 않는다 — 줄이 닫는 지시자로 시작해 `⠸⠱⠸⠩`로 붙은 경우도 (Nemeth 4.8.1, H 보강).
"""
import pytest

from en_braille_formats.common.brf import BLANK, to_unicode
from en_braille_formats.layout.lines import make_line
from en_braille_formats.model import ir
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


class Map:
    def __init__(self, m):
        self.m = {k: to_unicode(v) for k, v in m.items()}

    def translate(self, texts, **kw):
        return [self.m[t] for t in texts]


class Any:
    def translate(self, texts, **kw):
        return ["⠿" for _ in texts]


def split_ir(front, back, join="space"):
    return {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": front},
                                   {"type": "page", "n": "2"},
                                   {"type": "para", "text": back, "cont": True, "join": join}]}


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="F1 전")
def test_f1_print_boundary_at_math_edge_without_space_is_not_a_divided_word():
    tr = translate_blocks(ir.validate(split_ir(r"First \(x = 1\)", r"\(y = 2\) next.", join="none")), Map({
        r"First \(x = 1\)\(y = 2\) next.": ",F/ _% X .K #1 _:_% Y .K #2 _: NEXT4",
        r"First \(x = 1\)": ",F/ _% X .K #1 _:", r"\(y = 2\) next.": "_% Y .K #2 _: NEXT4"}))
    assert tr.nodes[1].units[0] == to_unicode(",F/ _% X .K #1 _:")
    assert tr.nodes[3].units[0] == to_unicode("_% Y .K #2 _: NEXT4")
    assert not tr.nodes[1].page_split_word
    assert "PAGE_SPLIT_WORD" not in {a.code for a in tr.alerts.items}


@pytest.mark.rule("R01-091")
def test_f1_plain_word_split_keeps_hyphen():
    """수식 가장자리가 아니면 E-1 기본값 그대로(⠤)."""
    tr = translate_blocks(ir.validate(split_ir("The won", "der is.", join="none")), Map({
        "The wonder is.": ",! WOND] IS4", "The won": ",! WON", "der is.": "D] IS4"}))
    assert tr.nodes[1].units[0].endswith("⠤")


@pytest.mark.xfail(strict=True, reason="F2 전")
@pytest.mark.parametrize("key", ["title", "running_head"])
def test_f2_literal_paren_in_meta_is_asked(key):
    tr = translate_blocks(ir.validate({"meta": {**META, key: r"Using \\(x\\)"},
                                       "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "Text."}]}), Any())
    assert [a.code for a in tr.alerts.items] == ["MATH_UNREAD"]


@pytest.mark.xfail(strict=True, reason="F3 전")
def test_f3_centered_line_starting_with_close_does_not_end_with_open():
    ln = make_line(to_unicode("_:_% H+I+J+K+L+M _:"), 1, 14, full_width=14, centered=True)
    assert not ln.text.rstrip(BLANK).endswith("⠸⠩"), ln.text
    assert len(ln.text) <= 14

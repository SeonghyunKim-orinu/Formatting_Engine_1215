"""3차 예외 검증에서 나온 것 (12-17, 사용자 지시: 규정대로).

A·B: 나뉜 단락의 경계 찾기 — ueb는 구간 사이 빈칸을 없애고(`⠸⠱⠸⠩`), ueb_technical은 조각만 점역하면 1급 표시 ⠰·빈칸이
     달라진다. 빈칸·⠰을 빼고 「앞 + 뒤 = 전체」가 앞뒤 모두 맞으면 그 자리 (§1.10.1·R01-091 인쇄본 자리).
E:   원고 글자 \\(와 진짜 수식의 \\)를 ueb가 짝지으면(짝 수는 같아도 자리가 다름) MATH_UNREAD (N2 보강).
H:   가운데 제목 줄 끝에는 억지로라도 여는 지시자를 두지 않는다 (Nemeth 4.8.1).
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


def split_ir(front, back, join="space"):
    return {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": front},
                                   {"type": "page", "n": "2"},
                                   {"type": "para", "text": back, "cont": True, "join": join}]}


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="A 전")
def test_a_boundary_between_glued_spans():
    tr = translate_blocks(ir.validate(split_ir(r"First \(x = 1\)", r"\(y = 2\) next.")), Map({
        r"First \(x = 1\) \(y = 2\) next.": ",F/ _% X .K #1 _:_% Y .K #2 _: NEXT4",
        r"First \(x = 1\)": ",F/ _% X .K #1 _:", r"\(y = 2\) next.": "_% Y .K #2 _: NEXT4"}))
    assert "CUT_UNSURE" not in {a.code for a in tr.alerts.items}
    assert tr.nodes[1].units[0] == to_unicode(",F/ _% X .K #1 _:")
    assert tr.nodes[3].units[0] == to_unicode("_% Y .K #2 _: NEXT4")


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="B 전")
def test_b_ueb_technical_pieces_differ_by_grade1_and_spaces():
    tr = translate_blocks(ir.validate(split_ir(r"Value \(x +", r"y = 2\) end.")), Map({
        r"Value \(x + y = 2\) end.": ',VALUE X"6Y "7 #B 5D4',
        r"Value \(x +": ",VALUE _*\"<X +",   # 첫 조각 단독(쓰이지 않음)
        r"Value \(x +\)": ',VALUE ;X "6', r"\(y = 2\) end.": ';Y "7 #B 5D4'}), math_mode="ueb_technical")
    assert "CUT_UNSURE" not in {a.code for a in tr.alerts.items}
    assert tr.nodes[1].units[0] == to_unicode(',VALUE X"6')
    assert tr.nodes[3].units[0] == to_unicode('Y "7 #B 5D4')


@pytest.mark.rule("R01-091")
def test_ab_contraction_across_boundary_is_still_unsure():
    """약자가 경계를 걸치면(meningitis) 여전히 CUT_UNSURE — E-1 자리."""
    tr = translate_blocks(ir.validate(split_ir("The menin", "gitis spreads.", join="none")), Map({
        "The meningitis spreads.": ",! M5+ITIS SPR1DS4", "The menin": ",! M5IN", "gitis spreads.": "GITIS SPR1DS4"}))
    assert "CUT_UNSURE" in {a.code for a in tr.alerts.items}


@pytest.mark.xfail(strict=True, reason="E 전")
def test_e_literal_paren_paired_with_real_math_close_is_asked():
    class Any:
        def translate(self, texts, **kw):
            return ["⠿" for _ in texts]
    tr = translate_blocks(ir.validate({"meta": META, "body": [{"type": "page", "n": "1"},
                                       {"type": "para", "text": r"Open C:\\(dir)\file and \(x\) then $5."}]}), Any())
    assert [a.code for a in tr.alerts.items] == ["MATH_UNREAD"]


@pytest.mark.xfail(strict=True, reason="H 전")
def test_h_centered_line_never_ends_with_opening_switch():
    text = to_unicode("_% A+B+C+D+E+F+G+H+I+J .K K _:")
    rest, lines = text, []
    while rest:
        ln = make_line(rest, 1, 14, full_width=14, centered=True)
        lines.append(ln.text.rstrip(BLANK))
        rest = ln.rest
    assert not any(ln.endswith("⠸⠩") for ln in lines), lines
    assert all(len(ln) <= 14 for ln in lines)

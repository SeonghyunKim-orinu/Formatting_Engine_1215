"""8차 예외 검증 (12-17, 사용자 지시: 규정대로): 인쇄 쪽 경계에서 나뉜 낱말(join none)의 경계 찾기.

이은 점역에서는 나뉜 낱말이 약자 하나가 되어(w|ith → ⠾) 경계를 못 찾고, 원문 길이 비율로 짐작한 자리에 ⠤를 붙였다 —
엉뚱한 낱말 뒤(CHILDREN-)나 여러 칸 지시자 가운데(⠸⠤|⠱, 수식이 깨짐)에도.

W1: E-1 기본값(줄 끝 나눔 규칙 준용, UEB §10.13 — 나눈 자리를 걸치는 약자는 쓰지 않음, 조각마다 점역:
    14_section10_contractions.md 「disobedient ⠲⠕⠤ ⠃⠫⠊⠢⠞」): 앞 조각의 마지막 낱말 앞과 뒤 조각의 첫 낱말 뒤가 이은
    점역과 같으면, 나뉜 낱말은 조각별 점역으로 — 앞 조각 + ⠤ | 뒤 조각. CUT_UNSURE 없음, PAGE_SPLIT_WORD(E-1).
W2: 그래도 못 찾으면 짐작 자리는 수식 밖 빈칸으로만, 낱말을 나누지 않으므로 ⠤도 없음 (CUT_UNSURE).
"""
import pytest

from en_braille_formats.common.brf import NEM_CLOSE, NEM_OPEN, to_unicode
from en_braille_formats.model import ir
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


class Map:
    def __init__(self, m):
        self.m = {k: to_unicode(v) for k, v in m.items()}

    def translate(self, texts, **kw):
        return [self.m[t] for t in texts]


def split_ir(front, back, join="none"):
    return ir.validate({"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": front},
                                               {"type": "page", "n": "2"},
                                               {"type": "para", "text": back, "cont": True, "join": join}]})


def codes(tr):
    return {a.code for a in tr.alerts.items}


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="W1 전")
def test_w1_contracted_word_divided_by_pieces():
    tr = translate_blocks(split_ir("Children w", "ith us."), Map({
        "Children with us.": ",*N ) US4", "Children w": ",*N W", "ith us.": "I? US4"}))
    assert tr.nodes[1].units[0] == to_unicode(",*N W-")
    assert tr.nodes[3].units[0] == to_unicode("I? US4")
    assert codes(tr) == {"PAGE_SPLIT_WORD"}


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="W1 전")
def test_w1_meningitis_pieces():
    tr = translate_blocks(split_ir("The menin", "gitis spreads."), Map({
        "The meningitis spreads.": ",! M5+ITIS SPR1DS4", "The menin": ",! M5IN", "gitis spreads.": "GITIS SPR1DS4"}))
    assert tr.nodes[1].units[0] == to_unicode(",! M5IN-")
    assert tr.nodes[3].units[0] == to_unicode("GITIS SPR1DS4")
    assert "CUT_UNSURE" not in codes(tr)


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="W2 전")
def test_w2_unsure_guess_stays_outside_math_and_adds_no_hyphen():
    # 조각 점역이 이은 점역과 전혀 맞지 않는 가상 점자: 비율 짐작 자리가 수식 안에 떨어지는 경우
    front = r"Under \(a + b + c + d + e + f + g\) unders"
    tr = translate_blocks(split_ir(front, "tanding x."), Map({
        front + "tanding x.": ",UND] _% A+B+C+D+E+F+G _: UNDERSTANDING X4",
        front: "?", "tanding x.": "?"}))
    head, tail = tr.nodes[1].units[0], tr.nodes[3].units[0]
    assert head.count(NEM_OPEN) == head.count(NEM_CLOSE) and tail.count(NEM_OPEN) == tail.count(NEM_CLOSE)
    assert not head.endswith("⠤")
    assert "CUT_UNSURE" in codes(tr) and "PAGE_SPLIT_WORD" not in codes(tr)


@pytest.mark.rule("R01-091")
def test_rest_differs_falls_back():
    """나뉜 낱말 밖도 이은 점역과 다르면(대문자 구간 등) 조각을 쓰지 않는다."""
    tr = translate_blocks(split_ir("AB CD w", "ith EF."), Map({
        "AB CD with EF.": ",,,AB CD ) EF4,'", "AB CD w": ",,AB ,,CD W", "ith EF.": "I? ,,EF4"}))
    assert "CUT_UNSURE" in codes(tr)

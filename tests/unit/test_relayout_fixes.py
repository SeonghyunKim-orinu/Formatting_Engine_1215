"""다시 놓아 보기(BANA 공식 BRF 예시 → 걷어내기 → 엔진, 12-21)에서 나온 엔진 결함의 재현 시험."""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import to_brf
from en_braille_formats.translate import translators


@pytest.mark.rule("R01-097")
@pytest.mark.rule("R01-099")
@pytest.mark.parametrize("style", ["indented", "blocked"])
def test_r01_099_no_blank_after_indicator_for_continued_paragraph(style):
    """원본 쪽을 넘어 이어지는 단락의 뒷부분 앞에는 쪽 바뀜 표시 뒤 빈 줄을 두지 않는다.

    §1.11.3 a(R01-097, 통합본:775): 쪽 바뀜 표시는 빈 줄 사용을 바꾸지 않는다.
    §1.11.3 c(R01-099, 통합본:777): 새 인쇄 쪽이 앞에 빈 줄이 오는 **서식으로 시작할 때만** 표시 뒤 빈 줄.
    이어지는 단락은 새 서식의 시작이 아니다 — 블록 단락(1-1, 앞 빈 줄 있음)도 마찬가지. Example 1-9(공식 BRF 01장 32쪽)·
    Example 16-9(16장 19쪽)는 표시 바로 다음 줄에 글이 이어진다.
    """
    ir = {"meta": {}, "body": [
        {"type": "para", "style": "indented", "text": "x"},
        {"type": "page", "n": "21"},
        {"type": "para", "style": style, "text": "aa"},
        {"type": "page", "n": "22"},
        {"type": "para", "style": style, "cont": True, "join": "space", "text": "bb"}]}
    tr = translators.DictTranslator({"x": "⠭", "aa": "⠁⠁", "bb": "⠃⠃", "aa bb": "⠁⠁⠀⠃⠃"})
    lines = [to_brf(ln).rstrip() for ln in api.format_ir(ir, tr, end_statement=False).pages[0]]
    k = lines.index("-------------------------------------#BB")
    assert lines[k + 1] == "BB"


@pytest.mark.rule("R01-099")
@pytest.mark.rule("R01-106")
def test_r01_099_blank_after_unnumbered_indicator():
    """번호 없는 원본 쪽의 쪽 바뀜 표시(줄 전체 ⠤, §1.11.6 a, R01-106) 뒤에도 빈 줄 규칙은 같다 (왕복 검증 12-21).

    §1.11.3 c(R01-099, 통합본:777): 새 인쇄 쪽이 앞에 빈 줄이 오는 서식(블록 단락)으로 시작하면 표시 뒤에 빈 줄.
    번호 있는 표시에는 두고 있었으나 번호 없는 표시에는 두지 않아, 종이로는 앞 단락의 이어짐과 가를 수 없었다.
    """
    def lines(n):
        ir = {"meta": {}, "body": [
            {"type": "page", "n": "1"},
            {"type": "para", "style": "indented", "text": "x"},
            {"type": "page", "n": n, **({"kind": "unnumbered"} if n is None else {})},
            {"type": "para", "style": "blocked", "text": "aa"}]}
        tr = translators.DictTranslator({"x": "⠭", "aa": "⠁⠁"})
        return [to_brf(ln).rstrip() for ln in api.format_ir(ir, tr, end_statement=False).pages[0]]
    numbered, unnumbered = lines("2"), lines(None)
    k = numbered.index("--------------------------------------#B")
    assert numbered[k + 1:k + 3] == ["", "AA"]
    k = unnumbered.index("-" * 40)
    assert unnumbered[k + 1:k + 3] == ["", "AA"]

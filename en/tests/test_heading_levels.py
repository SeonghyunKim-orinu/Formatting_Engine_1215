"""제목 단계가 셋보다 많은 문서 (12-28 W44, R04-004 · R04-005).

§4.2.1: 인쇄 제목이 셋보다 많은 단계면 cell-7은 가장 낮은 단계에만 쓰고, 가운데 제목을 하위 단계까지 넓힌다.
엔진: 문서에 쓰인 제목 단계를 세어 셋 이하면 지금처럼 단계 번호대로(1 가운데 · 2 cell-5 · 3 cell-7),
넷 이상이면 가장 낮은 단계 cell-7, 그 바로 위 cell-5, 나머지 위 단계는 모두 가운데로 놓는다.
IR의 level은 원고 값 그대로이고 바뀌는 것은 점자 서식뿐이다.
"""
import pytest

from en_braille_formats import config, ir
from en_braille_formats import pipeline as api
from en_braille_formats.alerts import Alerts
from en_braille_formats.layout import blocks as B
from en_braille_formats.layout.braille_text import translate_blocks
from en_braille_formats.translate import DictTranslator
from helpers import brf_pages

C, C5, C7 = "heading_center", "heading_cell5", "heading_cell7"


def kinds(levels, overrides=None):
    """제목 단계 목록 → 블록 서식 목록 (본문 단락 하나씩 사이에 둠)."""
    cfg = config.load(overrides=overrides)
    body = []
    for k, lv in enumerate(levels):
        body += [{"type": "heading", "level": lv, "text": f"H{k}"}, {"type": "para", "text": f"P{k}", "style": "indented"}]
    doc = ir.validate({"meta": {"language": "en"}, "body": body})
    sents = {f"H{k}": "⠓" for k in range(len(levels))} | {f"P{k}": "⠏" for k in range(len(levels))}
    tr = translate_blocks(doc, DictTranslator(sents))
    items = B.build_blocks(doc, tr, cfg, Alerts())
    return [it.kind for it in items if isinstance(it, B.Block) and it.kind.startswith("heading")]


@pytest.mark.rule("R04-004")
def test_four_levels_extend_centered_and_keep_cell7_for_the_lowest():
    assert kinds([1, 2, 3, 4]) == [C, C, C5, C7]


@pytest.mark.rule("R04-004")
@pytest.mark.rule("R04-005")
def test_six_levels_lowest_two_are_cell5_and_cell7_rest_centered():
    assert kinds([1, 2, 3, 4, 5, 6]) == [C, C, C, C, C5, C7]


@pytest.mark.rule("R04-004")
def test_levels_are_counted_by_what_the_document_uses_not_the_numbers():
    """1·2·3·5단계(4단계 없음)도 네 단계 — 5단계가 가장 낮은 단계."""
    assert kinds([1, 2, 3, 5, 3, 1]) == [C, C, C5, C7, C5, C]


@pytest.mark.parametrize("levels, want", [
    ([1], [C]),
    ([1, 2], [C, C5]),
    ([1, 2, 3], [C, C5, C7]),
    ([2], [C5]),                     # 지침 예시 조각처럼 2단계만 — 지금처럼 단계 번호대로
    ([2, 4], [C5, C7]),              # 단계 번호에 빈칸 — 셋 이하라 지금처럼
    ([1, 3, 3, 1], [C, C7, C7, C]),
])
def test_three_or_fewer_levels_keep_the_level_numbers(levels, want):
    assert kinds(levels) == want


def test_user_heading_table_is_used_for_the_lowest_levels():
    """설정으로 바꾼 표도 같은 규칙: 표의 마지막 두 서식이 가장 낮은 두 단계, 첫 서식이 나머지."""
    ov = {"headings": {"levels": [C, C, C7]}}
    assert kinds([1, 2], ov) == [C, C]
    assert kinds([1, 2, 3, 4], ov) == [C, C, C, C7]


def test_four_levels_place_each_heading_at_its_cell_and_keep_braille():
    """1~4단계 원고: 1·2단계 가운데, 3단계 5칸, 4단계 7칸. 점자 보존·lint 통과, IR level은 그대로."""
    data = {"meta": {"language": "en"}, "body": [
        {"type": "heading", "level": 1, "text": "One"}, {"type": "heading", "level": 2, "text": "Two"},
        {"type": "heading", "level": 3, "text": "Three"}, {"type": "heading", "level": 4, "text": "Four"},
        {"type": "para", "text": "Body.", "style": "indented"}]}
    tr = DictTranslator.from_brf({"One": ",ONE", "Two": ",TWO", "Three": ",?REE", "Four": ",FOUR", "Body.": ",BODY4"})
    res = api.run(data, tr, end_statement=False)
    assert not res.engine_errors and not res.preserve_problems and not res.lint
    lines = brf_pages(res.pages)[0]
    at = {ln.strip(): len(ln) - len(ln.lstrip(" ")) for ln in lines if ln.strip()}
    assert at[",ONE"] > 6 and at[",TWO"] > 6          # 가운데
    assert at[",?REE"] == 4 and at[",FOUR"] == 6      # cell-5, cell-7
    assert [n["level"] for n in data["body"] if n["type"] == "heading"] == [1, 2, 3, 4]


# ---- 원고 제목 단계 사이의 빈칸 (12-29 W44 남은 것) -----------------------------------------------------
# 원고(DOCX·PDF)에서 읽은 IR은 가장 높은 단계를 그대로 두고 그 아래 빈칸을 채운다. 손 IR·골든(지침 예시 조각)은 그대로.

def _reader_levels(*levels):
    from en_braille_formats import document as d
    items = []
    for k, lv in enumerate(levels):
        items += [("text", (f"Head {k}", 12, False, False), lv), ("text", (f"Body {k}.", 12, False, False), None)]
    return d.build_ir({"items": items})


@pytest.mark.rule("R04-004")
@pytest.mark.parametrize("given, want", [((2, 4), [2, 3]), ((1, 3), [1, 2]), ((2, 3, 5), [2, 3, 4]),
                                         ((3, 3), [3, 3]), ((1, 2, 3), [1, 2, 3]), ((1, 3, 5, 6), [1, 2, 3, 4])])
def test_reader_closes_gaps_between_heading_levels(given, want):
    data = _reader_levels(*given)
    assert [n["level"] for n in data["body"] if n["type"] == "heading"] == want
    ir.validate(data)


def test_reader_gap_closing_keeps_title_choice():
    """서명 줄은 원고의 개요 수준 1에서만 고른다 — 2·4단계만 있는 원고는 서명 줄이 없던 그대로."""
    assert _reader_levels(2, 4)["meta"]["title"] is None
    assert _reader_levels(1, 3)["meta"]["title"] == "Head 0"


def test_hand_ir_levels_are_not_closed():
    """손 IR(지침 예시 조각 2단계만)은 그대로 cell-5."""
    assert kinds([2, 2]) == [C5, C5]


def test_reader_gap_closing_moves_cell7_to_cell5():
    """「제목 1·3」 원고: 3단계가 cell-7로 건너뛰지 않고 cell-5."""
    data = _reader_levels(1, 3)
    data["meta"]["title"] = None
    res = api.run(data, DictTranslator({"Head 0": "⠓", "Head 1": "⠛", "Body 0.": "⠏", "Body 1.": "⠟"}), end_statement=False)
    lines = brf_pages(res.pages)[0]
    at = {ln.strip(): len(ln) - len(ln.lstrip(" ")) for ln in lines if ln.strip()}
    assert at["G"] == 4, lines                       # cell-5 (0부터 4칸)


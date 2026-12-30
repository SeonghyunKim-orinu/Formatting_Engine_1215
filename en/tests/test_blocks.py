"""블록 서식 적용 (할 일 2-4). IR → 사전 번역기 → 쪽까지 거쳐 칸 위치를 본다.

단락 3-1·1-1(R01-079·080·081·082), 문맥 전환(R01-084·085), 종결선(R01-026·027), 단순 목록(R08-009~011).
"""
import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats import translate as translators
from helpers import CFG, brf_pages

WORDS = {
    "One.": "\\e4",            # 사전 원문 → BRF 점자 (지침 표기 아님, 시험용 짧은 낱말)
    "Two.": "\\o4",
    "Three.": ",?ree4",
    "Item a": ",item a",
    "Item b": ",item b",
    "* * *": "99 99 99",
}
TR = translators.DictTranslator.from_brf({k: v for k, v in WORDS.items()})


def para(text, style="indented"):
    return {"type": "para", "style": style, "text": text}


def fmt(*body):
    res = api.run({"meta": {"language": "en"}, "body": list(body)}, TR, end_statement=False)
    assert not res.engine_errors and not res.lint and res.preserve_ok
    page = brf_pages(res.pages)[0]
    return res, page[:-1] if page[-1].strip().startswith("#") else page   # 25줄 번호 줄 빼기


@pytest.mark.rule("R01-079")
@pytest.mark.rule("R01-080")
@pytest.mark.rule("R01-081")
def test_indented_3_1_and_blocked_1_1_with_blank_before_blocked():
    _, p = fmt(para("One."), para("Two.", "blocked"), para("Three."))
    assert p[:4] == ["  \\E4", "", "\\O4", "  ,?REE4"]


@pytest.mark.rule("R01-081")
def test_no_blank_between_cell5_heading_and_blocked_para():
    _, p = fmt(para("One."), {"type": "heading", "level": 2, "text": "Two."}, para("Three.", "blocked"))
    assert p[:4] == ["  \\E4", "", "    \\O4", ",?REE4"]


@pytest.mark.rule("R01-082")
def test_all_blocked_becomes_indented_and_asks():
    res, p = fmt(para("One.", "blocked"), para("Two.", "blocked"))
    assert p[:2] == ["  \\E4", "  \\O4"]
    assert [a.code for a in res.asks] == ["BLOCK_TO_INDENTED"]


@pytest.mark.rule("R01-084")
def test_context_break_as_blank_line():
    _, p = fmt(para("One."), {"type": "break", "kind": "context"}, para("Two."))
    assert p[:3] == ["  \\E4", "", "  \\O4"]


@pytest.mark.rule("R01-085")
@pytest.mark.rule("R01-086")
def test_context_break_symbol_centered_on_own_line():
    _, p = fmt(para("One."), {"type": "break", "kind": "context", "symbol": "* * *"}, para("Two."))
    sym = "99 99 99"
    pad = (CFG.cells_per_line - len(sym)) // 2
    assert p[:3] == ["  \\E4", " " * pad + sym, "  \\O4"]


@pytest.mark.rule("R01-026")
@pytest.mark.rule("R01-027")
def test_termination_line_centered_without_blank_lines():
    _, p = fmt(para("One."), {"type": "break", "kind": "termination"}, para("Two."))
    line = '"' + "3" * 12
    pad = (CFG.cells_per_line - len(line)) // 2
    assert p[:3] == ["  \\E4", " " * pad + line, "  \\O4"]


@pytest.mark.rule("R08-009")
@pytest.mark.rule("R08-010")
@pytest.mark.rule("R08-011")
def test_simple_list_1_3_with_blank_before_and_after():
    _, p = fmt(para("One."), {"type": "list", "items": [{"text": "Item a"}, {"text": "Item b"}]},
               para("Two."))
    assert p[:6] == ["  \\E4", "", ",ITEM A", ",ITEM B", "", "  \\O4"]


@pytest.mark.rule("R08-009")
def test_long_list_item_runs_over_to_cell_3():
    long = " ".join(["Item a"] * 8)
    tr = translators.DictTranslator.from_brf({**WORDS, long: " ".join([",item a"] * 8)})
    res = api.run({"meta": {"language": "en"},
                         "body": [{"type": "list", "items": [{"text": long}]}]}, tr, end_statement=False)
    p = brf_pages(res.pages)[0]
    assert p[0].startswith(",ITEM A") and p[1].startswith("  ,ITEM A")


# ---- 5-1 제목 수준 → 점자 제목 대응표 (설정) -----------------------------------
@pytest.mark.rule("R04-003")
@pytest.mark.rule("R04-005")
def test_heading_levels_follow_config_order():
    body = [{"type": "heading", "level": lv, "text": t} for lv, t in ((1, "One."), (2, "Two."), (3, "Three."))]
    body.append(para("One."))
    res = api.run({"meta": {"language": "en"}, "body": body}, TR, end_statement=False)
    p = brf_pages(res.pages)[0]
    assert p[0].startswith(" " * 3) and p[0].strip() == "\\E4"           # 가운데
    assert p[2] == "    \\O4" and p[3] == "      ,?REE4"                 # cell-5, cell-7 (빈 줄 없음 RC-027)


def test_heading_levels_can_be_changed_in_config():
    """설정으로 제목 서식 표를 바꿀 수 있다. R04-004 규칙 동작은 test_heading_levels.py (12-28 W44)."""
    cfg = config.load(overrides={"headings": {"levels": ["heading_center", "heading_center", "heading_cell7"]}})
    body = [{"type": "heading", "level": 2, "text": "Two."}, para("One.")]
    res = api.run({"meta": {"language": "en"}, "body": body}, TR, cfg, end_statement=False)
    p = brf_pages(res.pages)[0]
    assert p[0].strip() == "\\O4" and p[0].startswith("   ")

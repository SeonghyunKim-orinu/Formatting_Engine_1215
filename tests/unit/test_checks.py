"""결과 검사 (할 일 3-7): lint가 위반을 잡고, 점자 보존 검사가 잃거나 바뀐 점자를 잡는지 본다."""
import pytest

from en_braille_formats.check import lint, preserve
from en_braille_formats.common.brf import to_unicode as U
from helpers import B, CFG, M, lines_of, run, x

N, C = CFG.lines_per_page, CFG.cells_per_line


@pytest.fixture
def made():
    items = [M("1"), B("para_indented", lines_of([C - 2 - 5] + [C] * 30)),
             M("2"), B("list_item", "item"), B("para_indented", "two")]
    res, pages = run(items)
    return res, pages


def test_clean_result_has_no_violations(made):
    res, pages = made
    assert lint.check(pages, CFG, [p.print_label for p in res.pages]) == []
    assert preserve.check(res.blocks, pages, res.placements) == []


@pytest.mark.rule("R01-051")
def test_lint_catches_too_long_line_and_too_many_lines(made):
    res, pages = made
    bad = [list(p) for p in pages]
    bad[0][3] = bad[0][3] + "⠁" * C
    bad[1].append("")
    out = lint.check(bad, CFG)
    assert any("줄 4" in v and "칸" in v for v in out)
    assert any(f"{N + 1}줄" in v for v in out)


def test_lint_catches_non_braille_character(made):
    res, pages = made
    bad = [list(p) for p in pages]
    bad[0][2] = "abc"
    assert any("점자가 아닌 글자" in v for v in lint.check(bad, CFG))


@pytest.mark.rule("R01-137")
@pytest.mark.rule("R01-143")
def test_lint_catches_missing_or_crowded_braille_page_number(made):
    res, pages = made
    bad = [list(p) for p in pages]
    bad[0][N - 1] = "⠀" * C                                       # 번호 없음
    bad[1][N - 1] = "⠁" * (C - 2) + U("#b")                       # 번호 앞 빈칸 0칸
    out = lint.check(bad, CFG)
    assert any(v.startswith("쪽 1") and "R01-137" in v for v in out)
    assert any(v.startswith("쪽 2") and "R01-143" in v for v in out)


@pytest.mark.rule("R01-092")
def test_lint_catches_wrong_print_page_number(made):
    res, pages = made
    bad = [list(p) for p in pages]
    bad[1][0] = bad[1][0][:-1] + "⠀"
    out = lint.check(bad, CFG, [p.print_label for p in res.pages])
    assert any(v.startswith("쪽 2 줄 1") for v in out)


@pytest.mark.rule("R01-096")
def test_lint_catches_short_indicator(made):
    res, pages = made
    bad = [list(p) for p in pages]
    bad[1][5] = "⠤" * 10 + U("#b")
    assert any("R01-096" in v for v in lint.check(bad, CFG))


@pytest.mark.rule("R01-002")
def test_preserve_catches_changed_cell(made):
    res, pages = made
    bad = [list(p) for p in pages]
    bad[0][5] = bad[0][5].replace("⠭", "⠽", 1)
    assert preserve.check(res.blocks, bad, res.placements)


@pytest.mark.rule("R01-002")
def test_preserve_catches_lost_line(made):
    res, pages = made
    placements = [p for p in res.placements if not (p.page == 1 and p.line == 7)]
    assert preserve.check(res.blocks, pages, placements)


# ---- 5-3 제목 검사 -----------------------------------------------------------
@pytest.mark.rule("R04-029")
@pytest.mark.rule("R04-038")
def test_lint_forbidden_heading_pairs():
    out = lint.check_headings(["heading_cell5", "heading_center", "para_indented",
                               "heading_cell7", "heading_cell7", "para_indented"], [])
    assert any("R04-029" in v for v in out) and any("R04-038" in v for v in out)
    assert lint.check_headings(["heading_center", "heading_cell5", "heading_cell7", "para_indented"], []) == []


@pytest.mark.rule("R04-016")
def test_lint_heading_alone_at_page_end():
    page1 = ["para_indented"] * 23 + ["blank", "heading_cell5"]
    page2 = ["para_indented"] + [""] * 24
    assert any("R04-016" in v for v in lint.check_headings([], [page1, page2]))
    page1_ok = ["para_indented"] * 22 + ["blank", "heading_cell5", "para_indented"]
    assert lint.check_headings([], [page1_ok, page2]) == []


@pytest.mark.rule("R04-016")
@pytest.mark.rule("R04-017")
def test_engine_moves_heading_to_keep_text_on_same_page():
    items = [B("para_indented", lines_of([C - 2] + [C] * 22)),          # 1~23줄
             B("heading_cell5", ",head"), B("para_indented", "text")]
    res, pages = run(items)
    tags = [p.tags for p in res.pages]
    assert lint.check_headings([b.kind for b in res.blocks], tags) == []
    assert "heading_cell5" not in res.pages[0].tags                     # 24줄 빈 줄 + 25줄 제목은 안 됨
    assert res.pages[1].tags[0] == "heading_cell5" and res.pages[1].tags[1] == "para_indented"


# ---- 검수(무작위 원고)에서 찾은 R04-016 위반 재현 --------------------------------
def _heading_kept(items, **kw):
    res, pages = run(items, **kw)
    return lint.check_headings([], [p.tags for p in res.pages]), res


@pytest.mark.rule("R04-016")
@pytest.mark.rule("R04-052")
def test_heading_run_moves_together_with_text():
    items = [B("para_indented", lines_of([C - 2] + [C] * 20)),          # 1~21줄
             B("heading_center", ",one"), B("heading_center", ",two"),   # 22·23줄(앞 빈 줄 없음 조합)
             B("heading_cell5", ",three"), B("para_indented", "text")]
    out, res = _heading_kept(items)
    assert out == []
    assert res.pages[1].tags[0].startswith("heading")                    # 제목 셋이 함께 다음 쪽으로


@pytest.mark.rule("R04-016")
def test_heading_before_page_change_keeps_text_on_same_page():
    items = [B("para_indented", lines_of([C - 2] + [C] * 21)),          # 1~22줄
             B("heading_cell5", ",head"), M("2"), B("para_indented", "text")]
    out, res = _heading_kept(items)
    assert out == []


@pytest.mark.rule("R04-016")
@pytest.mark.rule("R01-088")
def test_heading_moves_when_first_word_does_not_fit_line_25():
    items = [B("para_indented", lines_of([C - 2] + [C] * 21)),          # 1~22줄
             B("heading_cell7", ",head"),                                # 23·24줄(앞 빈 줄 + 제목)
             B("para_indented", x(C - 4))]                               # 25줄(35칸)에 못 들어가는 첫 낱말
    out, res = _heading_kept(items)
    assert out == []

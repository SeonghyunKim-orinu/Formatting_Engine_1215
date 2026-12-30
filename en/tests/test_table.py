"""표 서식 1단계 (12-24 /expand-scope 표, 사용자 결정): 병합 없는 단순 표만.

줄 너비에 들어가면 칸 표(§11.2·11.4·11.5·11.6), 아니면 목록형(§11.16). 상자 선 없이 앞뒤 빈 줄,
전사자 주는 설정의 고정 문장을 ⠈⠨⠣ … ⠈⠨⠜로 감싸 7-5. 열 제목 행 표시가 없으면 첫 행을 열 제목으로 보고 알림.
기대 줄은 BRF로 적고 유니코드로 바꿔 비교한다(LetterTr: 글자 하나 → 점자 한 칸).
"""
import zipfile

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.brf import BLANK, to_unicode
from en_braille_formats import document as d
from en_braille_formats import ir

TN_OPEN, TN_CLOSE = "⠈⠨⠣", "⠈⠨⠜"


class Tr:
    """사전에 있으면 그 점자(BRF로 적음), 없으면 글자 하나 → 점자 한 칸. 보낸 글을 모두 적어 둔다."""

    def __init__(self, entries=None):
        self.d = {k: to_unicode(v) for k, v in (entries or {}).items()}
        self.sent = []

    def translate(self, texts, math_mode=None):
        self.sent += texts
        return [self.d.get(t, to_unicode(t.lower())) for t in texts]


def E(text):
    """LetterTr로 점역한 점자."""
    return to_unicode(text.lower())


def table(rows, header_rows=1):
    return {"type": "table", "rows": rows, "header_rows": header_rows}


def run(body, tr=None, **page):
    res = api.run({"meta": {"language": "en", "title": None}, "body": body}, tr or Tr(),
                        overrides={"page": page} if page else None, end_statement=False)
    assert res.engine_errors == []
    assert res.preserve_ok, res.preserve_problems
    assert res.lint == []
    return res


def body_lines(res, page=0):
    """쪽의 줄(쪽 번호 줄 25줄 제외), 끝 빈칸 없앰."""
    lines = res.pages[page][:-1]
    out = [ln.rstrip(BLANK) for ln in lines]
    while out and not out[-1]:
        out.pop()
    return out


def codes(res):
    return [a.code for a in res.findings + res.asks]


# ---- 칸 표 -------------------------------------------------------------------------------------------
EX_11_2 = {"Animal": ",animal", "Longest Life Span": ",l;ge/ ,life ,span", "30 days": '#cj "ds',
           "50 years": "#ej ye>s", "65 years": "#fe ye>s"}


@pytest.mark.rule("R11-004")
@pytest.mark.rule("R11-005")
@pytest.mark.rule("R11-006")
@pytest.mark.rule("R11-007")
@pytest.mark.rule("R11-037")
@pytest.mark.rule("R11-038")
@pytest.mark.rule("R11-042")
@pytest.mark.rule("R11-071")
@pytest.mark.rule("R11-080")
def test_example_11_2_simple_table_without_box():
    """Example 11-2(통합본:6384) 상자 선을 뺀 표 본문: 첫 열 1칸, 열 사이 2칸, 열 너비 = 가장 넓은 항목, 열 제목 아래
    구분선 ⠐⠒⠒…(열 너비 전체)."""
    rows = [["Animal", "Longest Life Span"], ["mosquito", "30 days"], ["gorilla", "50 years"],
            ["elephant", "65 years"]]
    res = run([table(rows)], Tr(EX_11_2))
    assert body_lines(res) == [to_unicode(s) for s in [
        ",animal   ,l;ge/ ,life ,span",
        '"3333333  "33333333333333333',
        'mosquito  #cj "ds',
        "gorilla   #ej ye>s",
        "elephant  #fe ye>s"]]
    assert "TABLE_REFORMATTED" not in codes(res) and "TABLE_SKIPPED" not in codes(res)


@pytest.mark.rule("R11-009")
@pytest.mark.rule("R11-011")
def test_blank_line_before_and_after_table():
    """상자 없는 표 앞뒤에 빈 줄 하나씩 (R11-009). 한 쪽에 들어가는 표는 상자 선을 생략(R11-011, 사용자 결정)."""
    res = run([{"type": "para", "style": "indented", "text": "before"}, table([["a", "b"], ["c", "d"]]),
               {"type": "para", "style": "indented", "text": "after"}])
    assert body_lines(res) == [BLANK * 2 + E("before"), "", E("a") + BLANK * 2 + E("b"),
                               "⠐" + BLANK * 2 + "⠐", E("c") + BLANK * 2 + E("d"), "", BLANK * 2 + E("after")]


@pytest.mark.rule("R11-040")
@pytest.mark.rule("R11-041")
@pytest.mark.rule("R11-057")
@pytest.mark.rule("R11-067")
@pytest.mark.rule("R11-068")
@pytest.mark.rule("R11-070")
def test_runovers_in_a_narrow_column_table():
    """20칸: 열 제목은 2줄 안에서 같은 줄에 끝나고(아래로 맞춤) 이월도 열 왼쪽, 칸 글은 2줄 안·이월은 열보다 2칸 오른쪽,
    모든 칸은 행 제목이 끝나는 줄에서 시작. 짧은 칸 뒤는 안내점으로 열 너비를 채움(§11.6.1 f)."""
    rows = [["Name", "Kind of thing"], ["ab cd ef gh", "xy"], ["q", "long entry here"]]
    res = run([table(rows)], cells_per_line=20)
    assert body_lines(res) == [
        BLANK * 10 + E("kind of"),
        E("name") + BLANK * 6 + E("thing"),
        "⠐" + "⠒" * 7 + BLANK * 2 + "⠐" + "⠒" * 9,
        E("ab cd ef"),
        BLANK * 2 + E("gh") + BLANK + "⠐" * 3 + BLANK * 2 + E("xy"),       # 행 제목 넘김 줄 뒤 안내점 (12-29)
        E("q") + BLANK + "⠐" * 6 + BLANK * 2 + E("long entry"),
        BLANK * 12 + E("here")]


@pytest.mark.rule("R11-043")
def test_column_without_heading_has_no_separation_line():
    """열 제목이 없는 열(첫 행 칸이 빈 칸)에는 구분선이 없다."""
    res = run([table([["", "Total"], ["apples", "3"], ["pears", "4"]])])
    lines = body_lines(res)
    assert lines[0] == BLANK * 8 + E("total")
    assert lines[1] == BLANK * 8 + "⠐⠒⠒⠒⠒"


@pytest.mark.rule("R11-082")
@pytest.mark.rule("R11-083")
def test_blank_cell_is_guide_dots_across_the_column_with_a_note():
    """빈 칸은 열 너비 전체 안내점, 표 앞에 그 뜻을 알리는 전사자 주(설정 문장, 7-5, ⠈⠨⠣ … ⠈⠨⠜)."""
    res = run([table([["Alpha", "Beta"], ["x", ""], ["y", "z"]])])
    lines = body_lines(res)
    k = lines.index("")
    note = lines[:k]
    assert note[0].startswith(BLANK * 6 + TN_OPEN) and note[-1].endswith(TN_CLOSE)
    assert all(ln.startswith(BLANK * 4) and not ln.startswith(BLANK * 5) for ln in note[1:])
    assert BLANK.join(ln.strip(BLANK) for ln in note).startswith(TN_OPEN + E("a series of guide dots"))
    assert lines[k + 1:] == [E("alpha") + BLANK * 2 + E("beta"), "⠐⠒⠒⠒⠒" + BLANK * 2 + "⠐⠒⠒⠒",
                             E("x") + BLANK + "⠐" * 3 + BLANK * 2 + "⠐⠐⠐⠐", E("y") + BLANK + "⠐" * 3 + BLANK * 2 + E("z")]


@pytest.mark.rule("R11-018")
def test_table_that_fits_a_page_starts_on_the_next_page():
    """표는 가능하면 한 점자 쪽에: 이 쪽 남은 줄에 안 들어가고 새 쪽에 들어가면 다음 쪽에서 시작."""
    para = {"type": "para", "style": "indented", "text": " ".join(["abcd"] * 40)}
    rows = [["h", "k"]] + [[f"r{i}", "v"] for i in range(5)]
    res = run([para, table(rows)], lines_per_page=12)
    assert body_lines(res, 1)[:2] == [E("h") + BLANK * 3 + E("k"), "⠐⠒" + BLANK * 2 + "⠐"]   # 첫 열 너비 2 (r0)
    assert len(res.pages) == 2


@pytest.mark.rule("R11-019")
@pytest.mark.rule("R11-049")
@pytest.mark.rule("R11-061")
def test_long_table_repeats_column_headings_and_breaks_between_rows():
    """한 쪽보다 긴 표: 새 행 앞에서 나누고(행은 쪽 사이에서 나누지 않음) 이어지는 쪽 위에 열 제목과 구분선을 반복."""
    rows = [["h", "k"]] + [[f"r{i} aa bb cc", "v"] if i % 3 else [f"r{i}", "v"] for i in range(20)]
    res = run([table(rows)], cells_per_line=12, lines_per_page=10)
    head = [E("h") + BLANK * 10 + E("k"), "⠐" + "⠒" * 8 + BLANK * 2 + "⠐"]   # 첫 열 12 → 9칸으로 좁힘
    assert len(res.pages) > 2
    for p in range(len(res.pages)):
        lines = body_lines(res, p)
        assert lines[:2] == head
        assert not lines[2].startswith(BLANK)            # 쪽 첫 행이 앞 쪽 행의 이월 줄이 아님
        # 이월 줄(2칸 들여씀) 수 = 두 줄짜리 행 수 → 행을 쪽 사이에서 나누지 않음
        assert sum(ln.startswith(BLANK * 2) for ln in lines) == sum(E("aa bb") in ln for ln in lines)


# ---- 목록형 표 (넓은 표) --------------------------------------------------------------------------------
WIDE = [["N", "B"], ["abcdefghijkl", "mnopqrstuvwx"], ["ab", "cd"]]


@pytest.mark.rule("R11-176")
@pytest.mark.rule("R11-177")
@pytest.mark.rule("R11-181")
@pytest.mark.rule("R11-182")
@pytest.mark.rule("R11-183")
@pytest.mark.rule("R11-187")
@pytest.mark.rule("R11-189")
@pytest.mark.rule("R11-190")
def test_wide_table_becomes_listed_format():
    """줄 너비(20칸)에 칸 표가 들어가지 않으면 목록형: 표 앞 전사자 주(설정 문장), 행마다 앞 빈 줄, 첫 열 제목:행 제목은
    cell-5 제목, 항목이 하나인 열은 「열 제목: 항목」 1-3. TABLE_REFORMATTED로 알림."""
    res = run([table(WIDE)], cells_per_line=20)
    lines = body_lines(res)
    k = lines.index("")
    assert lines[:2] == [BLANK * 6 + TN_OPEN + E("print"), BLANK * 4 + E("format is")]
    assert lines[k - 1].endswith(TN_CLOSE)
    assert lines[k + 1:] == [BLANK * 4 + E("n:") + BLANK + E("abcdefghijkl"),
                             E("b:") + BLANK + E("mnopqrstuvwx"),
                             "",
                             BLANK * 4 + E("n:") + BLANK + E("ab"),
                             E("b:") + BLANK + E("cd")]
    assert "TABLE_REFORMATTED" in codes(res)


@pytest.mark.rule("R11-184")
def test_listed_column_with_several_entries_uses_1_5_and_3_5():
    """항목이 여럿인 열(칸 안 단락 여럿): 열 제목 1-5, 항목마다 3-5."""
    rows = [["N", "B"], ["abcdefghijkl", "mnopqrstuvwx\nyz"]]
    lines = body_lines(run([table(rows)], cells_per_line=20))
    assert lines[-3:] == [E("b:"), BLANK * 2 + E("mnopqrstuvwx"), BLANK * 2 + E("yz")]


@pytest.mark.rule("R11-185")
@pytest.mark.rule("R11-186")
def test_listed_blank_entry_is_three_guide_dots_and_noted():
    """목록형의 빈 항목은 붙여 쓴 안내점 셋, 그 뜻을 전사자 주에 (설정 문장)."""
    rows = [["N", "B"], ["abcdefghijkl", ""], ["ab", "mnopqrstuvwx"]]   # 20칸 칸 표에 안 들어감 → 목록형
    tr = Tr()
    res = run([table(rows)], tr, cells_per_line=20)
    assert E("b:") + BLANK + "⠐⠐⠐" in body_lines(res)
    assert any("three guide dots" in t for t in tr.sent)


@pytest.mark.rule("R11-188")
def test_listed_row_kept_on_one_page():
    """한 행의 모든 열은 가능하면 같은 점자 쪽에 (다음 쪽으로 옮김)."""
    rows = [["N", "B", "C"]] + [["abcdefghijkl", "mnopqrstuvwx", "ab cd"] for _ in range(6)]
    res = run([table(rows)], cells_per_line=20, lines_per_page=10)
    for p in range(len(res.pages)):
        lines = body_lines(res, p)
        rows_here = [ln for ln in lines if ln.startswith(BLANK * 4 + E("n:"))]
        assert len([ln for ln in lines if ln.startswith(E("c:"))]) == len(rows_here)


# ---- 열 제목 행 · 범위 밖 표 ---------------------------------------------------------------------------
def test_missing_header_mark_takes_first_row_as_headings_and_reports():
    """DOCX에 열 제목 행 표시가 없으면 첫 행을 열 제목으로 보고 TABLE_REFORMATTED로 알린다 (12-24 사용자 결정)."""
    res = run([table([["a", "b"], ["c", "d"]], header_rows=None)])
    assert body_lines(res)[1] == "⠐" + BLANK * 2 + "⠐"
    assert [a.code for a in res.findings].count("TABLE_REFORMATTED") == 1


def test_table_without_rows_is_still_skipped():
    """칸 글만 있는 표(병합·표 속 표·그림 등으로 리더가 rows를 주지 않음)는 지금처럼 TABLE_SKIPPED."""
    res = run([{"type": "para", "style": "indented", "text": "text"}, {"type": "table", "cells": ["a", "b"]}])
    assert "TABLE_SKIPPED" in codes(res)


def test_table_cells_are_translated_one_by_one():
    """칸 하나(칸 안 단락 하나)가 점역 단위 하나 — 칸끼리 이어 보내지 않는다."""
    tr = Tr()
    run([table([["a", "b"], ["c", "d e"]])], tr)
    assert {"a", "b", "c", "d e"} <= set(tr.sent)


# ---- 리더 ---------------------------------------------------------------------------------------------
def _payload(rows, spans=None, vcont=None, subs=(), pics=()):
    return {"rows": rows, "spans": spans or [[1] * len(r) for r in rows],
            "vcont": vcont or [[False] * len(r) for r in rows], "subs": list(subs), "pics": list(pics)}


def test_reader_keeps_rows_of_a_simple_table():
    src = {"items": [("table", _payload([["Animal", "Span"], ["gorilla", "50 years"]]), None)]}
    info = d.DocxInfo(tables=[d.TableInfo(d.norm_key("Animal"), 1)])
    node = d.build_ir(src, info)["body"][1]
    assert node["rows"] == [["Animal", "Span"], ["gorilla", "50 years"]] and node["header_rows"] == 1


@pytest.mark.parametrize("bad", [
    _payload([["a", "b"], ["c", "d"]], spans=[[2], [1, 1]]),
    _payload([["a", "b"], ["c", "d"]], vcont=[[False, False], [True, False]]),
    _payload([["a", "b"], ["c", "d"]], subs=[{"rows": []}]),
    _payload([["a", "b"], ["c", "d"]], pics=["x"]),
    _payload([["a", "b"]]),
    _payload([["a"], ["b"]]),
    _payload([["Name", "Date"], ["", " "], ["\u200b", ""]]),     # 본문 칸이 모두 빈 양식 (실물 asf1·h10, 12-24)
])
def test_reader_leaves_complex_tables_without_rows(bad):
    """병합 칸·표 속 표·그림·1행·1열 표는 rows 없이(→ TABLE_SKIPPED)."""
    node = d.build_ir({"items": [("table", bad, None)]})["body"][1]
    assert node["type"] == "table" and "rows" not in node


def test_reader_without_header_mark_leaves_header_unknown():
    src = {"items": [("table", _payload([["Animal", "Span"], ["gorilla", "50"]]), None)]}
    node = d.build_ir(src, d.DocxInfo(tables=[d.TableInfo(d.norm_key("Animal"), 0)]))["body"][1]
    assert node["header_rows"] is None


_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def test_read_docx_info_reads_table_header_rows(tmp_path):
    """표마다 첫 칸 글과 「제목 행 반복」(w:tblHeader) 행 수."""
    def tr(cells, head=False):
        pr = "<w:trPr><w:tblHeader/></w:trPr>" if head else ""
        return "<w:tr>" + pr + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in cells) + "</w:tr>"
    xml = (f"<w:document {_NS}><w:body><w:p><w:r><w:t>Intro</w:t></w:r></w:p>"
           f"<w:tbl>{tr(['Animal', 'Span'], True)}{tr(['gorilla', '50'])}</w:tbl>"
           f"<w:tbl>{tr(['x', 'y'])}{tr(['z', 'w'])}</w:tbl></w:body></w:document>")
    path = tmp_path / "t.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)
    assert d.read_docx_info(path).tables == [d.TableInfo("animal", 1), d.TableInfo("x", 0)]


# ---- 제목 뒤 단 자료 (§4.5.4 · §4.6.5 · 부록 C, 12-29) --------------------------------------------------------
# 표가 생겨 1차 「범위 밖(단·표 Won't)」이던 규칙을 확인한다. 제목과 칸 표 사이에 빈 줄 하나(Example 4-10),
# 쪽 끝 제목은 표와 같은 쪽으로(R04-016) — 예전에는 표만 새 쪽으로 넘어가 제목이 쪽 끝에 홀로 남았다.

ADV = [["positive", "comparative", "superlative"], ["well", "better", "best"]]


@pytest.mark.parametrize("level", [
    pytest.param(2, marks=[pytest.mark.rule("R04-028"), pytest.mark.rule("RC-020")]),
    pytest.param(3, marks=[pytest.mark.rule("R04-037"), pytest.mark.rule("RC-025")]),
])
def test_blank_line_between_heading_and_columns(level):
    res = run([{"type": "page", "n": "1"}, {"type": "heading", "level": level, "text": "irregular adverbs"}, table(ADV)])
    lines = body_lines(res)
    k = next(i for i, ln in enumerate(lines) if E("irregular adverbs") in ln)
    assert lines[k + 1] == "" and lines[k + 2].startswith(E("positive"))
    assert lines[k][: (level - 1) * 2 + 2] == BLANK * ((level - 1) * 2 + 2)   # cell-5 · cell-7


@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("rows", [3, 30])
@pytest.mark.parametrize("level", [1, 2, 3])
def test_heading_at_page_end_goes_with_the_table(level, rows):
    """쪽 끝 제목 + 표: 표 전체(짧은 표)나 첫 행(긴 표)이 남은 줄에 안 들어가면 제목째 새 쪽 — run()이 lint 없음을 본다."""
    for n in range(120, 170, 2):
        res = run([{"type": "page", "n": "1"}, {"type": "para", "text": "word " * n + "end", "style": "indented"},
                   {"type": "heading", "level": level, "text": "irregular adverbs"}, table([ADV[0]] + [ADV[1]] * rows)])
        heads = [(pi, li) for pi, pg in enumerate(res.pages) for li, ln in enumerate(pg)
                 if E("irregular adverbs") in ln]
        tops = [(pi, li) for pi, pg in enumerate(res.pages) for li, ln in enumerate(pg) if ln.startswith(E("positive"))]
        assert heads[0][0] == tops[0][0], (n, heads, tops)


# ---- 안내점 (§11.6.1 f·g · §11.5.1 d · §11.5.2 b, 12-29) -----------------------------------------------------
# 짧은 칸 글 뒤 빈칸 1칸, 그 뒤 점 5로 열 너비를 채운다(두 개 이상일 때만). 마지막 열, 첫 열 아닌 열의 넘김 줄 뒤,
# 열 제목 사이에는 넣지 않는다.

@pytest.mark.rule("R11-074")
@pytest.mark.rule("R11-075")
@pytest.mark.rule("R11-055")
def test_guide_dots_fill_short_entries_like_example_4_10():
    res = run([table([["positive", "comparative", "superlative"], ["well", "better", "best"]])])
    assert body_lines(res)[2] == E("well") + BLANK + "⠐" * 3 + BLANK * 2 + E("better") + BLANK + "⠐" * 4 + BLANK * 2 + E("best")


@pytest.mark.rule("R11-074")
def test_no_guide_dots_when_only_one_would_fit_or_entry_is_full():
    res = run([table([["abcd", "x"], ["abc", "y"], ["ab", "z"], ["abcd", "w"]])])
    lines = body_lines(res)
    assert lines[2] == E("abc") + BLANK * 3 + E("y")             # 한 칸 남음: 안내점 없음
    assert lines[3] == E("ab") + BLANK * 4 + E("z")              # 점 하나만 들어감: 없음
    assert lines[4] == E("abcd") + BLANK * 2 + E("w")


@pytest.mark.rule("R11-076")
@pytest.mark.rule("R11-039")
def test_no_guide_dots_after_a_column_runover_or_between_headings():
    rows = [["Name", "Kind of thing", "Z"], ["q", "long entry here", "a"]]
    res = run([table(rows)], cells_per_line=22)
    lines = body_lines(res)
    assert "⠐⠐" not in "".join(lines[:2])                      # 열 제목 · 구분선
    assert lines[2] == E("q") + BLANK + "⠐⠐" + BLANK * 2 + E("long entry") + BLANK + "⠐⠐" + BLANK * 2 + E("a")
    assert lines[3] == BLANK * 8 + E("here")                     # 둘째 열 넘김 줄 뒤에는 없음


# ---- 쪽 첫머리 제목 사슬 + 표, 제목 없는 긴 표의 전사자 주 (12-29) ----------------------------------------------

@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("rows", [6, 18])
def test_heading_chain_at_page_top_is_not_split_by_a_table(rows):
    """쪽 첫머리 제목(옮기지 않음) 다음 제목이 표와 함께 새 쪽으로 가면 첫 제목만 남았다 — 사슬은 갈라 놓지 않는다."""
    body = [{"type": "page", "n": "1"}, {"type": "heading", "level": 1, "text": "part one"},
            {"type": "heading", "level": 2, "text": "irregular adverbs"}, table([ADV[0]] + [ADV[1]] * rows)]
    for lines_per_page in (8, 10, 12, 14):
        run(body, lines_per_page=lines_per_page)                 # run()이 lint 없음(R04-016)을 본다


WIDE5 = [["positive value here", "comparative value", "superlative value", "fourth column", "fifth"]]


@pytest.mark.rule("R11-018")
@pytest.mark.parametrize("rows", [12, 30])
def test_long_listed_table_keeps_its_note_with_the_first_row(rows):
    """쪽을 넘기는 긴 목록형 표: 전사자 주만 쪽 끝에 남지 않고 첫 행과 같은 쪽에."""
    for n in range(80, 200, 6):
        res = run([{"type": "page", "n": "1"}, {"type": "para", "text": "word " * n + "end", "style": "indented"},
                   table(WIDE5 + [["well well well", "better better", "best best best", "four four", "five"]] * rows)])
        filled = [(pi, li, ln) for pi, pg in enumerate(res.pages) for li, ln in enumerate(pg[:-1]) if ln.strip(BLANK)]
        k = next(i for i, x in enumerate(filled) if x[2].endswith(TN_CLOSE))
        assert filled[k + 1][0] == filled[k][0], (n, filled[k][:2], filled[k + 1][:2])


# ---- 표 2단계 (12-29 마무리): 행 하위 제목 · 빈 행 · 두 행 열 제목 · 복합 표 ---------------------------------------

@pytest.mark.rule("R11-053")
def test_row_subheadings_like_sample_11_3():
    """첫 칸에만 글이 있는 행(열 셋 이상, 뒤가 보통 행) = 주 행 제목 1-5, 아래 행 제목 3-5 · 안내점 (Sample 11-3)."""
    rows = [["Item", "1987", "1986"], ["Machinery", "", ""], ["Production", "340", "372"], ["Exports", "56", "53"],
            ["Presses", "", ""], ["Production", "110", "97"]]
    res = api.run({"meta": {}, "body": [table(rows)]}, Tr(), end_statement=False)
    lines = body_lines(res)
    assert lines[2] == E("machinery")
    assert lines[4].startswith(BLANK * 2 + E("exports") + BLANK + "⠐⠐")
    assert lines[5] == E("presses") and lines[6].startswith(BLANK * 2 + E("production"))
    assert [a.code for a in res.findings] == ["TABLE_REFORMATTED"]          # 사람이 대조하게
    assert not res.lint and res.preserve_ok


@pytest.mark.rule("R11-082")
@pytest.mark.parametrize("rows", [
    [["Day", "Temp"], ["Mon", ""], ["Tue", ""]],                          # Sample 11-10: 답을 채울 빈칸
    [["A", "B", "C"], ["x", "", ""], ["y", "", ""]],                      # 모든 행이 첫 칸만
    [["A", "B"], ["x", ""], ["y", "z"]],                                  # 열 둘
])
def test_first_cell_only_rows_stay_blank_entries_when_not_subheadings(rows):
    lines = body_lines(run([table(rows)]))
    assert TN_OPEN in lines[0] and not any(ln.startswith(E("x")) and len(ln) == 1 for ln in lines)   # 빈칸 전사자 주 · 안내점


@pytest.mark.rule("R11-063")
def test_blank_row_is_a_blank_line_like_sample_11_6():
    rows = [["Region", "Yes", "No"], ["North", "5", "95"], ["", "", ""], ["England", "30", "70"]]
    lines = body_lines(run([table(rows)]))
    assert lines[3] == "" and lines[4].startswith(E("england"))
    assert not any("⠐⠐⠐⠐" in ln for ln in lines[3:4])


def test_two_header_rows_without_spans_join_per_column():
    rows = [["Fiscal", "Total", "Direct"], ["year", "outlays", "grants"], ["1998", "1652", "1007"]]
    lines = body_lines(run([table(rows, header_rows=2)]))
    assert E("fiscal year") in lines[0] or E("fiscal year") in lines[1]
    assert lines[-1].startswith(E("1998"))


@pytest.mark.rule("R11-044")
@pytest.mark.rule("R11-045")
@pytest.mark.rule("R11-046")
@pytest.mark.rule("R11-047")
@pytest.mark.rule("R11-048")
def test_complex_table_primary_heading_over_sub_columns():
    """상위 열 제목은 하위 열 위에 왼쪽 맞춤, 그 뒤 구분선은 상위 제목이 더 넓으면 그 너비, 하위 제목마다 구분선 (§11.4.3)."""
    node = {"type": "table", "header_rows": 2,
            "rows": [["", "In millions of dollars", "", ""], ["Fiscal year", "Total", "Direct", "Grants"],
                     ["1998", "1652", "1007", "182"]],
            "spans": [[1, 3, 0, 0], [1, 1, 1, 1], [1, 1, 1, 1]]}
    lines = body_lines(run([node]))
    start = lines[2].index(E("total"))
    assert lines[0].index(E("in millions of dollars")) == start                    # R11-044
    assert lines[1][start:].rstrip(BLANK) == "⠐" + "⠒" * (len(E("in millions of dollars")) - 1)   # R11-046
    assert lines[2].startswith(E("fiscal year"))                                   # 상위 제목 없는 열은 하위 제목 줄에
    assert lines[3].count("⠐⠒") == 4                                               # R11-048


def test_complex_table_that_does_not_fit_is_skipped_not_listed():
    node = {"type": "table", "header_rows": 2,
            "rows": [["", "A very long primary heading text here", "", ""], ["Year", "Total", "Direct", "Grants"],
                     ["1998", "1652", "1007", "182"]],
            "spans": [[1, 3, 0, 0], [1, 1, 1, 1], [1, 1, 1, 1]]}
    res = api.run({"meta": {}, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "x"}, node]}, Tr(),
                  overrides={"page": {"cells_per_line": 20}}, end_statement=False)
    assert "TABLE_SKIPPED" in [a.code for a in res.asks]


@pytest.mark.parametrize("spans, ok", [
    ([[1, 3, 0, 0], [1, 1, 1, 1], [1, 1, 1, 1]], True),
    ([[1, 1, 1, 1], [1, 3, 0, 0], [1, 1, 1, 1]], False),                  # 첫 행에만
    ([[1, 3, 0, 1], [1, 1, 1, 1], [1, 1, 1, 1]], False),                  # 가려진 칸은 0
    ([[1, 3, 0], [1, 1, 1, 1], [1, 1, 1, 1]], False),                     # 모양
])
def test_spans_are_checked(spans, ok):
    node = {"type": "table", "header_rows": 2, "spans": spans,
            "rows": [["", "P", "", ""], ["Y", "a", "b", "c"], ["1", "2", "3", "4"]]}
    doc = {"meta": {}, "body": [node]}
    if ok:
        ir.validate(doc)
    else:
        with pytest.raises(ir.IRError):
            ir.validate(doc)


def test_reader_keeps_first_row_spans_only_with_two_header_rows():
    payload = {"rows": [["", "Money"], ["Year", "Total", "Direct"], ["1998", "1", "2"]],
               "spans": [[1, 2], [1, 1, 1], [1, 1, 1]], "vcont": [[False, False], [False] * 3, [False] * 3]}
    node = d.build_ir({"items": [("table", payload, None)]}, d.DocxInfo(tables=[d.TableInfo("", 2)]))["body"][1]
    assert node["rows"][0] == ["", "Money", ""] and node["spans"][0] == [1, 2, 0] and node["header_rows"] == 2
    node = d.build_ir({"items": [("table", payload, None)]}, d.DocxInfo(tables=[d.TableInfo("", 1)]))["body"][1]
    assert "rows" not in node                                            # 제목 행 표시가 둘이 아니면 예전처럼


@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("k", [379, 831])
def test_heading_chain_across_blank_lines_is_not_split_by_a_table(k):
    """무작위 표 원고(시험 원고 생성기 seed 29에 제목 + 표를 섞은 것)에서 찾은 자리: 쪽 끝 제목 → 문맥 전환 빈 줄 ·
    쪽 바뀜 표시 → 다음 제목 + 긴 표. 앞 제목은 그대로 두고 뒤 제목만 표와 함께 옮겨 앞 제목이 홀로 남았다 (12-29 마무리)."""
    import random
    import invariant_docs as gen
    rnd, words = random.Random(29), ["alpha", "beta", "gamma", "delta", "word", "longer", "x"]
    for _ in range(k + 1):
        doc = gen.doc(rnd)
        for _ in range(rnd.randint(1, 3)):
            at, cols, n = rnd.randint(0, len(doc["body"])), rnd.randint(2, 6), rnd.choice([1, 3, 8, 25])
            t = {"type": "table", "header_rows": rnd.choice([0, 1]),
                 "rows": [[" ".join(rnd.choice(words) for _ in range(rnd.randint(1, 3))) for _ in range(cols)]
                          for _ in range(n + 1)]}
            doc["body"][at:at] = [{"type": "heading", "level": rnd.randint(1, 3), "text": "head " + rnd.choice(words)}, t]
    class Words:                                     # 낱말마다 글자 하나 → 점자 한 칸 (그 측정에 쓴 번역기)
        def translate(self, texts, **kw):
            return [BLANK.join(to_unicode(w) for w in t.lower().split()) or to_unicode("x") for t in texts]
    res = api.run(doc, Words(), end_statement=False)
    assert not [x for x in res.lint if "R04-016" in str(x)], res.lint

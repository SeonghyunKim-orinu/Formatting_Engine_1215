"""표 서식 1단계 (12-24 /expand-scope 표, 사용자 결정): 병합 없는 단순 표만.

줄 너비에 들어가면 칸 표(§11.2·11.4·11.5·11.6), 아니면 목록형(§11.16). 상자 선 없이 앞뒤 빈 줄,
전사자 주는 설정의 고정 문장을 ⠈⠨⠣ … ⠈⠨⠜로 감싸 7-5. 열 제목 행 표시가 없으면 첫 행을 열 제목으로 보고 알림.
기대 줄은 BRF로 적고 유니코드로 바꿔 비교한다(LetterTr: 글자 하나 → 점자 한 칸).
"""
import zipfile

import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import BLANK, to_unicode
from en_braille_formats.reader import document as d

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
    res = api.format_ir({"meta": {"language": "en", "title": None}, "body": body}, tr or Tr(),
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
    모든 칸은 행 제목이 끝나는 줄에서 시작."""
    rows = [["Name", "Kind of thing"], ["ab cd ef gh", "xy"], ["q", "long entry here"]]
    res = run([table(rows)], cells_per_line=20)
    assert body_lines(res) == [
        BLANK * 10 + E("kind of"),
        E("name") + BLANK * 6 + E("thing"),
        "⠐" + "⠒" * 7 + BLANK * 2 + "⠐" + "⠒" * 9,
        E("ab cd ef"),
        BLANK * 2 + E("gh") + BLANK * 6 + E("xy"),
        E("q") + BLANK * 9 + E("long entry"),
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
                             E("x") + BLANK * 6 + "⠐⠐⠐⠐", E("y") + BLANK * 6 + E("z")]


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

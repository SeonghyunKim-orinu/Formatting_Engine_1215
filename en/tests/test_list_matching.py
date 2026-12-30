"""DOCX 목록과 목록 단계 — extract 결과 칸으로 (12-24 짝짓기 → 12-28 PR 검토 의견 3).

12-24에는 en 이 DOCX XML을 직접 읽어 extract 글과 글자로 짝지었다(번호 글을 떼고 다시 찾기, 앞으로 6개 창).
12-28부터 목록 여부·단계와 첫 줄 들여쓰기는 extract 글 조각(TextItem.list_level · first_indent)으로 받는다.
그래서 짝을 못 찾거나 이웃 단락과 잘못 짝짓는 일이 없고, 목록 판정이 ko 와 같다:
numId 0(Word 「번호 없음」)과 번호 정의에 없는 numId 는 목록이 아니다. 스타일 상속(basedOn)으로만 걸린 목록은
extract 가 목록으로 보지 않는다(사용자 결정 (가): extract 판정을 그대로 따름, BACKLOG에 extract 쪽 과제로 남김).
"""
import zipfile

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import document as d
from en_braille_formats import translate as T


def para(t, indent=0, list_level=None):
    """extract 글 조각 — 목록 단계·첫 줄 들여쓰기 칸까지 (TextItem 칸 6·7)."""
    return ("text", (t, 12, False, False, False, "", list_level, indent), None)


def items_of(body):
    return [(it["text"], it["level"]) for n in body if n["type"] == "list" for it in n["items"]]


@pytest.mark.rule("R08-009")
@pytest.mark.parametrize("number", ["1.", "2)", "(a)", "(iv)", "1.1.2", "a)", "ii.", "5 (1)", "(b)(ii)"])
def test_numbered_list_paragraph_keeps_its_number(number):
    """목록 문단은 목록 항목이 되고, extract 가 붙인 Word 자동 번호는 인쇄 번호로 그대로 둔다."""
    src = {"items": [para("Intro.", 360), para(f"{number} deposit or invest funds;", list_level=0),
                     para(f"{number} buy any goods.", list_level=0), para("After.")]}
    res = d.build_ir(src)
    kinds = [(n["type"], n.get("style")) for n in res["body"][1:]]
    assert kinds == [("para", "indented"), ("list", None), ("para", "blocked")]
    assert items_of(res["body"]) == [(f"{number} deposit or invest funds;", 1), (f"{number} buy any goods.", 1)]


@pytest.mark.rule("R01-080")
def test_long_numbered_list_does_not_spoil_following_paragraphs():
    """번호 목록이 길어도 뒤 단락은 제 서식(블록 단락)을 그대로 받는다 — 짝짓기 창이 없어짐."""
    n = 10
    src = {"items": [para(f"{i}. item number {i}", list_level=0) for i in range(1, n + 1)]
           + [para("Blocked after the list.")]}
    res = d.build_ir(src)
    assert len(items_of(res["body"])) == n
    assert res["body"][-1] == {"type": "para", "style": "blocked", "text": "Blocked after the list."}


def test_typed_number_without_list_is_a_paragraph():
    """손으로 친 번호(목록 아님)는 인쇄 들여쓰기대로 단락이다."""
    src = {"items": [para("1. Typed number paragraph.", 360), para("I. Roman typed too.")]}
    res = d.build_ir(src)
    assert [n.get("style") for n in res["body"][1:]] == ["indented", "blocked"]


def test_old_extract_result_without_fields_keeps_the_defaults():
    """목록·들여쓰기 칸이 없는 옛 결과(글, 크기, 굵게, 가운데)면 전처럼 들여쓴 단락."""
    res = d.build_ir({"items": [("text", ("Old item.", 12, False, False), None)]})
    assert res["body"][1] == {"type": "para", "style": "indented", "text": "Old item."}


@pytest.mark.rule("R08-009")
def test_list_levels_come_from_list_level():
    """목록 단계(0부터)를 IR 단계(1부터)로. 목록에서 가장 얕은 단계를 1로 센다."""
    src = {"items": [para("1. one", list_level=0), para("(a) one a", list_level=1), para("(i) one a i", list_level=2),
                     para("2. two", list_level=0)]}
    assert [lv for _, lv in items_of(d.build_ir(src)["body"])] == [1, 2, 3, 1]


@pytest.mark.rule("R08-009")
def test_list_that_starts_deeper_is_still_one_level():
    """단계 값이 모두 1인 목록(Word 목록이 두 번째 단계부터 쓰임)은 한 단계 목록이다 — NESTED_LIST 아님."""
    src = {"items": [para("a) first", list_level=1), para("b) second", list_level=1)]}
    assert [lv for _, lv in items_of(d.build_ir(src)["body"])] == [1, 1]


@pytest.mark.rule("R08-009")
def test_nested_docx_list_is_announced_by_format_ir():
    """2단계 이상 목록은 1차 범위대로 1단계로 내고 NESTED_LIST로 알린다."""
    src = {"items": [para("1. one", list_level=0), para("(a) one a", list_level=1), para("2. two", list_level=0)]}
    tr = T.DictTranslator({t: "⠁" for t in ("1. one", "(a) one a", "2. two")})
    res = api.run(d.build_ir(src), tr)
    assert [a.code for a in res.findings if a.code == "NESTED_LIST"] == ["NESTED_LIST"]
    assert res.engine_errors == [] and res.preserve_ok


# ---- 실제 DOCX → extract → IR -------------------------------------------------------------------
_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_NUMBERING = (f'<w:numbering {_NS}><w:abstractNum w:abstractNumId="0">'
              + "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
                        f'<w:lvlText w:val="%{i + 1}."/></w:lvl>' for i in range(3))
              + '</w:abstractNum><w:num w:numId="3"><w:abstractNumId w:val="0"/></w:num></w:numbering>')


def _p(t, num=None, style=None, num_id=3, first=None):
    ppr = (f'<w:pStyle w:val="{style}"/>' if style else "")
    if num is not None:
        ppr += f'<w:numPr><w:ilvl w:val="{num}"/><w:numId w:val="{num_id}"/></w:numPr>'
    if first is not None:
        ppr += f'<w:ind w:firstLine="{first}"/>'
    return f"<w:p><w:pPr>{ppr}</w:pPr><w:r><w:t>{t}</w:t></w:r></w:p>"


def make_docx(path, paras, styles=""):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {_NS}><w:body>{''.join(paras)}</w:body></w:document>")
        z.writestr("word/styles.xml", f"<w:styles {_NS}>{styles}</w:styles>")
        z.writestr("word/numbering.xml", _NUMBERING)
    return path


def _shape(path):
    out = []
    for n in api.read(path)["body"]:
        if n["type"] == "list":
            out += [("item", it["text"].split()[-1], it["level"]) for it in n["items"]]
        elif n["type"] == "para":
            out.append((n["style"], n["text"].split()[-1], None))
    return out


@pytest.mark.rule("R08-009")
def test_docx_list_level_and_style_list(tmp_path):
    """문단 numPr ilvl과 스타일에 직접 걸린 목록을 extract 가 읽어 목록 항목이 된다."""
    styles = '<w:style w:styleId="L2"><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="3"/></w:numPr></w:pPr></w:style>'
    path = make_docx(tmp_path / "x.docx", [_p("Plain body."), _p("top one", 0), _p("deep two", 2),
                                           _p("styled three", style="L2")], styles)
    assert _shape(path) == [("blocked", "body.", None), ("item", "one", 1), ("item", "two", 3), ("item", "three", 2)]


@pytest.mark.rule("R08-009")
def test_docx_num_id_zero_and_undefined_are_not_lists(tmp_path):
    """numId 0(Word 「번호 없음」)과 번호 정의에 없는 numId 는 Word 화면처럼 목록이 아니다 (PR 검토 의견 3)."""
    path = make_docx(tmp_path / "x.docx", [_p("zero one", 0, num_id=0), _p("missing two", 0, num_id=77),
                                           _p("real three", 0)])
    assert _shape(path) == [("blocked", "one", None), ("blocked", "two", None), ("item", "three", 1)]


def test_docx_based_on_only_list_follows_extract(tmp_path):
    """스타일 상속(basedOn)으로만 목록인 문단은 extract 판정대로 목록이 아니다 — ko 와 같은 판정 (사용자 결정 (가))."""
    styles = ('<w:style w:styleId="L2"><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="3"/></w:numPr></w:pPr>'
              '</w:style><w:style w:styleId="L2b"><w:basedOn w:val="L2"/></w:style>')
    path = make_docx(tmp_path / "x.docx", [_p("inherited one", style="L2b")], styles)
    assert _shape(path) == [("blocked", "one", None)]


@pytest.mark.rule("R01-079")
@pytest.mark.rule("R01-080")
def test_docx_first_line_indent_from_paragraph_and_style(tmp_path):
    """첫 줄 들여쓰기는 문단 값, 없으면 스타일(basedOn 따라) 값. 내어쓰기·0은 블록 단락."""
    styles = ('<w:style w:styleId="I"><w:pPr><w:ind w:firstLine="360"/></w:pPr></w:style>'
              '<w:style w:styleId="Ib"><w:basedOn w:val="I"/></w:style>')
    path = make_docx(tmp_path / "x.docx", [_p("direct one", first=360), _p("style two", style="I"),
                                           _p("inherited three", style="Ib"), _p("zero four", style="I", first=0),
                                           '<w:p><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>'
                                           '<w:r><w:t>hanging five</w:t></w:r></w:p>', _p("plain six")], styles)
    assert [s for s, _, _ in _shape(path)] == ["indented", "indented", "indented", "blocked", "blocked", "blocked"]

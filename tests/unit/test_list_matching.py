"""DOCX 목록 짝짓기와 목록 단계 (12-24, 실제 문서 41개 중 12개에 2단계 이상 목록, extract 글의 23%가 짝 못 찾음).

extract 글에는 Word 자동 번호(`1.`, `(a)`, `1.1.2`)가 앞에 붙고 DOCX 원문 글에는 없다. 그래서 번호 목록 문단이
DOCX 단락과 짝을 못 찾아 들여쓴 단락이 되고, 짝짓기 자리가 멈춰 뒤 단락의 서식까지 잃었다.
DOCX 목록 단계(`w:ilvl`)는 읽지 않아 NESTED_LIST(R08-009)가 DOCX 원고에서는 나올 수 없었다.
"""
import zipfile

import pytest

from en_braille_formats import api
from en_braille_formats.reader import document as d
from en_braille_formats.translate import translators as T


def info(*paras):
    """(글, 들여쓰기, 목록[, 단계]) → DocxInfo."""
    return d.DocxInfo(paras=[d.ParaInfo(d.norm_key(p[0]), p[1], p[2], *p[3:]) for p in paras])


def text(t):
    return ("text", (t, False, None), None)


def items_of(body):
    return [(it["text"], it["level"]) for n in body if n["type"] == "list" for it in n["items"]]


@pytest.mark.rule("R08-009")
@pytest.mark.parametrize("number", ["1.", "2)", "(a)", "(iv)", "1.1.2", "a)", "ii.", "5 (1)", "(b)(ii)"])
def test_numbered_list_paragraph_matches_docx_paragraph(number):
    """extract 글 앞의 자동 번호를 떼고 DOCX 단락과 짝짓는다. 점역할 글에는 번호를 그대로 둔다(인쇄 번호)."""
    src = {"items": [text("Intro."), text(f"{number} deposit or invest funds;"), text(f"{number} buy any goods."),
                     text("After.")]}
    res = d.build_ir(src, info(("Intro.", True, False), ("deposit or invest funds;", False, True),
                               ("buy any goods.", False, True), ("After.", False, False)))
    kinds = [(n["type"], n.get("style")) for n in res["body"][1:]]
    assert kinds == [("para", "indented"), ("list", None), ("para", "blocked")]
    assert items_of(res["body"]) == [(f"{number} deposit or invest funds;", 1), (f"{number} buy any goods.", 1)]


@pytest.mark.rule("R01-080")
def test_long_numbered_list_does_not_spoil_following_paragraphs():
    """번호 목록이 길어도(짝짓기 창 6개보다 많아도) 뒤 단락은 DOCX 서식(블록 단락)을 그대로 받는다."""
    n = 10
    src = {"items": [text(f"{i}. item number {i}") for i in range(1, n + 1)] + [text("Blocked after the list.")]}
    res = d.build_ir(src, info(*[(f"item number {i}", False, True) for i in range(1, n + 1)],
                               ("Blocked after the list.", False, False)))
    assert len(items_of(res["body"])) == n
    assert res["body"][-1] == {"type": "para", "style": "blocked", "text": "Blocked after the list."}


def test_plain_text_that_looks_numbered_still_matches_as_is():
    """원문 글 자체가 번호로 시작하면(손으로 친 번호) 그대로 짝짓는다 — 떼는 것은 그대로 짝이 없을 때만."""
    src = {"items": [text("1. Typed number paragraph."), text("I. Roman typed too.")]}
    res = d.build_ir(src, info(("1. Typed number paragraph.", True, False), ("I. Roman typed too.", False, False)))
    assert [n.get("style") for n in res["body"][1:]] == ["indented", "blocked"]


@pytest.mark.rule("R08-009")
def test_list_levels_come_from_docx_ilvl():
    """DOCX 목록 단계(ilvl 0부터)를 IR 단계(1부터)로. 목록에서 가장 얕은 단계를 1로 센다."""
    src = {"items": [text("1. one"), text("(a) one a"), text("(i) one a i"), text("2. two")]}
    res = d.build_ir(src, info(("one", False, True, 0), ("one a", False, True, 1), ("one a i", False, True, 2),
                               ("two", False, True, 0)))
    assert [lv for _, lv in items_of(res["body"])] == [1, 2, 3, 1]


@pytest.mark.rule("R08-009")
def test_list_that_starts_deeper_is_still_one_level():
    """단계 값이 모두 1인 목록(Word 목록이 두 번째 단계부터 쓰임)은 한 단계 목록이다 — NESTED_LIST 아님."""
    src = {"items": [text("a) first"), text("b) second")]}
    res = d.build_ir(src, info(("first", False, True, 1), ("second", False, True, 1)))
    assert [lv for _, lv in items_of(res["body"])] == [1, 1]


# ---- DOCX에서 ilvl 읽기 ------------------------------------------------------------------------------
_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _p(t, num=None, style=None):
    ppr = ""
    if num is not None or style:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "")
        if num is not None:
            ppr += f'<w:numPr><w:ilvl w:val="{num}"/><w:numId w:val="3"/></w:numPr>'
        ppr += "</w:pPr>"
    return f"<w:p>{ppr}<w:r><w:t>{t}</w:t></w:r></w:p>"


def make_docx(path, paras, styles=""):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {_NS}><w:body>{''.join(paras)}</w:body></w:document>")
        z.writestr("word/styles.xml", f"<w:styles {_NS}>{styles}</w:styles>")
    return path


@pytest.mark.rule("R08-009")
def test_read_docx_info_reads_list_level(tmp_path):
    """문단의 numPr ilvl, 없으면 스타일(basedOn 따라)의 ilvl을 읽는다."""
    styles = ('<w:style w:styleId="L2"><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="3"/></w:numPr></w:pPr>'
              '</w:style><w:style w:styleId="L2b"><w:basedOn w:val="L2"/></w:style>')
    path = make_docx(tmp_path / "x.docx", [_p("Plain."), _p("top", 0), _p("deep", 2), _p("styled", style="L2b")],
                     styles)
    got = [(p.key, p.listed, p.level) for p in d.read_docx_info(path).paras]
    assert got == [("plain", False, 0), ("top", True, 0), ("deep", True, 2), ("styled", True, 1)]


@pytest.mark.rule("R08-009")
def test_nested_docx_list_is_announced_by_format_ir():
    """2단계 이상 목록은 1차 범위대로 1단계로 내고 NESTED_LIST로 알린다(전에는 DOCX 원고에서 나올 수 없었음)."""
    src = {"items": [text("1. one"), text("(a) one a"), text("2. two")]}
    doc = d.build_ir(src, info(("one", False, True, 0), ("one a", False, True, 1), ("two", False, True, 0)))
    tr = T.DictTranslator({t: "⠁" for t in ("1. one", "(a) one a", "2. two")})
    res = api.format_ir(doc, tr)
    assert [a.code for a in res.findings if a.code == "NESTED_LIST"] == ["NESTED_LIST"]
    assert res.engine_errors == [] and res.preserve_ok

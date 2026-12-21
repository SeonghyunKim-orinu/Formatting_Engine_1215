"""4-1 extract 결과 → 영어 IR (2차 기획서 2.1·2.2). extract 항목은 손으로 만든 것 — extract 패키지 없이 돈다."""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import document as d

REF = d.NOTE_REF


def info(*paras):
    """(글, 들여쓰기, 목록) → DocxInfo."""
    return d.DocxInfo(paras=[d.ParaInfo(d.norm_key(t), ind, lst) for t, ind, lst in paras])


def text(t, level=None, center=False):
    return ("text", (t, 12, False, center), level)


@pytest.mark.rule("R01-079")
@pytest.mark.rule("R01-080")
def test_paragraph_style_follows_print_indent():
    src = {"items": [text("Indented one."), text("Blocked one.")]}
    res = d.build_ir(src, info(("Indented one.", True, False), ("Blocked one.", False, False)))
    assert [(n["type"], n.get("style")) for n in res["body"]] == [
        ("page", None), ("para", "indented"), ("para", "blocked")]
    ir.validate(res)


def test_outline_level_becomes_heading_and_first_level_one_is_title():
    src = {"items": [text("Big Title", 1), text("Part A", 2), text("Body.")]}
    res = d.build_ir(src)
    assert [(n["type"], n.get("level")) for n in res["body"][1:3]] == [("heading", 1), ("heading", 2)]
    assert res["meta"]["title"] == "Big Title"


@pytest.mark.rule("R08-009")
def test_list_paragraphs_in_a_row_become_one_list():
    src = {"items": [text("Intro."), text("• red"), text("• blue"), text("After.")]}
    res = d.build_ir(src, info(("Intro.", True, False), ("red", False, True), ("blue", False, True),
                               ("After.", True, False)))
    kinds = [n["type"] for n in res["body"]]
    assert kinds == ["page", "para", "list", "para"]
    assert [i["text"] for i in res["body"][2]["items"]] == ["• red", "• blue"]   # 인쇄 글머리는 그대로


@pytest.mark.rule("R01-085")
@pytest.mark.rule("R01-086")
def test_centered_symbol_line_is_context_break():
    res = d.build_ir({"items": [text("A."), text("* * *", center=True), text("B.")]})
    assert res["body"][2] == {"type": "break", "kind": "context", "symbol": "* * *"}


def test_symbol_line_not_centered_stays_text():
    res = d.build_ir({"items": [text("* * *")]})
    assert res["body"][1]["type"] == "para"


@pytest.mark.rule("R16-021")
def test_footnote_mark_text_and_second_paragraph():
    src = {"items": [text(f"Alpha beta{REF}* gamma."),
                     ("footnote", (f"{REF}* First note para.", False), None),
                     ("footnote", ("Second para.", True), None)]}
    res = d.build_ir(src)
    para, note = res["body"][1], res["body"][2]
    assert para["text"] == "Alpha beta* gamma."              # 인쇄 표시 글자는 본문에 그대로
    assert note == {"type": "footnote", "mark": "*", "text": "First note para.\nSecond para."}
    ir.validate(res)


def test_numbered_footnote_mark():
    res = d.build_ir({"items": [text(f"See this{REF}1."), ("footnote", (f"{REF}1 Numbered note.", False), None)]})
    assert res["body"][2]["mark"] == "1" and res["body"][2]["text"] == "Numbered note."


def test_table_and_image_nodes():
    src = {"items": [("table", {"rows": [[{"text": "A"}, {"text": "1"}]]}, None), ("image", {}, None),
                     text(f"Text with {d.INLINE_PIC} picture.")]}
    res = d.build_ir(src)
    kinds = [n["type"] for n in res["body"]]
    assert kinds == ["page", "table", "image", "para", "image"]
    assert res["body"][1]["cells"] == ["A", "1"]
    assert res["body"][3]["text"] == "Text with picture."


def test_document_page_items_used_only_when_asked():
    src = {"items": [text("One."), ("page", 5, None), text("Two.")]}
    with_pages = d.build_ir(src)
    assert [n.get("n") for n in with_pages["body"] if n["type"] == "page"] == ["4", "5"]
    without = d.build_ir(src, use_doc_pages=False)
    assert [n.get("n") for n in without["body"] if n["type"] == "page"] == ["4"]


def test_load_extract_reports_missing_path(monkeypatch, tmp_path):
    monkeypatch.setenv(d.EXTRACT_ENV, str(tmp_path))
    monkeypatch.setattr(d, "_DEFAULT_EXTRACT", tmp_path)
    import sys
    for m in [m for m in sys.modules if m.startswith("braille_formats_extract")]:
        monkeypatch.delitem(sys.modules, m)
    with pytest.raises(d.ExtractUnavailable):
        d.load_extract("docx")


def test_only_docx_is_read(tmp_path):
    with pytest.raises(ValueError, match="DOCX"):
        d.read_document(tmp_path / "a.hwpx")

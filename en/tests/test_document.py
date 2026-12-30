"""4-1 extract 결과 → 영어 IR (2차 기획서 2.1·2.2). extract 항목은 손으로 만든 것 — extract 패키지 없이 돈다."""
import pytest

from en_braille_formats import ir
from en_braille_formats import document as d

REF = d.NOTE_REF


def text(t, level=None, center=False):
    return ("text", (t, 12, False, center), level)


def para(t, indent=0, list_level=None):
    """extract 글 조각 — 목록 단계·첫 줄 들여쓰기 칸까지 (TextItem 칸 6·7, 12-28)."""
    return ("text", (t, 12, False, False, False, "", list_level, indent), None)


@pytest.mark.rule("R01-079")
@pytest.mark.rule("R01-080")
def test_paragraph_style_follows_print_indent():
    src = {"items": [para("Indented one.", 360), para("Blocked one.", 0)]}
    res = d.build_ir(src)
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
    src = {"items": [para("Intro.", 360), para("• red", list_level=0), para("• blue", list_level=0), para("After.", 360)]}
    res = d.build_ir(src)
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


def test_load_extract_reports_missing_package(monkeypatch):
    """extract가 설치되지 않았으면 설치 방법을 담은 ExtractUnavailable (12-24 이전: 경로로 찾던 방식 대신 설치본)."""
    import importlib
    real = importlib.import_module

    def fail(name, *a, **kw):
        if name.startswith("braille_formats_extract"):
            raise ImportError(name)
        return real(name, *a, **kw)
    monkeypatch.setattr(importlib, "import_module", fail)
    with pytest.raises(d.ExtractUnavailable, match="pip install -e extract -e en"):
        d.load_extract("docx")


def test_load_extract_uses_installed_formats_module():
    """같은 저장소의 extract 형식 모듈(formats.docx)을 쓴다 — 표지 상수도 extract.parsing 것과 같다."""
    from braille_formats_extract import parsing
    assert d.load_extract("docx").__name__ == "braille_formats_extract.formats.docx"
    assert (d.NOTE_REF, d.INLINE_PIC) == (parsing.NOTE_REF, parsing.INLINE_PIC)


def test_only_docx_is_read(tmp_path):
    with pytest.raises(ValueError, match="DOCX"):
        d.read_document(tmp_path / "a.hwpx")

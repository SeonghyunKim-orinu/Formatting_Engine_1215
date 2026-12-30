"""12-28 실물 검증 W39: 인쇄 PDF 없이 DOCX만 주면 원본 쪽 경계가 Word 렌더 흔적뿐이라 크게 틀려도 알림이 없었다.

PDF가 없으면 extract(ko 와 함께 씀)가 `<w:lastRenderedPageBreak>`·`<w:br w:type="page"/>` 앞 문단에 쪽 경계를 둔다.
흔적은 Word 가 마지막 저장 때만 남겨, 다른 프로그램(LibreOffice 등)이 만든 DOCX 에는 없고 저장 뒤 편집으로 낡는다
(측정: LibreOffice 원고 10개 실제 75쪽 → 26쪽, 실물 DOCX 27개 중 7개만 쪽 수가 맞음).
extract 는 고치지 않고(ko 양식 우선, 12-28 사용자 결정) 엔진이 PAGE_COUNT_MISMATCH(문서 전체) 하나로 묻는다.
"""
import io
import zipfile

import pytest

from en_braille_formats import pipeline

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
       '<Default Extension="xml" ContentType="application/xml"/>'
       '<Override PartName="/word/document.xml" '
       'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
         'Target="word/document.xml"/></Relationships>')
TEXT = "The quick brown fox jumps over the lazy dog near the river bank in the early morning light. " * 3


def make(tmp_path, paras, pages=None, name="doc.docx"):
    """paras: [(글, 앞 쪽 바뀜)] — 앞 쪽 바뀜 'r' = 렌더 흔적, 'b' = 직접 쪽 나눔, None = 없음. pages: app.xml <Pages>."""
    def p(text, brk):
        mark = {"r": "<w:lastRenderedPageBreak/>", "b": '<w:br w:type="page"/>'}.get(brk, "")
        return f"<w:p><w:r>{mark}<w:t>{text}</w:t></w:r></w:p>"
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{W}"><w:body>'
           + "".join(p(t, b) for t, b in paras) + "</w:body></w:document>")
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", xml)
        if pages is not None:
            z.writestr("docProps/app.xml", '<?xml version="1.0"?><Properties xmlns="http://schemas.openxmlformats.org/'
                       f'officeDocument/2006/extended-properties"><Pages>{pages}</Pages></Properties>')
    return path


def ask(path):
    alerts = [a for a in pipeline.read(path).get("alerts", []) if a["code"] == "PAGE_COUNT_MISMATCH"]
    assert len(alerts) <= 1
    return alerts[0] if alerts else None


@pytest.mark.rule("R01-092")
def test_w39_no_render_trace_asks(tmp_path):
    """렌더 흔적 없이 직접 쪽 나눔만(다른 프로그램이 만든 DOCX) → 그 까닭을 적어 묻는다."""
    a = ask(make(tmp_path, [(TEXT, None), (TEXT, "b"), (TEXT, None)]))
    assert a and a["where"] == "문서 전체" and "렌더 흔적이 없어" in a["message"] and "쪽 나눔 1곳" in a["message"]


@pytest.mark.rule("R01-092")
def test_w39_no_page_information_at_all_in_a_long_document_asks(tmp_path):
    """쪽 정보가 하나도 없는 긴 원고(문단 속성·구역으로만 쪽을 나눈 원고 등) → 한 쪽으로 두었다고 묻는다."""
    a = ask(make(tmp_path, [(TEXT, None)] * 8))
    assert a and "하나도 찾지 못해" in a["message"]


@pytest.mark.rule("R01-092")
def test_w39_trace_count_different_from_word_page_count_asks(tmp_path):
    """흔적으로 정한 3쪽 ≠ Word 기록 5쪽(저장 뒤 편집 등) → 두 수를 적어 묻는다."""
    a = ask(make(tmp_path, [(TEXT, None), (TEXT, "r"), (TEXT, "r")], pages=5))
    assert a and "3쪽" in a["message"] and "5쪽" in a["message"]


@pytest.mark.rule("R01-091")
def test_w39_matching_traces_still_ask_once_to_compare(tmp_path):
    """흔적 수가 Word 기록과 맞아도 문단 가운데 쪽 바뀜은 문단 앞에 두므로, 대조하라고 한 번 묻는다."""
    a = ask(make(tmp_path, [(TEXT, None), (TEXT, "r"), (TEXT, "r")], pages=3))
    assert a and "흔적으로 정함" in a["message"]


def test_w39_short_one_page_document_does_not_ask(tmp_path):
    """쪽 나눔·흔적 없는 짧은 글(Word 기록 1쪽, 또는 기록 없이 1,500자 미만)은 묻지 않는다."""
    assert ask(make(tmp_path, [("Hello.", None), ("World.", None)], pages=1)) is None
    assert ask(make(tmp_path, [("Hello.", None), ("World.", None)], name="nopages.docx")) is None


def test_w39_with_print_pdf_the_docx_alert_is_not_given(tmp_path, monkeypatch):
    """인쇄 PDF가 있으면 쪽 경계는 PDF 대조(pdfpages)가 정하고, DOCX만 알림은 내지 않는다."""
    from en_braille_formats.structure import pdfpages
    path = make(tmp_path, [(TEXT, None), (TEXT, "b")])
    monkeypatch.setattr(pdfpages, "read_pdf_pages", lambda p: [f"{TEXT}\n1", f"{TEXT}\n2"])
    data = pipeline.read(path, tmp_path / "print.pdf")
    assert not any("DOCX만" in a["message"] for a in data.get("alerts", []))

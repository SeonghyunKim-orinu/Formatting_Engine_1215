"""인쇄 PDF 읽기를 pypdfium2로 (12-28 검토 의견 1).

- PDFium의 줄 끝(\\r\\n)과 줄 끝 하이픈 표시(U+FFFE, 옛 판 U+0002)를 전에 쓰던 pypdf와 같은 꼴(\\n, 「-」+ 줄바꿈)로.
- 쪽 첫머리 찾기: 짧은 글(14·20자)로 찾은 자리는 뒤로도 긴 글(32자)만큼 원고와 맞아야 한다. 그림책 판권 쪽의
  「Title: It's Okay Even If You Can't See」가 본문에 되풀이되는 구절에 걸려, 본문 끝 문장이 판권 쪽으로 가던 것을 막는다.
"""
import pytest

from en_braille_formats.structure import pdfpages


def test_pdfium_text_is_shaped_like_before():
    raw = "Braille Formats: Principles of Print\ufffeto-Braille\r\nTranscription\x02al\r\nnext"
    assert raw.translate(pdfpages._PDFIUM_TEXT) == "Braille Formats: Principles of Print-\nto-Braille\nTranscription-\nal\nnext"


def test_missing_pdf_is_a_value_error(tmp_path):
    with pytest.raises(ValueError, match="인쇄 PDF 읽기 실패"):
        pdfpages.read_pdf_pages(tmp_path / "none.pdf")


@pytest.mark.rule("R01-092")
def test_short_anchor_on_a_repeated_phrase_is_not_a_page_start():
    lines = ["Grandma Nana walked slowly to the market with her basket and her old cane.",
             "It's okay even if you can't see!",
             "The friends said to Grandma Nana and Bruno and Roxy, so glad that we could help.",
             "It's okay even if you can't see.",
             "We can always share with our hearts."]
    body = [{"type": "page", "n": "1"}] + [{"type": "para", "text": t, "src": i} for i, t in enumerate(lines)]
    pages = ["\n".join(lines[:2]), "\n".join(lines[2:]),
             "Title: It's Okay Even If You Can't See\nSeries: Village Library Stories\nPublisher: someone"]
    res, _ = pdfpages.place_pages({"meta": {}, "body": body}, pages)
    got, cur = {}, None
    for n in res["body"]:
        if n["type"] == "page":
            cur = n["n"]
        elif "src" in n:
            got[n["src"]] = cur
    assert got == {0: "1", 1: "1", 2: "2", 3: "2", 4: "2"}

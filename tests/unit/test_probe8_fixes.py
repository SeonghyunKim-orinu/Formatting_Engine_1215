"""7차 예외 검증에서 나온 것 (12-17).

R1: 번역기가 `last_unsupported`를 약속과 다른 모양(입력마다 목록이 아니라 글)으로 주면 글자로 쪼개 엉뚱한 알림
    (`\\ x`)을 냈다 → 모양이 다르면 모름(None)으로.
R2: 인쇄 PDF가 없거나 깨졌으면 pypdf·파일 예외가 그대로 나왔다(DOCX는 원인을 말하는 오류) → 원인을 말하는
    ValueError (1차는 DOCX만 읽는다는 오류와 같은 종류).
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import pdfpages
from en_braille_formats.translate import translators as T
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


class Weird:
    def __init__(self):
        self.last_unsupported = None

    def translate(self, texts, **kw):
        self.last_unsupported = ["\\x" for _ in texts]
        return ["⠁" for _ in texts]


@pytest.mark.xfail(strict=True, reason="R1 전")
def test_r1_report_of_wrong_shape_is_ignored():
    doc = ir.validate({"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "Hi."}]})
    assert [a for a in translate_blocks(doc, Weird()).alerts.items if a.code == "MATH_UNREAD"] == []
    g = T.guarded(Weird())
    g.translate(["Hi."])
    assert g.last_unsupported is None


@pytest.mark.xfail(strict=True, reason="R2 전")
def test_r2_missing_pdf_says_so(tmp_path):
    with pytest.raises(ValueError, match="인쇄 PDF"):
        pdfpages.read_pdf_pages(tmp_path / "none.pdf")


@pytest.mark.xfail(strict=True, reason="R2 전")
def test_r2_corrupt_pdf_says_so(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(ValueError, match="인쇄 PDF"):
        pdfpages.read_pdf_pages(bad)

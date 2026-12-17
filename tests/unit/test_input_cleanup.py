"""입력 정리 (12-17 I1~I3, 산문 예외 검증 nbsp_zwsp·html_entity·empty_ish).

- I1: 보이지 않는 글자(U+200B·U+200C·U+200D·U+FEFF·U+00AD)는 지우고 U+00A0은 빈칸으로 — 원고 → IR(리더)과,
  다른 IR 생산자를 위해 번역기에 보내기 직전에도. ueb는 이 글자를 「ZERO WIDTH SPACE」 같은 전사자 주로 점역한다.
- I2: HTML 엔티티(`&amp;`)는 리더 옵션으로만 푼다(DOCX 기본 끔 — 원고의 글자 `&amp;`일 수 있음).
  IR을 직접 만드는 쪽은 `ir.clean_text(…, html_entities=True)`로 스스로 푼다.
- I3: 정리하고 나서 빈 단락은 리더가 거른다. `ir.validate`의 빈 글 거부는 그대로(입력 오류 약속).
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import document as d
from en_braille_formats.translate.ueb import translate_blocks

RAW = "New\u00a0York and zero\u200bwidth and soft\u00adhyphen\ufeff words\u200c\u200d."
CLEAN = "New York and zerowidth and softhyphen words."


class Rec:
    """보낸 글을 적어 두는 번역기."""

    def __init__(self):
        self.calls = []

    def translate(self, texts, **kw):
        self.calls.append(list(texts))
        return ["⠿" for _ in texts]


def text(t, level=None):
    return ("text", (t, 12, False, False), level)


def ir_of(*texts):
    return {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": t} for t in texts]}


@pytest.mark.xfail(strict=True, reason="I1 전")
def test_i1_clean_text_strips_invisible_and_nbsp():
    assert ir.clean_text(RAW) == CLEAN
    assert ir.clean_text("Tom &amp; Jerry") == "Tom &amp; Jerry"


@pytest.mark.xfail(strict=True, reason="I1 전")
def test_i1_reader_cleans_invisible_characters():
    res = d.build_ir({"items": [text(RAW)]})
    assert [n["text"] for n in res["body"] if n["type"] == "para"] == [CLEAN]


@pytest.mark.xfail(strict=True, reason="I1 전")
def test_i1_translator_gets_clean_text_even_from_hand_made_ir():
    rec = Rec()
    doc = ir.validate(ir_of(RAW))
    translate_blocks(doc, rec)
    assert rec.calls[0][0] == CLEAN
    assert doc.body[1].text == RAW                       # IR 글은 그대로


@pytest.mark.xfail(strict=True, reason="I2 전")
def test_i2_html_entities_only_when_asked():
    src = {"items": [text("Tom &amp; Jerry &lt;b&gt;bold&lt;/b&gt;")]}
    assert d.build_ir(src)["body"][1]["text"] == "Tom &amp; Jerry &lt;b&gt;bold&lt;/b&gt;"
    assert d.build_ir(src, html_entities=True)["body"][1]["text"] == "Tom & Jerry <b>bold</b>"
    assert ir.clean_text("A&nbsp;B &amp;amp;", html_entities=True) == "A B &amp;"


@pytest.mark.xfail(strict=True, reason="I3 전")
def test_i3_reader_drops_blank_paragraphs_notes_and_endnotes():
    src = {"items": [text("Real."), text("\u200b \u00a0"), ("footnote", ("   ", False), None),
                     ("endnote", ("\u200b",), None), ("box", [("text", (" \ufeff ",))], None)]}
    res = d.build_ir(src)
    assert [n["type"] for n in res["body"]] == ["page", "para"]
    ir.validate(res)


def test_i3_validate_still_rejects_blank_text():
    with pytest.raises(ir.IRError):
        ir.validate(ir_of("   "))

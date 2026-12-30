"""입력 정리 넓히기 (12-28 W3 · W47, I1 연장).

W3: Word의 줄 안 바뀌는 하이픈(Ctrl+Shift+-, `w:noBreakHyphen` → U+2011)은 ueb가 「transcriber-defined symbol …
    non-breaking hyphen」 전사자 주로 점역한다(실물 법령 하나에 1,077번) → 보통 하이픈 `-`로 바꾼다.
    줄 안 바뀌는 빈칸 U+00A0 → 빈칸(I1)과 같은 방식.
W47: 방향 표시 글자(U+200E·200F, U+202A~202E, U+2066~2069)와 낱말 이음(U+2060)은 보이지 않는 글자 — 지운다.
"""
import pytest

from en_braille_formats import ir
from en_braille_formats.layout.braille_text import translate_blocks

BIDI = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u2060"


class Rec:
    def __init__(self):
        self.sent = []

    def translate(self, texts, **kw):
        self.sent += list(texts)
        return ["⠿" for _ in texts]


def test_w3_non_breaking_hyphen_becomes_a_hyphen():
    assert ir.clean_text("sister\u2011in\u2011law, s\u2011301") == "sister-in-law, s-301"


@pytest.mark.parametrize("ch", list(BIDI))
def test_w47_direction_marks_and_word_joiner_are_removed(ch):
    assert ir.clean_text(f"left{ch}right {ch}word") == "leftright word"


def test_w3_w47_translator_gets_clean_text_from_hand_made_ir():
    """IR을 직접 만든 쪽(리더를 거치지 않음)도 번역기에는 정리된 글이 간다."""
    doc = ir.validate({"meta": {"language": "en"}, "body": [
        {"type": "para", "text": "Sub\u2011section 3\u200f applies."},
        {"type": "heading", "level": 1, "text": "\u2066Part\u2069 One"}]})
    tr = Rec()
    translate_blocks(doc, tr)
    assert "Sub-section 3 applies." in tr.sent and "Part One" in tr.sent
    assert not any(c in "".join(tr.sent) for c in "\u2011" + BIDI)


def test_existing_cleanup_is_unchanged():
    assert ir.clean_text("New\u00a0York zero\u200bwidth soft\u00adhyphen") == "New York zerowidth softhyphen"
    assert ir.clean_text("plain-hyphen \u2014 dash \u2013 en") == "plain-hyphen \u2014 dash \u2013 en"

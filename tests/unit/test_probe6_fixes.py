"""5차 예외 검증에서 나온 것 (12-17, 사용자 지시: 규정대로).

G1: 문맥 전환 기호(break symbol)의 원고 글자 \\( \\)도 ueb가 수식으로 읽으면 MATH_UNREAD (N2·E·F2 보강).
G2: 수식 구간 안 줄바꿈·탭은 LaTeX에서 빈칸과 같다. 그대로 보내면 ueb가 수식으로 읽지 못하고 글자 `\\(…\\)`로 내므로
    번역기에 보낼 때 수식 구간 안에서만 빈칸으로 바꾼다 (수식 밖 줄바꿈은 그대로).
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


class Rec:
    def __init__(self):
        self.sent = []

    def translate(self, texts, **kw):
        self.sent += texts
        return ["⠿" for _ in texts]


def doc(*nodes):
    return ir.validate({"meta": META, "body": [{"type": "page", "n": "1"}] + list(nodes)})


@pytest.mark.xfail(strict=True, reason="G1 전")
def test_g1_literal_paren_in_context_break_symbol_is_asked():
    tr = translate_blocks(doc({"type": "para", "text": "One."},
                              {"type": "break", "kind": "context", "symbol": r"\\(*\\)"},
                              {"type": "para", "text": "Two."}), Rec())
    assert [a.code for a in tr.alerts.items] == ["MATH_UNREAD"]


@pytest.mark.xfail(strict=True, reason="G2 전")
def test_g2_newline_inside_math_is_sent_as_space():
    rec = Rec()
    translate_blocks(doc({"type": "para", "text": "Then \\(a +\nb\\) here.\nNext \\(c\\t= d\\)."}), rec)
    assert rec.sent == ["Then \\(a + b\\) here.\nNext \\(c\\t= d\\)."]


@pytest.mark.xfail(strict=True, reason="G2 전")
def test_g2_tab_and_crlf_inside_math_are_spaces():
    rec = Rec()
    translate_blocks(doc({"type": "para", "text": "Then \\(a\t+\r\nb\\) here."}), rec)
    assert rec.sent == ["Then \\(a +  b\\) here."]

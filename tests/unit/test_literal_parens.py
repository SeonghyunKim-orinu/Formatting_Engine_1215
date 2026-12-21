"""원고의 글자 `\\(` `\\)`와 빈 글 IR (12-17 N2·N7).

N2: IR에서 `\\\\(` `\\\\)`는 원문 글자 `\\(` `\\)` — LaTeX와 같이 `\\\\`는 역빗금 글자 하나라 수식 시작이 아니다.
    DOCX 리더는 원문 글자 `\\(` `\\)`를 이렇게 적는다(수식은 extract가 `$…$`로 따로 준다). 번역기에는 원문 글자대로 보낸다.
    ueb는 짝 맞는 `\\(…\\)`를 언제나 수식으로 읽어(글자로 전할 입력 꼴이 없음, 12-17 확인) 그때는 MATH_UNREAD(asks)로
    알린다 — 엔진은 ueb 점자를 바꾸지 않는다(R01-002), ueb-api 쪽 요청.
N7: 보이지 않는 글자를 지우면 빈 글인 IR 글은 빈칸뿐인 글과 같이 거부한다(2차 기획서 2.2 IR 약속).
"""
import pytest

from en_braille_formats import api
from en_braille_formats.model import ir
from en_braille_formats.reader import document as d
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


def ir_of(*texts):
    return {"meta": META, "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": t} for t in texts]}


class Rec:
    def __init__(self):
        self.calls = []

    def translate(self, texts, **kw):
        self.calls.append(list(texts))
        return ["⠿" for _ in texts]


def text(t):
    return ("text", (t, 12, False, False), None)


def test_n2_escaped_parens_are_not_math():
    assert ir.math_spans(r"Regex \\(abc\\) and a lone \\( here.") == []
    both = r"Both \\(lit\\) and \(x\) math."
    assert ir.math_spans(both) == [(both.index(r"\(x"), both.index(r"\(x") + 5)]
    ir.validate(ir_of(r"Regex \\(abc\\) and a lone \\( here."))


def test_n2_reader_marks_literal_parens_and_keeps_math():
    res = d.build_ir({"items": [text(r"Regex like \(abc\) and a lone \( here."), text("Area $\\pi r^2$ ok.")]})
    paras = [n["text"] for n in res["body"] if n["type"] == "para"]
    assert paras == [r"Regex like \\(abc\\) and a lone \\( here.", r"Area \(\pi r^2\) ok."]
    ir.validate(res)


def test_n2_translator_gets_print_text_and_misread_is_asked():
    rec = Rec()
    doc = ir.validate(ir_of(r"A lone \\( here.", r"Write \\(x\\) in LaTeX."))
    tr = translate_blocks(doc, rec)
    assert rec.calls[0][:2] == [r"A lone \( here.", r"Write \(x\) in LaTeX."]
    asks = [a for a in tr.alerts.items if a.code == "MATH_UNREAD"]
    assert len(asks) == 1 and "블록 2" in asks[0].where


def test_n2_literal_pair_before_lone_paren_is_still_misread():
    """ueb는 뒤에 짝 없는 \\(가 남아도 앞의 \\(abc\\)를 수식으로 짝짓는다."""
    tr = translate_blocks(ir.validate(ir_of(r"Regex like \\(abc\\) and a lone \\( here.")), Rec())
    assert [a.code for a in tr.alerts.items] == ["MATH_UNREAD"]


def test_n2_literal_pair_across_print_pages_is_misread():
    data = {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": r"Write \\(x +"},
                                   {"type": "page", "n": "2"},
                                   {"type": "para", "text": r"y\\) here.", "cont": True, "join": "space"}]}
    tr = translate_blocks(ir.validate(data), Rec())
    assert [a.code for a in tr.alerts.items if a.code == "MATH_UNREAD"] == ["MATH_UNREAD"]


@pytest.mark.parametrize("t", ["\u200b", "\u200b \u00ad", "\ufeff\u200d"])
def test_n7_text_blank_after_cleanup_is_rejected(t):
    with pytest.raises(ir.IRError):
        ir.validate(ir_of(t))


def test_n7_format_ir_reports_blank_text_as_input_error():
    with pytest.raises(ir.IRError):
        api.format_ir(ir_of("   "), Rec())

"""원고의 글자 `\\(` `\\)`와 빈 글 IR (12-17 N2·N7).

N2: IR에서 `\\\\(` `\\\\)`는 원문 글자 `\\(` `\\)` — LaTeX와 같이 `\\\\`는 역빗금 글자 하나라 수식 시작이 아니다.
    DOCX 리더는 원문 글자 `\\(` `\\)`를 이렇게 적는다(수식은 extract가 `$…$`로 따로 준다). 번역기에는 원문 글자대로 보낸다.
    ueb는 짝 맞는 `\\(…\\)`를 언제나 수식으로 읽어(글자로 전할 입력 꼴이 없음, 12-17 확인) 그때는 MATH_UNREAD(asks)로
    알린다 — 엔진은 ueb 점자를 바꾸지 않는다(R01-002), ueb-api 쪽 요청.
N7: 보이지 않는 글자를 지우면 빈 글인 IR 글은 빈칸뿐인 글과 같이 거부한다(2차 기획서 2.2 IR 약속).
"""
import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import ir
from en_braille_formats import document as d
from en_braille_formats.layout.braille_text import translate_blocks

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
        api.run(ir_of("   "), Rec())


# ---- 사용자 정의 영역 글자 (12-29 W46) --------------------------------------------------------------------
# Word 기호 글꼴(w:sym)·PDF 글리프에서 온 U+E000~F8FF 글자는 번역기가 코드 번호 전사자 주로 점역한다. 점자는 그대로,
# 그 자리를 PRIVATE_USE_CHAR(asks)로 묻는다.

from en_braille_formats.alerts import ASKS  # noqa: E402


def _pua_asks(doc_dict):
    doc = ir.validate(doc_dict)
    tr = translate_blocks(doc, Rec())
    return [a for a in tr.alerts.items if a.code == "PRIVATE_USE_CHAR"]


def test_w46_private_use_char_is_asked_per_block():
    asks = _pua_asks(ir_of("plain text", "tick \uf050 and arrow \uf0e0 and \uf050 again"))
    assert len(asks) == 1 and asks[0].where == "블록 2" and asks[0].code in ASKS
    assert "U+F050 U+F0E0" in asks[0].message


def test_w46_no_ask_for_ordinary_text():
    assert _pua_asks(ir_of("café ✓ → — “quotes”", "plain")) == []


@pytest.mark.parametrize("node", [
    {"type": "heading", "level": 1, "text": "head \ue000"},
    {"type": "list", "items": [{"text": "item \uf8ff"}]},
    {"type": "box", "children": [{"type": "para", "text": "boxed \U000f0001"}]},
    {"type": "table", "rows": [["a", "b \ue123"], ["c", "d"]]},
])
def test_w46_private_use_char_found_in_other_blocks(node):
    asks = _pua_asks({"meta": META, "body": [{"type": "page", "n": "1"}, node]})
    assert len(asks) == 1, asks


def test_w46_title_and_running_head_are_checked():
    asks = _pua_asks({"meta": {"language": "en", "title": "T \uf021", "running_head": "R \uf022"},
                      "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "x"}]})
    assert {a.where for a in asks} == {"표제", "running head"}


def test_w46_braille_is_unchanged():
    doc = ir.validate(ir_of("tick \uf050"))
    rec = Rec()
    translate_blocks(doc, rec)
    assert rec.calls[0][0] == "tick \uf050"                # 번역기에는 원문 그대로

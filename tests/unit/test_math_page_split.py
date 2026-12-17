"""인쇄 쪽 경계가 수식 구간 안에 있을 때 (12-17 N1).

근거: Formats §1.10.1(R01-091) 「인쇄 쪽 사이에서 나뉜 것은 인쇄본을 따른다」, UPDATE-2024 #3(§1.11.3 e, R01-101)
「부호 전환 표시는 인쇄 쪽 번호 때문에 끝맺지 않아도 된다」, Nemeth 4.8.2 「수식을 나누지 않는 것이 우선」.
→ 쪽 바뀜 표시는 인쇄본 자리(수식 안)에 두고, 수식은 닫지 않고 이어 간다. IR 짝 검사는 이어지는 단락을 합친 글로.
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import document as d, pdfpages
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


def chain(*parts, join="space"):
    body = [{"type": "page", "n": "1"}, {"type": "para", "text": parts[0]}]
    for k, p in enumerate(parts[1:], start=2):
        body += [{"type": "page", "n": str(k)}, {"type": "para", "text": p, "cont": True, "join": join}]
    return {"meta": META, "body": body}


class Rec:
    def __init__(self):
        self.calls = []

    def translate(self, texts, **kw):
        self.calls.append(list(texts))
        return ["⠿" for _ in texts]


@pytest.mark.rule("R01-091")
@pytest.mark.rule("R01-101")
@pytest.mark.xfail(strict=True, reason="N1 전")
def test_n1_math_span_may_cross_print_pages():
    ir.validate(chain(r"Start \(x +", r"y = 2\) ends."))
    ir.validate(chain(r"A \(a +", "b +", r"c\) end."))          # 두 쪽 경계를 건너는 수식


@pytest.mark.rule("R01-091")
def test_n1_unbalanced_chain_is_still_rejected():
    with pytest.raises(ir.IRError):
        ir.validate(chain(r"Start \(x +", "y = 2 ends."))
    with pytest.raises(ir.IRError):
        ir.validate(chain(r"Start \(x\) and", r"y\) ends."))


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="N1 전")
def test_n1_translator_gets_balanced_pieces():
    """앞 조각에는 \\), 뒤 조각에는 \\(를 붙여 보낸다 — 붙인 지시자는 점자에서 걷는다."""
    rec = Rec()
    translate_blocks(ir.validate(chain(r"Start \(x +", r"y = 2\) ends.")), rec)
    sent = rec.calls[0]
    assert r"Start \(x + y = 2\) ends." in sent
    assert r"Start \(x +\)" in sent and r"\(y = 2\) ends." in sent


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="N1 전")
def test_n1_reader_with_pdf_boundary_inside_math_gives_valid_ir():
    data = d.build_ir({"items": [("text", (r"The long formula \(a + b + c + d = e\) appears in the middle of this text.",
                                           12, False, False), None)]})
    data, _ = pdfpages.place_pages(data, ["The long formula a + b", "+ c + d = e appears in the middle of this text."],
                                   expected=2)
    doc = ir.validate(data)
    paras = [n for n in doc.body if isinstance(n, ir.Para)]
    assert len(paras) == 2 and paras[1].cont

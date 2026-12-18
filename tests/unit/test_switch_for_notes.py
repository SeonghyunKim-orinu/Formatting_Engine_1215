"""R16-029 (UPDATE-2024 #24, §16.5.1 j — 통합본:9507): 인쇄 쪽 바뀜을 넘는 본문에서 부호 전환 지시자를 쓰는 중이면
주석(각주) 앞에서 끝맺는다. 각주는 그 인쇄 쪽 끝(쪽 바뀜 표시 앞)에 놓이므로, 수식이 쪽 경계를 건너고 그 쪽에 각주가
있으면 앞 조각 끝에 닫는 지시자 ⠸⠱, 뒤 조각 첫머리에 여는 지시자 ⠸⠩(이어지는 수식을 다시 엶 — (안), decisions).
쪽 바뀜 표시만이면 끝맺지 않는다(UPDATE-2024 #3, R01-101). 12-17 9차 예외 검증, 사용자 결정으로 [V].
"""
import pytest

from en_braille_formats.common.brf import NEM_CLOSE, NEM_OPEN, to_unicode
from en_braille_formats.model import ir
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}
MAP = {r"See \(a + b\) ok.": ",SEE _% A+B _: OK4", r"See \(a +\)": ",SEE _% A+ _:", r"\(b\) ok.": "_% B _: OK4",
       r"See \(a +": ",SEE _*\"<A +", "Note.": ",NOTE4", "*Note.": "\"9,NOTE4", "Body.*": ",BODY4\"9"}


class Map:
    def translate(self, texts, **kw):
        return [to_unicode(MAP[t]) for t in texts]


def doc(note=True):
    body = [{"type": "page", "n": "1"}, {"type": "para", "text": "Body.*"}]
    if note:
        body.append({"type": "footnote", "mark": "*", "text": "Note."})
    body += [{"type": "para", "text": r"See \(a +"}, {"type": "page", "n": "2"},
             {"type": "para", "text": r"\(b\) ok.".replace(r"\(", ""), "cont": True, "join": "space"}]
    return ir.validate({"meta": META, "body": body})


@pytest.mark.xfail(strict=True, reason="R16-029 전")
@pytest.mark.rule("R16-029")
def test_switch_closed_before_notes_and_reopened():
    tr = translate_blocks(doc(), Map())
    i = next(k for k, n in enumerate(doc().body) if isinstance(n, ir.Para) and n.cont)
    head, tail = tr.nodes[i - 2].units[0], tr.nodes[i].units[0]
    assert head == to_unicode(",SEE _% A+ _:")
    assert tail == to_unicode("_% B _: OK4")


@pytest.mark.rule("R01-101")
def test_no_notes_switch_not_terminated():
    tr = translate_blocks(doc(note=False), Map())
    i = next(k for k, n in enumerate(doc(note=False).body) if isinstance(n, ir.Para) and n.cont)
    assert tr.nodes[i - 2].units[0] == to_unicode(",SEE _% A+")
    assert tr.nodes[i].units[0] == to_unicode("B _: OK4")

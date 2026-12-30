"""원고 글자 `\\[` `\\]` (12-28 W48).

ueb는 짝 맞는 `\\[…\\]`도 `\\(…\\)`처럼 수식(display)으로 읽는다. 원고에 글자로 적힌 `\\[ … \\]`(LaTeX 설명서 등)는
그래서 알림 없이 수식 점자가 됐다. 12-17 N2(`\\( \\)`)와 같이 점자는 바꾸지 않고(R01-002) MATH_UNREAD(asks)로 알린다.
짝이 없는 `\\[` 하나, 역빗금 둘(`\\\\[`, LaTeX 줄바꿈), 수식 구간 안의 `\\[`는 알리지 않는다.
"""
import pytest

from en_braille_formats import ir
from en_braille_formats.layout.braille_text import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


def ir_of(*texts, title=None):
    return {"meta": {**META, "title": title}, "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": t} for t in texts]}


class Rec:
    def __init__(self):
        self.calls = []

    def translate(self, texts, **kw):
        self.calls.append(list(texts))
        return ["⠿" for _ in texts]


def asks(*texts, title=None):
    rec = Rec()
    tr = translate_blocks(ir.validate(ir_of(*texts, title=title)), rec)
    return [a for a in tr.alerts.items if a.code == "MATH_UNREAD"], rec


@pytest.mark.parametrize("t", [r"Display math is written \[x^2\] in LaTeX.",
                               r"Open with \[ and close with \] on its own line.",
                               r"Math \(a\) then a literal \[b\] pair."])
def test_w48_literal_bracket_pair_is_asked(t):
    got, rec = asks(r"Plain first paragraph.", t)
    assert len(got) == 1 and "블록 2" in got[0].where and r"\[ \]" in got[0].message
    assert rec.calls[0][1] == t                    # 번역기에는 원문 그대로 (점자는 ueb 그대로)


@pytest.mark.parametrize("t", [r"A lone \[ here.", r"Only a closing \] here.",
                               r"Line break \\[2pt] in a table.", r"Inside math \(\left\[ x \right\]\) ok.",
                               r"Plain [brackets] and \backslash."])
def test_w48_not_asked(t):
    assert asks(t)[0] == []


def test_w48_title_is_checked_too():
    got, _ = asks("Body.", title=r"Writing \[E=mc^2\] in LaTeX")
    assert [a.where for a in got] == ["표제"]


def test_w48_paren_message_is_unchanged():
    got, _ = asks(r"Write \\(x\\) in LaTeX.")
    assert len(got) == 1 and r"\( \)" in got[0].message

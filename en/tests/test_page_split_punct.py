"""인쇄 쪽이 문장부호 바로 뒤에서 바뀔 때 (12-28 W42, R01-091 · §1.10.1).

인쇄 쪽 경계가 빈칸 없이 다음 낱말로 이어지면(join none) 나뉜 낱말로 보고 앞 조각 끝에 ⠤를 붙였다(E-1 기본값).
경계 바로 앞이 하이픈·줄표·빗금·`&`·말줄임표·마침표면 낱말이 글자 사이에서 나뉜 것이 아니라 인쇄본의 부호 뒤에서 쪽만
바뀐 것이다 — 「Follow print」: ⠤를 더하지 않는다(`well-` / `known` → `WELL-`, 전에는 `WELL--`).
글자와 글자 사이에서 나뉜 낱말(`menin` / `gitis`)은 그대로 ⠤와 PAGE_SPLIT_WORD.
"""
import pytest

from en_braille_formats import ir
from en_braille_formats.brf import to_unicode
from en_braille_formats.layout.braille_text import translate_blocks

META = {"language": "en", "title": None, "running_head": None}
SIGN = {"-": "-", "—": ",-", "/": "_/", "&": "@&", "…": "444", ".": "4", " ": " ", "?": "8", ",": "1"}


class CharTr:
    """글자마다 정해진 점자(BRF) — 이은 점역 = 앞 조각 + 뒤 조각이라 경계가 늘 확실하다."""

    def translate(self, texts, **kw):
        return [to_unicode("".join(SIGN.get(c, c.upper()) for c in t)) for t in texts]


def split(front, back):
    doc = ir.validate({"meta": META, "body": [
        {"type": "page", "n": "1"}, {"type": "para", "text": front},
        {"type": "page", "n": "2"}, {"type": "para", "text": back, "cont": True, "join": "none"}]})
    tr = translate_blocks(doc, CharTr())
    return tr.nodes[1].units[0], tr.nodes[3].units[0], {a.code for a in tr.alerts.items}


@pytest.mark.rule("R01-091")
@pytest.mark.parametrize("front, back, head", [
    ("It was well-", "known here.", "IT WAS WELL-"),
    ("A pre-", "war house.", "A PRE-"),
    ("He stopped—", "and waited.", "HE STOPPED,-"),
    ("Take one/", "two pills.", "TAKE ONE_/"),
    ("And so…", "we left.", "AND SO444"),
    ("Some tools, e.g.", "the saw.", "SOME TOOLS1 E4G4"),
    ("Law firm A&", "B Partners.", "LAW FIRM A@&"),
])
def test_w42_page_break_right_after_a_print_sign_adds_no_hyphen(front, back, head):
    got_head, got_tail, codes = split(front, back)
    assert got_head == to_unicode(head)                    # 인쇄본 부호 하나뿐 — ⠤를 더하지 않음
    assert got_tail == CharTr().translate([back])[0]
    assert "PAGE_SPLIT_WORD" not in codes


@pytest.mark.rule("R01-091")
def test_word_divided_between_letters_still_gets_the_hyphen():
    got_head, got_tail, codes = split("The menin", "gitis spreads.")
    assert got_head == to_unicode("THE MENIN-")
    assert got_tail == to_unicode("GITIS SPREADS4")
    assert "PAGE_SPLIT_WORD" in codes


@pytest.mark.rule("R01-091")
def test_letter_before_and_sign_after_the_break_still_counts_as_divided():
    """경계 앞이 글자면(뒤가 부호로 시작해도) 지금처럼 나뉜 낱말 — 바뀌는 것은 앞 조각이 부호로 끝날 때뿐."""
    got_head, _, codes = split("It was well", "-known here.")
    assert got_head.endswith(to_unicode("L-")) and "PAGE_SPLIT_WORD" in codes

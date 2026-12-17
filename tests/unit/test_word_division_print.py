"""인쇄본을 따르는 낱말 나누기 (12-17 N5·N6).

N5: 인쇄 쪽 사이에서 나뉜 낱말(§1.10.1 「인쇄본을 따른다」, R01-091)은 E-1 기본값으로 줄 끝 나눔 규칙을 준용해 ⠤를
    붙인다. 컴퓨터 주소의 줄 끝 나눔 규칙은 GTM 2014 17.2의 줄 이음 ⠐이므로, 나뉜 낱말이 주소이면 ⠐를 붙인다.
N6: 줄보다 긴 낱말은 원고의 소프트 하이픈(U+00AD, 인쇄본의 음절 나눔) 자리에서 먼저 나눈다(§1.10.1 「음절 나눔은
    인쇄본을 따른다」, R01-090). 소프트 하이픈은 번역기에 보내기 전에 지운다(I1).
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import to_unicode
from en_braille_formats.model import ir
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}
SHY = "\u00ad"


class Plain:
    """글자마다 BRF 글자 하나로 — 경계를 확실히 찾을 수 있는 가짜 번역기."""

    def translate(self, texts):
        return [to_unicode(t.upper()) for t in texts]


def split_ir(front, back, join="none"):
    return {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": front},
                                   {"type": "page", "n": "2"},
                                   {"type": "para", "text": back, "cont": True, "join": join}]}


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="N5 전")
def test_n5_address_split_between_print_pages_gets_continuation():
    tr = translate_blocks(ir.validate(split_ir("Read https://www.example.com/a/", "b/c.html now.")), Plain())
    head = tr.nodes[1].units[0]
    assert head.endswith("⠐") and not head.endswith("⠤⠐") and not head.endswith("⠤")
    assert [a.code for a in tr.alerts.items] == ["PAGE_SPLIT_WORD"]


@pytest.mark.rule("R01-091")
def test_n5_ordinary_word_split_keeps_hyphen():
    tr = translate_blocks(ir.validate(split_ir("The menin", "gitis spreads.")), Plain())
    assert tr.nodes[1].units[0].endswith("⠤")


@pytest.mark.rule("R01-090")
@pytest.mark.xfail(strict=True, reason="N6 전")
def test_n6_long_word_divides_at_print_soft_hyphen():
    word = SHY.join(["super", "cali", "fragi", "listic", "expi", "ali", "docious"])
    data = {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "The " + word + " day."}]}
    res = api.format_ir(data, Plain(), overrides={"page": {"cells_per_line": 20}}, end_statement=False)
    assert "FORCED_SPLIT" not in {a.code for a in res.findings}, res.findings
    assert not res.engine_errors, res.engine_errors
    lines = [ln.strip("⠀") for ln in res.pages[0] if ln.strip("⠀")]
    syl = word.split(SHY)
    runs = {to_unicode("".join(syl[i:j]).upper()) for i in range(len(syl)) for j in range(i + 1, len(syl) + 1)}
    ups = [ln.rsplit("⠀", 1)[-1] for ln in lines if ln.endswith("⠤")]
    assert ups and all(u[:-1] in runs for u in ups), lines         # 윗조각 = 이어지는 음절들
    assert res.preserve_ok and not res.lint


@pytest.mark.rule("R01-090")
@pytest.mark.xfail(strict=True, reason="N6 전")
def test_n6_sources_are_what_the_translator_got():
    tr = translate_blocks(ir.validate({"meta": META, "body": [{"type": "page", "n": "1"},
                                                              {"type": "para", "text": f"a{SHY}b c\u200bd"}]}), Plain())
    assert tr.sources[0][0] == "ab cd"
    assert tr.syllables == {"ab": ["a", "b"]}

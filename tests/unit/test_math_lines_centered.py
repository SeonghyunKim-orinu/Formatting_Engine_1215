"""가운데 제목의 수식·주소 줄 바꾸기와 붙은 수식 구간 (12-17 N3·N4).

근거: Nemeth 2022 4.8.1(ueb_nameth_rbmt `main_reference/nemeth_markdownfiles/04-code-switching-partb.md:57-67`)
「여는 지시자는 가운데 제목 줄 끝에 둘 수 없다, 4.8.2가 제목 줄 고르기보다 앞선다」, 4.8.2(68-85) 「수식을 나누지 않는 것이
우선 — 한쪽 지시자만 수식과 한 줄에 들어가면 여는 지시자는 앞 줄, 닫는 지시자는 다음 줄에 둘 수 있다」, 26.2 a 「비교 기호
앞」, GTM 2014 17.2 「주소를 나눈 줄 끝에 ⠐」, R04-023 「긴 가운데 제목은 줄을 고르게」.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import to_unicode
from en_braille_formats.layout.lines import NEMETH_COMPARISON, make_line

OPEN, CLOSE, CONT = "⠸⠩", "⠸⠱", "⠐"
META = {"language": "en", "title": None, "running_head": None}
MATH = to_unicode(',!N _% .,S;I.K1"^N"?A;I B;I"/>A;I^2 + B;I^2"]# "K: !;0^1 ?F(T)/1+T^2"# DT+LIM;N $O ,="(1+?1/N#)^N _:')
URL = to_unicode(',S\\RCE HTTPS3_/_/WWW4EXAMPLE-NEWS-SITE4COM_/_W_/#BJBE_/#AB_/#AG_/V]Y-L;G->TICLE-TITLE-GOES-"H4HTML')
WORD = to_unicode(",! ,PNEUMON\\LTRAMICROSCOPICSILICOVOLCANOCONIOSISEXTRAORD9>ILY")
GLUED = to_unicode(" ".join(f"_% X{i} .K #{i} _:" for i in range(9)).replace("_: _%", "_:_%"))


class Map:
    """글 → 점자를 정해 둔 번역기."""

    def __init__(self, m):
        self.m = m

    def translate(self, texts):
        return [self.m[t] for t in texts]


def heading(braille, level=1):
    data = {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "heading", "level": level, "text": "H"},
                                   {"type": "para", "text": "P"}]}
    res = api.format_ir(data, Map({"H": braille, "P": to_unicode("TEXT4")}), end_statement=False)
    lines = [ln.strip("⠀") for ln in res.pages[0][:-1] if ln.strip("⠀")]
    return res, lines[:-1] if lines[-1] == to_unicode("TEXT4") else lines


def last_token(line):
    return line.rsplit("⠀", 1)[-1]


@pytest.mark.rule("R04-023")
@pytest.mark.xfail(strict=True, reason="N3 전")
def test_n3_centered_heading_math_follows_nemeth_rules():
    res, lines = heading(MATH)
    assert lines and not res.lint and res.preserve_ok
    assert not any(ln.endswith(OPEN) for ln in lines), lines                     # 4.8.1
    assert not any(last_token(ln) in NEMETH_COMPARISON for ln in lines), lines   # 26.2 a: 비교 기호 뒤 아님
    assert "FORCED_SPLIT" in {a.code for a in res.findings}                       # 비교 기호 하나뿐 → 억지 자리 알림


@pytest.mark.rule("R04-023")
@pytest.mark.xfail(strict=True, reason="N3 전")
def test_n3_centered_heading_long_url_has_continuation_on_every_split():
    res, lines = heading(URL)
    url_lines = lines[1:]
    assert len(url_lines) >= 3 and not res.lint and res.preserve_ok
    assert all(ln.endswith(CONT) for ln in url_lines[:-1]), url_lines


@pytest.mark.rule("R04-023")
@pytest.mark.xfail(strict=True, reason="N3 전")
def test_n3_centered_heading_forced_split_is_reported():
    res, _ = heading(WORD)
    assert "FORCED_SPLIT" in {a.code for a in res.findings}


@pytest.mark.rule("R04-023")
def test_n3_cell5_heading_still_reports():
    res, _ = heading(WORD, level=2)
    assert "FORCED_SPLIT" in {a.code for a in res.findings}


@pytest.mark.xfail(strict=True, reason="N4 전")
def test_n4_glued_spans_break_at_switches_not_after_comparison():
    """ueb는 빈칸 하나 사이 두 구간을 ⠸⠱⠸⠩로 붙여 낸다 → 구간을 통째로 옮길 빈칸이 없으면 지시자 옆에서 바꾼다(4.8.2)."""
    text, lines = GLUED, []
    while text:
        ln = make_line(text, 1, 20, full_width=20)
        assert not ln.note, (lines, ln)
        lines.append(ln.text)
        text = ln.rest
    assert all(len(ln) <= 20 for ln in lines)
    assert not any(last_token(ln) in NEMETH_COMPARISON for ln in lines), lines

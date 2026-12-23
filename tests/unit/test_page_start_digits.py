"""12-23 웹 검증 W40: 인쇄 쪽 첫머리가 Word 자동 번호 제목(`2. Method`)이면 쪽 경계가 앞 쪽 끝 숫자를 먹음.

자동 번호(`2.`)는 원고 IR 글에 없다. 대조 글은 글자·숫자만 이어 붙이므로 앞 쪽 끝 「page 12.」와 제목 「Method」가
`page12method`가 되어, 인쇄 쪽 글 `2method…`가 `12`의 `2`에서 맞는다 → 「See page 1」 / 쪽 바뀜 표시 / 「2.」
(알림 없음, 점자에서 숫자가 바뀜). 쪽 바뀜 표시는 인쇄본 자리에 둔다(§1.10.1·R01-091, R01-092):
인쇄본에서 앞 쪽 낱말 `12`는 온전하므로 쪽 경계는 그 뒤다.
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import pdfpages


def _ir(*nodes):
    return {"meta": {"language": "en"}, "body": [{"type": "page", "n": "1"}, *nodes]}


def P(t):
    return {"type": "para", "style": "indented", "text": t}


def H(t):
    return {"type": "heading", "level": 2, "text": t}


BODY = "Body text of the next section continues here with several more words."


def _texts(res):
    """쪽 노드를 `|`로 보인 글 목록."""
    return ["|" if n["type"] == "page" else n["text"] for n in res["body"]]


@pytest.mark.rule("R01-091")
@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("end, num", [("See page 12.", "2."), ("See Table 4.", "4."), ("See Figure 20.", "7.10"),
                                      ("See Figure 33.", "9.2.3"), ("In 2019 we wrote 1984", "4")])
def test_w40_numbered_heading_does_not_eat_digits_of_previous_page(end, num):
    doc = _ir(P(end), H("Method"), P(BODY))
    res, alerts = pdfpages.place_pages(doc, [f"{end}\n1", f"{num} Method\n{BODY}\n2"])
    assert _texts(res)[1:] == [end, "|", "Method", BODY]
    assert [a for a in alerts if a[0] != "PAGE_COUNT_MISMATCH"] == []
    ir.validate(res)


@pytest.mark.rule("R01-091")
def test_w40_heading_number_in_manuscript_stays_with_heading():
    """제목 번호가 원고에도 있으면(`2. Method`) 쪽 경계는 그 번호 앞."""
    doc = _ir(P("See page 12."), H("2. Method"), P(BODY))
    res, _ = pdfpages.place_pages(doc, ["See page 12.\n1", f"2. Method\n{BODY}\n2"])
    assert _texts(res)[1:] == ["See page 12.", "|", "2. Method", BODY]


@pytest.mark.rule("R01-091")
def test_w40_number_divided_across_print_pages_still_splits():
    """인쇄본에서 숫자 낱말이 쪽 사이에 나뉘어 있으면(쪽 첫 토막이 숫자뿐이 아님) 그대로 나눈다 — 고치는 범위 밖."""
    doc = _ir(P("The explosives factory burned."))
    res, _ = pdfpages.place_pages(doc, ["The explo-\n1", "sives factory burned.\n2"])
    assert _texts(res)[1:] == ["The explo", "|", "sives factory burned."]


@pytest.mark.rule("R01-092")
def test_w40_page_starting_with_number_in_manuscript_is_unchanged():
    """인쇄 쪽이 원고에도 있는 숫자 낱말로 시작하면 그 앞에서 쪽이 바뀐다(옮기지 않음)."""
    doc = _ir(P("The year was long. 2019 was a good year for the whole team and everyone."))
    res, _ = pdfpages.place_pages(doc, ["The year was long.\n1", "2019 was a good year for the whole team and everyone.\n2"])
    assert _texts(res)[1:] == ["The year was long.", "|", "2019 was a good year for the whole team and everyone."]


@pytest.mark.rule("R01-092")
def test_w40_same_number_ending_one_page_and_starting_the_next_is_unchanged():
    """앞 쪽이 `in 1999`로 끝나고 다음 쪽이 원고에도 있는 `1999 was`로 시작하면 옮기지 않는다(앞 쪽 글이 그 자리에서 끝남)."""
    doc = _ir(P("It all began in 1999"), P("1999 was a good year for the whole team and everyone."))
    res, _ = pdfpages.place_pages(doc, ["It all began in 1999\n1", "1999 was a good year for the whole team and everyone.\n2"])
    assert _texts(res)[1:] == ["It all began in 1999", "|", "1999 was a good year for the whole team and everyone."]


@pytest.mark.rule("R01-091")
def test_w40_page_starting_with_number_word_and_unnumbered_heading():
    """인쇄 쪽이 「Figure 33.」 + 원고에 없는 번호 「9.2.3」 제목으로 시작하면 쪽 경계는 「Figure」 앞(앞 쪽 끝 자리)."""
    doc = _ir(P("An example layout is shown on Figure 33."), H("Urgent works"), P(BODY))
    res, _ = pdfpages.place_pages(doc, ["An example layout is shown on\n1", f"Figure 33.\n9.2.3 Urgent works\n{BODY}\n2"])
    assert _texts(res)[1:] == ["An example layout is shown on", "|", "Figure 33.", "Urgent works", BODY]


@pytest.mark.rule("R01-091")
def test_w40_previous_page_empty_uses_last_page_with_text():
    """앞 인쇄 쪽이 비어 있으면(그림만) 글이 있는 앞 쪽의 끝으로 맞춘다."""
    doc = _ir(P("See page 12."), H("Method"), P(BODY))
    res, _ = pdfpages.place_pages(doc, ["See page 12.\n1", "\n2", f"2. Method\n{BODY}\n3"])
    texts = _texts(res)[1:]
    assert texts[0] == "See page 12." and "Method" in texts and texts[-1] == BODY

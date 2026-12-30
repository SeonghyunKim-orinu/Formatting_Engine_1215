"""12-23 웹 검증 W45: 꾸민 인쇄 쪽 번호(`- 3 -`, `[3]`, `Page 3` …)를 읽기.

전에는 숫자만 있는 줄만 쪽 번호로 읽었다. 꾸민 꼴은 숫자를 #로 바꾸면 모든 쪽에서 같은 줄이라
꼬리말로 먼저 걷혀, 번호를 하나도 읽지 못하고 DOCX 첫 번호부터 알림 없이 셌다
(로마 숫자 머리말 + 본문 1부터인 원고에서 쪽 번호가 모두 틀림).

- 인쇄 쪽 번호는 모두 점자에 옮기고(§1.11.1, 통합본:760, R01-092), 꼬리말은 옮기지 않는다(§1.1.11, 통합본:518, R01-013).
  `Page`·`p.`·`of 10`·`|` 뒤 문서 이름은 꼬리말 꾸밈으로 보고 번호만 쓴다(12-23 사용자 결정 — R01-125의 「번호 앞 낱말」로 보지 않음).
- 꾸민 꼴은 여러 쪽에 되풀이될 때만 쪽 번호로 읽는다(본문 가장자리의 `(3)` 같은 조항 번호를 잘못 읽지 않게).
- 쪽 번호를 하나도 읽지 못해 세어서 붙이면 PAGE_COUNT_MISMATCH로 묻는다(12-23 사용자 결정, 코드 재사용).
"""
import pytest

from en_braille_formats.structure import pdfpages

TEXTS = ["alpha beta gamma", "delta epsilon zeta", "eta theta iota", "kappa lambda mu"]


def _with(form, texts=TEXTS, labels=None, top=True):
    labels = labels or [str(i + 1) for i in range(len(texts))]
    return [f"{form.format(n)}\n{t}" if top else f"{t}\n{form.format(n)}" for n, t in zip(labels, texts)]


FORMS = ["- {} -", "– {} –", "— {} —", "-{}-", "[{}]", "({})", "Page {}", "PAGE {}", "page {} of 4", "Page {}/4",
         "p. {}", "{} of 4", "{} | Annual Report 2025", "Annual Report 2025 | {}",
         "Page {} of 37 ASF1_ V4.0", "Page {} of 5  Workers and Temporary Workers", "Workplace Gender Equality Act 2012 {}"]


@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-013")
@pytest.mark.parametrize("top", [True, False])
@pytest.mark.parametrize("form", FORMS)
def test_w45_decorated_page_numbers_are_read(form, top):
    body, nums = pdfpages.strip_furniture(_with(form, top=top))
    assert nums == ["1", "2", "3", "4"]
    assert body == TEXTS


@pytest.mark.rule("R01-092")
def test_w45_roman_front_matter_then_arabic_body():
    """Word 구역 2개: 머리말 `- i -`…, 본문 `- 1 -`부터 — 쪽 번호가 인쇄된 대로."""
    texts = [f"page text number {w}" for w in "one two three four five six".split()]
    labels = ["i", "ii", "iii", "1", "2", "3"]
    body, nums = pdfpages.strip_furniture(_with("- {} -", texts, labels, top=False))
    assert nums == labels
    assert body == texts
    doc = {"meta": {"language": "en"}, "body": [{"type": "page", "n": "1"}] +
           [{"type": "para", "text": t} for t in texts]}
    res, alerts = pdfpages.place_pages(doc, _with("- {} -", texts, labels, top=False))
    assert [n["n"] for n in res["body"] if n["type"] == "page"] == labels
    assert alerts == []


@pytest.mark.rule("R01-092")
def test_w45_lone_clause_number_on_one_page_is_not_a_page_number():
    """한 쪽 가장자리에만 있는 `(3)`은 조항 번호 — 쪽 번호로 읽지 않고 본문에 남긴다."""
    pages = ["alpha beta gamma", "delta epsilon\n(3)", "eta theta iota", "kappa lambda mu"]
    body, nums = pdfpages.strip_furniture(pages)
    assert nums == [None] * 4
    assert body[1] == "delta epsilon\n(3)"


@pytest.mark.rule("R01-092")
def test_w45_no_page_number_read_asks():
    """쪽 번호를 하나도 읽지 못해 세어서 붙이면 묻는다 (12-23 사용자 결정: PAGE_COUNT_MISMATCH)."""
    doc = {"meta": {"language": "en"}, "body": [{"type": "page", "n": "1"}] +
           [{"type": "para", "text": t} for t in TEXTS]}
    res, alerts = pdfpages.place_pages(doc, list(TEXTS))
    assert [n["n"] for n in res["body"] if n["type"] == "page"] == ["1", "2", "3", "4"]
    assert [a[0] for a in alerts] == ["PAGE_COUNT_MISMATCH"]
    assert alerts[0][1] == "문서 전체" and "읽지 못" in alerts[0][3]


@pytest.mark.rule("R01-092")
def test_w45_one_page_pdf_without_number_does_not_ask():
    """한 쪽짜리 PDF는 번호가 없어도 묻지 않는다(첫 번호 하나뿐이라 셀 것이 없음)."""
    doc = {"meta": {"language": "en"}, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": TEXTS[0]}]}
    _, alerts = pdfpages.place_pages(doc, [TEXTS[0]])
    assert alerts == []


@pytest.mark.rule("R01-092")
def test_w45_same_number_on_every_page_is_not_a_page_number():
    """모든 쪽에 같은 숫자(머리말의 연도 `Annual Report 2025`, `- 7 -`)는 쪽 번호가 아니다 — 쪽마다 번호가 달라야 한다(W23과 같은 갈래)."""
    for form in ("Annual Report 2025", "Annual Report | 2025", "- 7 -"):
        body, nums = pdfpages.strip_furniture([f"{form}\n{t}" for t in TEXTS])
        assert nums == [None] * 4, form

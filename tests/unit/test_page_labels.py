"""원본 쪽 번호와 인쇄 PDF의 이상한 입력 — 12-17 검증 P1~P3.

알림 코드는 새로 만들지 않는다(12-17 사용자 결정): 스캔 PDF·번호가 거꾸로·되풀이는 PAGE_COUNT_MISMATCH(asks).
- P1 글 층 없는 PDF(스캔본): 쪽 글이 거의 비어 있으면 쪽 경계를 정할 수 없음 → 알림 없이 틀렸음
- P2 원본 쪽 번호가 거꾸로(5 → 3)·되풀이(5 → 5) → 알림 없었음
- P3 번호가 지나치게 길면 오류 문구가 원인을 말하지 않았음(「시작 칸 3이 … -3」)
"""
import pytest

from en_braille_formats import api
from en_braille_formats.reader import pdfpages
from en_braille_formats.translate import translators as T

pytestmark = pytest.mark.xfail(reason="P1~P3 고치기 전 (12-17)")   # 고치는 커밋에서 지운다


class Plain:
    def translate(self, texts):
        from en_braille_formats.common.brf import to_unicode
        return [to_unicode("".join(c for c in t.upper() if c.isalnum() or c == " ")) for t in texts]


def page(n, **k):
    return {"type": "page", "n": n, **k}


def para(t="text here"):
    return {"type": "para", "text": t}


def run(*body):
    return api.format_ir({"meta": {}, "body": list(body)}, Plain(), end_statement=False)


def mismatch(res):
    return [a for a in res.asks if a.code == "PAGE_COUNT_MISMATCH"]


# ---- P1 스캔 PDF ---------------------------------------------------------------------------------

DATA = {"meta": {}, "body": [page("1"), para("Alpha beta gamma delta."), para("Epsilon zeta eta theta.")]}


@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("pages", [["", "", ""], ["", "  ", "\n"], ["Alpha beta gamma delta.", "", "", ""]],
                         ids=["all-empty", "whitespace", "mostly-empty"])
def test_p1_pdf_without_text_layer_asks(pages):
    _, alerts = pdfpages.place_pages(DATA, pages, expected=len(pages))
    got = [a for a in alerts if a[0] == "PAGE_COUNT_MISMATCH"]
    assert got and any("글" in a[3] and "스캔" in a[3] for a in got), alerts


@pytest.mark.rule("R01-092")
def test_p1_one_blank_page_among_text_pages_is_not_a_scan():
    pages = ["Alpha beta gamma delta.", "", "Epsilon zeta eta theta."]
    _, alerts = pdfpages.place_pages(DATA, pages, expected=3)
    assert not any("스캔" in a[3] for a in alerts), alerts


# ---- P2 거꾸로·되풀이 ------------------------------------------------------------------------------

@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("seq, word", [
    (["5", "3"], "거꾸로"), (["5", "5"], "되풀이"), (["iii", "ii"], "거꾸로"), (["x", "x"], "되풀이"),
    (["1", "2", "10", "4"], "거꾸로"),
])
def test_p2_backward_or_repeated_print_numbers_ask(seq, word):
    body = []
    for n in seq:
        body += [page(n), para()]
    got = mismatch(run(*body))
    assert len(got) == 1 and word in got[0].message, got


@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("seq", [["1", "2", "3"], ["i", "ii", "1", "2"], ["3", "5"], ["9", "10", "11"]],
                         ids=["plain", "roman-then-arabic", "skipped", "digits-grow"])
def test_p2_normal_sequences_do_not_ask(seq):
    body = []
    for n in seq:
        body += [page(n), para()]
    assert mismatch(run(*body)) == []


@pytest.mark.rule("R01-092")
def test_p2_combined_pages_use_last_number():
    assert mismatch(run(page("5", kind="combined", last="6"), para(), page("7"), para())) == []
    got = mismatch(run(page("5", kind="combined", last="8"), para(), page("7"), para()))
    assert got and "거꾸로" in got[0].message


# ---- P3 지나치게 긴 번호 ---------------------------------------------------------------------------

@pytest.mark.rule("R01-094")
@pytest.mark.parametrize("n", ["x" * 40, "1" * 36, "a" * 34])
def test_p3_too_long_label_says_why(n):
    res = run(page("1"), para(), page(n), para())
    assert res.engine_errors and any("원본 쪽 번호" in e and "너무 깁니다" in e for e in res.engine_errors), \
        res.engine_errors


@pytest.mark.rule("R01-094")
def test_p3_long_but_usable_label_is_fine():
    res = run(page("1"), para(), page("x" * 20), para("some words here " * 10))
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok

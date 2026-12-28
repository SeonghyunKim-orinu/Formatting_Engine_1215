"""12-28 실물 검증 우선순위 1 — W41·W15: 쪽 경계가 인쇄본 자리에서 어긋남 (§1.10.1·R01-091).

- W41: 쪽 첫머리 단락이 따옴표·괄호가 아닌 기호(`—` `…` `$` `£` `€` `/` …)로 시작하면 그 기호만 앞 쪽 끝에 남고
  하이픈이 붙었다(`$5 million` → `@S-` / 쪽 바뀜 / `#E MILLION`, 헛 PAGE_SPLIT_WORD).
  새 쪽 첫 낱말에 붙은 기호 묶음이 빈칸·단락 첫머리 뒤에서 시작하면 묶음째 새 쪽으로 옮긴다(12-15 여는 따옴표 결정을 넓힘).
- W15: 홀수·짝수 쪽 머리말처럼 걷히지 않은 머리말 끝 글자가 앞 쪽 끝 글자와 같으면 쪽 경계가 한 글자 앞에 잡혀
  인쇄본에서 온전한 낱말을 나눴다(`his` → `HI-` / `S`). 쪽 첫머리를 앞 인쇄 쪽 글이 끝나는 자리에 맞추기(W40)를
  숫자뿐 아니라 글자까지 넓힌다(1단계, 12-28 사용자 결정 — 홀수·짝수 머리말 따로 세기는 결과 보고 결정).
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import pdfpages

FRONT = "The first page tells how the old mill by the river came to stand empty for many years."
BACK = "million in damages after the long trial ended in the spring of that year."


def _ir(*texts):
    return {"meta": {"language": "en"}, "body": [{"type": "page", "n": "1"}] +
            [{"type": "para", "style": "indented", "text": t} for t in texts]}


def _after_page2(res):
    body = res["body"]
    k = [i for i, n in enumerate(body) if n["type"] == "page"][1]
    return body[k - 1], body[k + 1]


# ---- W41 -----------------------------------------------------------------------------------------

@pytest.mark.rule("R01-091")
@pytest.mark.parametrize("sym", ["— ", "…", "$5 ", "£20 ", "€30 ", "/ ", "* ", "#1 ", "¿", "- "])
def test_w41_paragraph_starting_with_a_symbol_goes_whole_to_the_new_page(sym):
    """새 쪽 첫 단락이 기호로 시작: 기호만 앞 쪽에 남지 않고 단락째 새 쪽 (전: 기호 하나만 든 단락이 앞 쪽에)."""
    second = f"{sym}{BACK}"
    res, alerts = pdfpages.place_pages(_ir(FRONT, second), [f"{FRONT}\n1", f"{second}\n2"])
    before, after = _after_page2(res)
    assert before["text"] == FRONT and after["text"] == second and not after.get("cont")
    ir.validate(res)


@pytest.mark.rule("R01-091")
@pytest.mark.parametrize("sym", ["—", "$", "…", "£"])
def test_w41_symbol_attached_to_the_first_word_moves_with_it_mid_paragraph(sym):
    """단락 가운데서 쪽이 바뀌고 새 쪽이 `—and`·`$5`처럼 시작: 기호는 새 쪽, 낱말 경계라 join=space."""
    text = f"{FRONT} He paid {sym}{BACK}"
    cut = text.index(f"{sym}{BACK}")
    res, _ = pdfpages.place_pages(_ir(text), [f"{text[:cut]}\n1", f"{text[cut:]}\n2"])
    before, after = _after_page2(res)
    assert before["text"].endswith("He paid") and after["text"] == f"{sym}{BACK}"
    assert after["cont"] and after["join"] == "space"


@pytest.mark.rule("R01-091")
def test_w41_hyphen_inside_a_word_stays_on_the_old_page():
    """낱말 안 하이픈(`well-` / `known`)은 앞 쪽에 남고 join=none — 기호 묶음이 빈칸 뒤에서 시작하지 않으므로 전과 같음."""
    text = f"{FRONT} It was a well-known place."
    cut = text.index("known")
    res, _ = pdfpages.place_pages(_ir(text), [f"{text[:cut]}\n1", f"{text[cut:]}\n2"])
    before, after = _after_page2(res)
    assert before["text"].endswith("well-") and after["text"] == "known place." and after["join"] == "none"


@pytest.mark.rule("R01-091")
def test_w41_symbol_ending_the_old_page_stays_there():
    """앞 쪽 끝의 떨어진 기호(`costs —` / `and`)는 앞 쪽에 남는다."""
    text = f"{FRONT} The costs — and the delays — grew every month after that."
    cut = text.index("and the delays")
    res, _ = pdfpages.place_pages(_ir(text), [f"{text[:cut]}\n1", f"{text[cut:]}\n2"])
    before, after = _after_page2(res)
    assert before["text"].endswith("costs —") and after["text"].startswith("and the delays")


# ---- W15 -----------------------------------------------------------------------------------------

@pytest.mark.rule("R01-091")
def test_w15_unstripped_running_head_ending_like_the_page_does_not_pull_the_boundary_back():
    """짝수 쪽 머리말 `… Holmes`가 걷히지 않아도, 앞 쪽 끝 `his`는 온전히 앞 쪽에 (전: `hi` / `s whole …`)."""
    p1 = f"{FRONT} She is always the woman to him and he seldom heard of her under any other name in his"
    p2 = "whole life she eclipses and predominates the whole of her sex in the eyes of all who knew."
    text = f"{p1} {p2}"
    pages = [f"A Scandal in Bohemia\n{p1}\n1", f"The Adventures of Sherlock Holmes\n{p2}\n2"]
    res, _ = pdfpages.place_pages(_ir(text), pages)
    before, after = _after_page2(res)
    assert before["text"].endswith("in his") and after["text"] == p2 and after["join"] == "space"

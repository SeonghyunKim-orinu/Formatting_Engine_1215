"""인쇄 쪽 첫머리의 장면 전환 (12-28 W43).

장면 전환 노드(`* * *`, `⁂`, `o0o`)에는 쪽 글과 대조할 글자가 없어, 인쇄본에서 다음 쪽 첫머리에 있어도 앞 쪽 끝에
붙었다 — 쪽 바뀜 표시가 장면 전환 뒤에 옴(§1.11.3: 쪽 바뀜 표시는 새 인쇄 쪽이 시작하는 곳). 이제 인쇄 쪽 글의
첫 줄이 바로 앞 장면 전환의 기호와 같으면 쪽 경계를 그 앞에 둔다. 기호가 다르거나 없으면(빈 줄 장면 전환) 그대로.
"""
import pytest

from en_braille_formats.structure import pdfpages

A = "The first part of the story ends here after a long and quiet evening."
B = "Morning came and the second part of the story began with a knock."


def _order(symbol, pages):
    body = [{"type": "page", "n": "1"}, {"type": "para", "text": A},
            {"type": "break", "kind": "context", "symbol": symbol}, {"type": "para", "text": B}]
    res, _ = pdfpages.place_pages({"meta": {}, "body": body}, pages)
    return [n["type"] for n in res["body"]]


@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("sym", ["* * *", "⁂", "o0o"])
def test_w43_break_at_print_page_start_goes_after_the_page_change(sym):
    assert _order(sym, [A, f"{sym}\n{B}"]) == ["page", "para", "page", "break", "para"]


@pytest.mark.parametrize("sym", ["* * *", "⁂", "o0o"])
def test_w43_break_at_print_page_end_stays(sym):
    assert _order(sym, [f"{A}\n{sym}", B]) == ["page", "para", "break", "page", "para"]


def test_w43_other_symbol_or_blank_break_stays():
    assert _order("* * *", [A, f"~ ~ ~\n{B}"])[:4] != ["page", "para", "page", "break"]
    assert _order(None, [A, f"* * *\n{B}"]) == ["page", "para", "break", "page", "para"]

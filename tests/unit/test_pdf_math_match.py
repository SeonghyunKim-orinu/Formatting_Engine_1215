"""6차 예외 검증 P (12-17, 사용자 지시: 규정대로): 인쇄 PDF 쪽 경계를 IR 글에서 찾을 때 수식 구간은 LaTeX 소스가
아니라 인쇄된 모양과 견준다 — `\\beta`는 β, `\\frac{a}{b}`는 a b, `\\sin`은 sin. 소스 그대로 견주면 쪽 첫머리가
수식(β = γ …)일 때 엉뚱한 자리를 쪽 경계로 삼거나(알림 없음), 첫 쪽이 맞지 않는다고 잘못 묻는다.
근거: §1.10.1·R01-091(쪽 바뀜 표시는 인쇄본 자리), R01-092(쪽 수·경계 확인).
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import pdfpages

META = {"language": "en", "title": None, "running_head": None}


def place(text, pages):
    data = {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": text}]}
    out, alerts = pdfpages.place_pages(data, pages)
    paras = [n for n in out["body"] if n["type"] == "para"]
    return paras, [a[0] for a in alerts]


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="P 전")
def test_page_starting_with_greek_math_is_found_at_print_place():
    paras, alerts = place(r"Value \(\alpha + \beta = \gamma\) is the sum of things here.",
                          ["Value α +", "β = γ is the sum of things here."])
    assert [p["text"] for p in paras] == [r"Value \(\alpha +", r"\beta = \gamma\) is the sum of things here."]
    assert paras[1]["join"] == "space" and alerts == []
    ir.validate({"meta": META, "body": [{"type": "page", "n": "1"}, paras[0], {"type": "page", "n": "2"}, paras[1]]})


@pytest.mark.rule("R01-092")
@pytest.mark.xfail(strict=True, reason="P 전")
def test_first_page_with_fraction_is_not_reported_as_mismatch():
    _, alerts = place(r"Then \(\frac{a}{b} = c\) ok and more words follow here.",
                      ["Then a b = c ok and", "more words follow here."])
    assert alerts == []


@pytest.mark.rule("R01-091")
@pytest.mark.xfail(strict=True, reason="P 전")
def test_operator_names_are_matched_as_letters():
    paras, alerts = place(r"We have \(\sin x + \cos y = 1\) for every angle in this text.",
                          ["We have sin x +", "cos y = 1 for every angle in this text."])
    assert paras[1]["text"].startswith(r"\cos y") and alerts == []


def test_plain_text_matching_unchanged():
    paras, alerts = place("Alpha beta gamma delta epsilon zeta eta theta words.",
                          ["Alpha beta gamma delta", "epsilon zeta eta theta words."])
    assert paras[1]["text"] == "epsilon zeta eta theta words." and alerts == []

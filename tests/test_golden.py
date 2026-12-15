"""골든 시험 — tests/golden/*.toml 정답과 엔진 출력을 비교한다.

검수 전(verified = false) 정답은 xfail(strict=False)로 돌린다. 통과하면 XPASS로 따로 센다.
"""
import tomllib
from pathlib import Path

import pytest

from en_braille_formats import numbers

GOLDEN = Path(__file__).resolve().parent / "golden"


def _load(path):
    with path.open("rb") as f:
        return tomllib.load(f)


def _params(kind):
    out = []
    for path in sorted(GOLDEN.glob("*.toml")):
        g = _load(path)
        if g["kind"] != kind:
            continue
        verified = g["review"]["verified"]
        for case in g.get("cases", []):
            marks = [pytest.mark.rule(r) for r in case["rules"]]
            if case.get("skip"):
                marks.append(pytest.mark.xfail(reason=case["skip"], strict=False))
            elif not verified:
                marks.append(pytest.mark.xfail(reason="검수 전 정답", strict=False))
            out.append(pytest.param(case, marks=marks, id=f"{path.stem}:{case['id']}"))
    return out


def _numbers_input(case):
    """정답 칸을 numbers.print_label 입력으로 바꾼다 (할 일 1-3에서 정함)."""
    cont = case.get("cont", 0)
    text = case["label"] if case["id"].startswith("1-13") else case["print"]
    if cont and text[:cont] == "a" * cont:
        text = text[cont:]
    if case.get("column", "").startswith("Print"):
        return text, None, cont
    if "-" in text:
        first, last = text.rsplit("-", 1)
        return first, last, cont
    return text, None, cont


@pytest.mark.parametrize("case", _params("numbers"))
def test_golden_numbers(case):
    first, last, cont = _numbers_input(case)
    assert numbers.print_label(first, last, cont=cont) == case["expected"]

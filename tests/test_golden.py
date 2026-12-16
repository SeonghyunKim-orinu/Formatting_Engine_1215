"""골든 시험 — tests/golden/*.toml 정답과 엔진 출력을 비교한다.

검수 전(verified = false) 정답은 xfail(strict=False)로 돌린다. 통과하면 XPASS로 따로 센다.
"""
import tomllib
from pathlib import Path

import pytest

from en_braille_formats.layout import numbers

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


# ---------------------------------------------------------------------------
# layout: "줄 번호 + 줄 내용" 비교 (할 일 1-5b부터)
# ---------------------------------------------------------------------------
import json  # noqa: E402

from en_braille_formats import api  # noqa: E402
from en_braille_formats.common import config
from en_braille_formats.translate import translators

BLANK = "\u2800"


def _layout_files():
    out = []
    for path in sorted(GOLDEN.glob("*.toml")):
        g = _load(path)
        if g["kind"] != "layout":
            continue
        marks = [pytest.mark.rule(r) for r in g["rules"]]
        if not g["review"]["verified"]:
            marks.append(pytest.mark.xfail(reason="검수 전 정답", strict=False))
        out.append(pytest.param(path, marks=marks, id=path.stem))
    return out


def _run(g):
    tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
    opts = g.get("options", {})
    return api.format_ir(json.loads(g["ir"]), tr, overrides=g.get("config"),
                         end_statement=opts.get("end_statement", False))


def _cells(s, rng, width, expected=False):
    """비교할 칸. 결과 줄은 1칸부터의 줄, 정답(expected=True)은 cells 범위 첫 칸부터의 글."""
    if not rng:
        return s.ljust(width, BLANK)
    a, b = (int(x) for x in rng.split("-"))
    if expected:
        return s.ljust(b - a + 1, BLANK)
    return s.ljust(width, BLANK)[a - 1:b]


def _diffs(g, res, want_skipped=False):
    width = config.load(overrides=g.get("config")).cells_per_line
    out = []
    for ln in g["lines"]:
        if bool(ln.get("skip")) != want_skipped:
            continue
        try:
            got = res.pages[ln["page"] - 1][ln["line"] - 1]
        except IndexError:
            got = None
        if got is None or _cells(got, ln.get("cells"), width) != _cells(ln["expected"], ln.get("cells"), width, expected=True):
            out.append(f"쪽 {ln['page']} 줄 {ln['line']}: 기대 {ln['brf']!r} / 결과 "
                       f"{None if got is None else __import__('en_braille_formats.common.brf', fromlist=['x']).to_brf(got)!r}")
    return out


@pytest.mark.parametrize("path", _layout_files())
def test_golden_layout(path):
    g = _load(path)
    res = _run(g)
    assert not res.engine_errors, res.engine_errors
    assert not _diffs(g, res), "\n".join(_diffs(g, res))
    assert res.preserve_ok, res.preserve_problems
    assert not res.lint, res.lint


def _skipped_lines():
    out = []
    for path in sorted(GOLDEN.glob("*.toml")):
        g = _load(path)
        if g["kind"] == "layout" and any(ln.get("skip") for ln in g["lines"]):
            reason = "; ".join(ln["skip"] for ln in g["lines"] if ln.get("skip"))
            out.append(pytest.param(path, marks=pytest.mark.xfail(reason=reason, strict=False), id=path.stem))
    return out


@pytest.mark.parametrize("path", _skipped_lines())
def test_golden_layout_known_differences(path):
    """정답과 엔진이 다르다고 알려진 줄(검수 질문). 검수 답을 받으면 정답 또는 엔진을 고친다."""
    g = _load(path)
    assert not _diffs(g, _run(g), want_skipped=True)

"""골든 시험 — tests/golden/*.toml 정답과 엔진 출력을 비교한다.

작성자 대조 전(verified = false) 정답은 xfail(strict=False)로 돌리고, 통과하면 XPASS로 따로 센다.
다만 tests/golden/passing.txt(통과 목록)에 있는 시험은 대조 전이라도 xfail로 돌리지 않는다 — 한 번
통과한 골든이 깨지면 실패로 잡힌다(회귀 방지, 12-16). 목록 갱신: `python eval/golden_passing.py`.
"""
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

import pytest

from en_braille_formats.layout import numbers

GOLDEN = Path(__file__).resolve().parent / "golden"
PASSING_FILE = GOLDEN / "passing.txt"


def _read_passing(path=PASSING_FILE) -> set[str]:
    """통과 목록: 한 줄에 시험 이름 하나(예: test_golden_layout[example_1_3]), # 뒤는 주석."""
    if not path.exists():
        return set()
    lines = (ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines())
    return {ln for ln in lines if ln}


PASSING = _read_passing()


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
            pid = f"{path.stem}:{case['id']}"
            if f"test_golden_{kind}[{pid}]" in PASSING:
                if not verified:                           # 통과 목록: 반드시 통과, 규칙 집계는 따로
                    marks.append(pytest.mark.unverified)
            elif case.get("skip"):
                marks.append(pytest.mark.xfail(reason=case["skip"], strict=False))
            elif not verified:
                marks.append(pytest.mark.xfail(reason="검수 전 정답", strict=False))
            out.append(pytest.param(case, marks=marks, id=pid))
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

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats import translate as translators

BLANK = "\u2800"


def _layout_files():
    out = []
    for path in sorted(GOLDEN.glob("*.toml")):
        g = _load(path)
        if g["kind"] != "layout":
            continue
        marks = [pytest.mark.rule(r) for r in g["rules"]]
        if not g["review"]["verified"]:
            if f"test_golden_layout[{path.stem}]" in PASSING:
                marks.append(pytest.mark.unverified)     # 통과 목록: 반드시 통과, 규칙 집계는 따로
            else:
                marks.append(pytest.mark.xfail(reason="검수 전 정답", strict=False))
        out.append(pytest.param(path, marks=marks, id=path.stem))
    return out


def _run(g):
    tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
    opts = g.get("options", {})
    return api.run(json.loads(g["ir"]), tr, overrides=g.get("config"),
                         end_statement=opts.get("end_statement", False))


def _cells(s, rng, width, expected=False):
    """비교할 칸. 결과 줄은 1칸부터의 줄, 정답(expected=True)은 cells 범위 첫 칸부터의 글."""
    if not rng:
        return s.ljust(width, BLANK)
    a, b = (int(x) for x in rng.split("-"))
    if expected:
        return s.ljust(b - a + 1, BLANK)
    return s.ljust(width, BLANK)[a - 1:b]


def _text_diff(ln, res, width):
    """skip 줄의 글만 비교: 앞뒤 빈칸을 뺀 글이 그 쪽·줄에 있어야 한다. 앞 빈칸 수(가운데 자리)는 검수 질문."""
    try:
        got = res.pages[ln["page"] - 1][ln["line"] - 1]
    except IndexError:
        got = None
    want = ln["expected"].strip(BLANK)
    if got is not None:
        body = got.lstrip(BLANK)
        rest = body[len(want):]                            # 뒤는 비었거나 빈칸 3칸 이상 뒤 쪽 번호(따로 비교)
        if body.startswith(want) and (not rest.strip(BLANK) or rest.startswith(BLANK * 3)):
            return []
    return [f"쪽 {ln['page']} 줄 {ln['line']}(글만): 기대 {ln['brf'].strip()!r} / 결과 "
            f"{None if got is None else __import__('en_braille_formats.brf', fromlist=['x']).to_brf(got).strip()!r}"]


def _diffs(g, res, want_skipped=False):
    width = config.load(overrides=g.get("config")).cells_per_line
    out = []
    for ln in g["lines"]:
        if ln.get("skip") and ln.get("skip_keep") == "text" and not want_skipped:
            out += _text_diff(ln, res, width)              # 칸 자리는 빼도 글과 줄은 본 비교에 (12-21 점검 S5)
            continue
        if bool(ln.get("skip")) != want_skipped:
            continue
        try:
            got = res.pages[ln["page"] - 1][ln["line"] - 1]
        except IndexError:
            got = None
        if got is None or _cells(got, ln.get("cells"), width) != _cells(ln["expected"], ln.get("cells"), width, expected=True):
            out.append(f"쪽 {ln['page']} 줄 {ln['line']}: 기대 {ln['brf']!r} / 결과 "
                       f"{None if got is None else __import__('en_braille_formats.brf', fromlist=['x']).to_brf(got)!r}")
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


# ---------------------------------------------------------------------------
# 통과 목록 (tests/golden/passing.txt): 대조 전 정답이라도 한 번 통과한 것은 반드시 통과해야 한다.
# xfail(strict=False)만으로는 통과하던 골든이 깨져도 XPASS → XFAIL로 바뀔 뿐 시험이 실패하지 않았다(12-16).
# ---------------------------------------------------------------------------
def _all_params():
    """(시험 이름[id], param) — 통과 목록과 맞춰 보기 위한 전체 골든 시험."""
    out = [(f"test_golden_numbers[{p.id}]", p) for p in _params("numbers")]
    out += [(f"test_golden_layout[{p.id}]", p) for p in _layout_files()]
    out += [(f"test_golden_layout_known_differences[{p.id}]", p) for p in _skipped_lines()]
    return out


def _is_xfail(p):
    return any(m.name == "xfail" for m in p.marks)


def test_passing_list_has_only_existing_goldens():
    """목록에 없는 시험 이름(오타·지운 정답)이 남아 있으면 그 골든은 지켜지지 않는다."""
    names = {n for n, _ in _all_params()}
    assert PASSING, "passing.txt가 비어 있음"
    assert not (PASSING - names), sorted(PASSING - names)


def test_listed_goldens_must_pass():
    """목록에 있는 골든은 xfail로 돌리지 않는다 — 깨지면 시험 실패(회귀)."""
    listed = [n for n, p in _all_params() if n in PASSING and _is_xfail(p)]
    assert not listed, listed


def test_unlisted_unverified_goldens_stay_xfail():
    """목록에 없고 대조 전인 골든은 그대로 xfail (통과하면 XPASS로 따로 셈)."""
    for name, p in _all_params():
        if name not in PASSING and "known_differences" not in name:
            g = _load(GOLDEN / f"{p.id.split(':')[0]}.toml")
            if not g["review"]["verified"]:
                assert _is_xfail(p), name


def test_listed_unverified_goldens_are_counted_apart():
    """통과 목록의 대조 전 골든은 unverified 표시 — 「시험으로 확인된 규칙」에 섞지 않고 따로 센다(conftest)."""
    for name, p in _all_params():
        if name in PASSING:
            g = _load(GOLDEN / f"{p.id.split(':')[0]}.toml")
            assert any(m.name == "unverified" for m in p.marks) == (not g["review"]["verified"]), name


def test_known_differences_are_not_listed():
    """알려진 차이(검수 질문)는 실패가 정상이라 목록에 넣지 않는다."""
    assert not [n for n in PASSING if n.startswith("test_golden_layout_known_differences")]

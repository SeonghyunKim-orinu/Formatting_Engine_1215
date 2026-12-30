"""불변식 상시 시험 — 결과 쪽만 보고 판정한다 (12-22 /fix-page-loss P4, 독립검사_1222를 pytest로).

판정은 `api.run`의 결과 쪽(`res.pages`)과 예외·`engine_errors`만 본다. 엔진 기록(trace·records·preserve·lint)은
읽지 않는다 — 엔진이 자기 기록으로 자기를 검사하면 같은 맹점이 남는다(12-22 독립검사에서 ②③을 이렇게 찾음).
원고는 `tests/invariant_docs.py`(독립검사 gen.py를 옮김, `tools/fuzz_layout.py`와 따로)가 만든다.

불변식:
1. 예외 없음 — engine_errors는 「놓을 글이 없음」 원고만
2. 줄 칸 수 ≤ 그 설정의 칸 수, 쪽 줄 수 ≤ 그 설정의 줄 수 (R01-051·052)
3. 마지막 줄 끝에 점자 쪽 번호 (R01-092·093)
4. IR의 번호 있는 원본 쪽이 결과에 보임 — 1줄 번호·쪽 바뀜 표시·결합 범위 어디든 (R01-095·096·114·119)
   번호 없는 쪽이 뒤따르는 경우(전수 검사 B·②′, 점역 전문가 질문 Q9)는 따로 xfail
5. 블록 낱말 multiset 보존 — 엔진이 만드는 쪽 번호·쪽 바뀜 표시·각주 구분선·종결선·running head·권 끝 문구는 뺌 (R01-002)

기본 실행: 고정 seed 200개 × 설정 24가지(20·24·32·40칸 × 8·12·25줄 × running head 끔·켬).
더 많이: `python -m pytest -m slow tests/test_invariants.py` (seed 2,000개).
"""
from __future__ import annotations

import itertools
import random
import re
from collections import Counter

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats.brf import to_brf, to_unicode

import invariant_docs as gen

B = gen.BLANK
CELLS, LINES, HEADS = (20, 24, 32, 40), (8, 12, 25), (False, True)
CONFIGS = list(itertools.product(CELLS, LINES, HEADS))
SEEDS, SLOW_SEEDS = range(200), range(200, 2200)

NO_TEXT = ("원본 쪽 말고 내용이 없음", "놓을 글이 없음")        # 표·그림·쪽뿐인 원고 (12-15 G8) — 결과가 없는 것이 맞음
TEXT_KINDS = ("para", "heading", "list", "footnote")
_NUM = re.compile("^⠼[⠁⠃⠉⠙⠑⠋⠛⠓⠊⠚]+$")
_ROMAN = set(gen.LETTER[c] for c in "ivx")                    # 본문 글자(a~h)에 없음 → 로마 숫자 쪽 번호
_HEAD = set(gen.LETTER[c] for c in gen.HEAD_LETTERS)
_LETTERS = set(gen.LETTER.values())
_DIGIT_OF = {v: k for k, v in gen.DIGIT.items()}
# 권 끝 문구 낱말 (R01-042 「End of Volume n」, §1.6.5 a — 전사자 주 기호 안). 번호 낱말은 ⠼로 걸러짐
_END_WORDS = {to_unicode(w) for w in ("@.<,5d", "(", ",volume")}


def _ends(res) -> list[str]:
    """줄마다 오른쪽 끝 낱말(쪽 번호 자리). 쪽 바뀜 표시 ⠤는 떼어 냄. 쪽의 마지막 줄은 뺀다 — 거기 끝은 점자 쪽 번호라,
    원본 쪽 2가 사라져도 점자 2쪽 번호 ⠼⠃를 원본 번호로 잘못 셌다(12-29: 무작위 4,728개 중 27곳을 놓침)."""
    return [ln.rstrip(B).split(B)[-1].lstrip("⠤") for p in res.pages for ln in p[:-1] if ln.strip(B)]


def _int(label: str) -> int | None:
    return int("".join(_DIGIT_OF[c] for c in label[1:])) if _NUM.match(label) else None


def _shown(n: str, ends: list[str]) -> bool:
    """원본 쪽 n이 어떤 줄 끝 번호로 보이는가: 그대로, 이어지는 쪽 글자(a·b…) 뒤, 결합 번호(25-27)의 한 끝이나 그 사이."""
    nb = gen.label_braille(n)
    for tok in ends:
        for part in tok.split("⠤"):
            core = part.lstrip("".join(_LETTERS - _ROMAN)) if nb.startswith("⠼") else part
            if core == nb or (not nb.startswith("⠼") and part.endswith(nb) and set(part[:-len(nb)]) <= _LETTERS):
                return True
        parts = tok.split("⠤")
        if n.isdigit() and len(parts) == 2:
            lo, hi = (_int(p.lstrip("".join(_LETTERS - _ROMAN))) for p in parts)
            if lo is not None and hi is not None and lo <= int(n) <= hi:
                return True
        if n in gen.ROMAN and len(parts) == 2:                   # 로마 숫자 결합 번호 (ii-iv에 iii)
            # 가장 긴 로마 숫자로 맞춤 (iii를 i로 읽지 않게), 앞의 이어지는 쪽 글자(a·b…)는 뗌
            ends_ = [max((i for i, r in enumerate(gen.ROMAN) if p.endswith(gen.label_braille(r))
                          and set(p[:-len(r)]) <= _LETTERS - _ROMAN), key=lambda i: len(gen.ROMAN[i]), default=None)
                     for p in parts]
            if None not in ends_ and ends_[0] <= gen.ROMAN.index(n) <= ends_[1]:
                return True
    return False


def _before_unnumbered(body: list[dict], i: int) -> bool:
    """i번째 원본 쪽 뒤, 글이 놓이기 전에 번호 없는 쪽이 오는가 (전수 검사 B·②′ — Q9 답 대기)."""
    for node in body[i + 1:]:
        if node["type"] in TEXT_KINDS:
            return False
        if node["type"] == "page" and node.get("kind") == "unnumbered":
            return True
    return False


def _engine_word(w: str) -> bool:
    """엔진이 만드는 점자: 쪽 번호(⠼·로마 숫자·이어지는 쪽 글자), 쪽 바뀜 표시 ⠤, 구분선·종결선 ⠐⠒, running head, 권 끝 문구."""
    return ("⠼" in w or w.startswith("⠤") or w.startswith("⠐⠒") or bool(set(w) & _ROMAN) or set(w) <= _HEAD
            or w in _END_WORDS)


def check(d: dict, cfg, res) -> list[tuple[str, str]]:
    """결과 쪽만 보고 불변식 위반을 (종류, 설명)으로."""
    probs: list[tuple[str, str]] = []
    C, L = cfg.cells_per_line, cfg.lines_per_page
    for pi, p in enumerate(res.pages, 1):
        if len(p) > L:
            probs.append(("줄 수", f"{pi}쪽 {len(p)}줄 > {L}"))
        probs += [("칸 수", f"{pi}쪽 {li}줄 {len(ln)}칸 > {C}") for li, ln in enumerate(p, 1) if len(ln) > C]
        last = p[-1].rstrip(B).split(B)[-1] if p else ""
        if not _NUM.match(last):
            probs.append(("점자 쪽 번호", f"{pi}쪽 마지막 줄 끝 {to_brf(last)!r}"))
    ends = _ends(res)
    for i, node in enumerate(d["body"]):
        if node["type"] == "page" and node.get("n") and not _shown(node["n"], ends):
            kind = "원본 쪽(B)" if _before_unnumbered(d["body"], i) else "원본 쪽"
            probs.append((kind, f"원본 쪽 {node['n']} 없음"))
    texts = []
    for node in d["body"]:
        if node["type"] in ("para", "heading"):
            texts.append(node["text"])
        elif node["type"] == "footnote":
            texts.append(node["mark"] + node["text"])
        elif node["type"] == "list":
            texts += [it["text"] for it in node["items"]]
    want = Counter(w for t in gen.Tr().translate(texts) for w in t.split(B) if w)
    got = Counter(w for p in res.pages for ln in p for w in ln.split(B) if w and not _engine_word(w))
    if want - got:
        probs.append(("낱말", f"사라진 낱말 {sum((want - got).values())}개 예: {[to_brf(w) for w in list(want - got)[:3]]}"))
    if got - want:
        probs.append(("낱말", f"늘어난 낱말 {sum((got - want).values())}개 예: {[to_brf(w) for w in list(got - want)[:3]]}"))
    return probs


def run(seed: int, cells: int, lines: int, head: bool) -> list[tuple[str, str]]:
    rng = random.Random(seed)
    d = gen.doc(rng, running_head=head)
    cfg = config.load(overrides={"page": {"cells_per_line": cells, "lines_per_page": lines, "running_head": head}})
    try:
        res = api.run(d, gen.Tr(), cfg)
    except Exception as e:                                   # 불변식 1
        return [("예외", f"{type(e).__name__}: {e}"[:120])]
    if res.engine_errors:
        if all(any(k in e for k in NO_TEXT) for e in res.engine_errors) and not any(
                n["type"] in TEXT_KINDS for n in d["body"]):
            return []
        return [("engine_errors", str(res.engine_errors)[:120])]
    return check(d, cfg, res)


def _sweep(seeds, cells, lines, head, keep):
    out = []
    for s in seeds:
        out += [(s, k, m) for k, m in run(s, cells, lines, head) if keep(k)]
    return out


@pytest.mark.rule("R01-051")
@pytest.mark.rule("R01-052")
@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-095")
@pytest.mark.parametrize("cells,lines,head", CONFIGS, ids=lambda v: str(v))
def test_invariants_hold_on_result_pages(cells, lines, head):
    """불변식 1~5 (B 빼고). 위반이 있으면 seed와 설명을 처음 5개까지."""
    bad = _sweep(SEEDS, cells, lines, head, lambda k: k != "원본 쪽(B)")
    assert not bad, bad[:5]


@pytest.mark.rule("R01-119")
@pytest.mark.xfail(strict=True, reason="전수 검사 B·②′ — 번호 표시는 점역 전문가 질문 Q9 답 대기(12-29부터 알림은 냄, 아래 시험)")
def test_print_pages_before_unnumbered_page_are_shown():
    """본문 없는 번호 있는 원본 쪽 뒤에 번호 없는 쪽이 오면 지금은 그 번호가 알림 없이 사라진다(B). 답이 오면 고치고 xfail을 뺌."""
    # 위반 하나면 이 xfail(strict)이 성립하므로 처음 찾은 곳에서 멈춘다 — 위 불변식 시험과 같은 원고를 다시 다 돌지 않음.
    # 고쳐서 위반이 없어지면 전부 돌고 XPASS로 알린다 (12-29 시험 시간)
    bad = next(([(s, k, m)] for c in CONFIGS for s in SEEDS for k, m in run(s, *c) if k == "원본 쪽(B)"), [])
    assert not bad, bad[:5]


@pytest.mark.rule("R01-119")
@pytest.mark.parametrize("cells,lines,head", [(20, 8, False), (32, 12, True), (40, 25, False)], ids=lambda v: str(v))
def test_q9_lost_print_pages_are_asked(cells, lines, head):
    """번호가 사라지는 B 자리(위 xfail)마다 Q9 알림(PAGE_COUNT_MISMATCH)이 있고, 사라지지 않은 쪽에는 그 알림이 없다 (12-29)."""
    silent, wrong = [], []
    cfg = config.load(overrides={"page": {"cells_per_line": cells, "lines_per_page": lines, "running_head": head}})
    for s in SEEDS:
        d = gen.doc(random.Random(s), running_head=head)
        res = api.run(d, gen.Tr(), cfg)
        if res.engine_errors:
            continue
        ends = _ends(res)
        asked = {x for a in res.asks if a.code == "PAGE_COUNT_MISMATCH" and "Q9" in a.message
                 for x in a.where.split()[-1].split("-")}
        lost = {n["n"] for n in d["body"] if n["type"] == "page" and n.get("n") and not _shown(n["n"], ends)}
        silent += [(s, n) for n in lost - asked]
        wrong += [(s, n) for n in asked if _shown(n, ends)]
    assert not silent and not wrong, (silent[:5], wrong[:5])


@pytest.mark.slow
@pytest.mark.parametrize("cells,lines,head", CONFIGS, ids=lambda v: str(v))
def test_invariants_hold_on_more_seeds(cells, lines, head):
    """seed 2,000개 (`-m slow`)."""
    bad = _sweep(SLOW_SEEDS, cells, lines, head, lambda k: k != "원본 쪽(B)")
    assert not bad, bad[:5]

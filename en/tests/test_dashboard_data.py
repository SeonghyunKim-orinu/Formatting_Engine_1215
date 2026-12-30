"""확인 대시보드 데이터(tools/dashboard_data.py) 시험 — 2단계 검증 패널 (12-18).

페이지는 검사를 다시 계산하지 않고 파이썬이 계산한 것을 보이기만 한다. 그래서 여기서 확인한다:
- 골든 칸 대조가 골든 시험(tests/test_golden.py의 _diffs)과 같은 줄을 다르다고 하는지
- 알림·lint 위치 글이 결과 쪽의 (쪽, 줄, 칸)으로 풀리는지
"""
import json
import runpy
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import translate as translators

ROOT = Path(__file__).resolve().parents[1]
DASH = runpy.run_path(str(ROOT / "tools" / "dashboard_data.py"), run_name="dashboard_test")
GOLD = runpy.run_path(str(ROOT / "tests" / "test_golden.py"), run_name="golden_for_dashboard")
GOLDEN_FILES = sorted(p for p in (ROOT / "tests" / "golden").glob("*.toml")
                      if "ir" in tomllib.loads(p.read_text(encoding="utf-8")))


@pytest.mark.parametrize("path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_golden_compare_matches_golden_test(path):
    """대시보드가 다르다고 칠하는 줄 = 골든 시험이 다르다고 하는 줄 (같은 계산, 두 곳 구현 아님)."""
    g = tomllib.loads(path.read_text(encoding="utf-8"))
    res = GOLD["_run"](g)
    rows = DASH["golden_compare"](g, res.pages)
    for skipped in (False, True):
        want = GOLD["_diffs"](g, res, want_skipped=skipped)
        got = [r for r in rows if bool(r["skip"]) == skipped and not r["same"]]
        assert len(got) == len(want), (path.stem, skipped, got, want)
    for r in rows:                              # 다른 줄이면 다른 칸이 있고, 같은 줄이면 없다
        assert bool(r["diff"]) == (not r["same"]) or r["missing"], r


def test_golden_compare_marks_cells():
    """다른 칸만 칠한다: 정답 범위(cells) 안의 칸 번호(1부터)."""
    g = {"config": None, "lines": [
        {"page": 1, "line": 1, "cells": "3-6", "expected": "⠁⠃⠉⠙", "brf": "ABCD"},
        {"page": 1, "line": 2, "expected": "⠁", "brf": "A"},
        {"page": 2, "line": 1, "expected": "⠁", "brf": "A"},
    ]}
    pages = [["⠀⠀⠁⠃⠋⠙", "⠁"]]
    rows = DASH["golden_compare"](g, pages)
    assert rows[0]["diff"] == [5] and not rows[0]["same"]
    assert rows[1]["same"] and rows[1]["diff"] == []
    assert rows[2]["missing"] and not rows[2]["same"]


BIRD = {"meta": {"title": "Bird Count"}, "body": [
    {"type": "page", "n": "12"},
    {"type": "heading", "level": 2, "text": "Winter Birds"},
    {"type": "para", "text": "Every winter, people count."},
    {"type": "table"},
    {"type": "para", "text": "Birds fly."}]}
BIRD_DICT = {"Bird Count": "⠠⠃⠊⠗⠙⠀⠠⠉⠨⠞", "Winter Birds": "⠠⠺⠔⠞⠻⠀⠠⠃⠊⠗⠙⠎",
             "Every winter, people count.": "⠠⠑⠀⠺⠔⠞⠻⠂⠀⠏⠀⠉⠨⠞⠲", "Birds fly.": "⠠⠃⠊⠗⠙⠎⠀⠋⠇⠽⠲"}


def _doc():
    return DASH["build_doc"]("bird", "text", BIRD, translators.DictTranslator(BIRD_DICT), "Dict")


def test_locate_alert_positions():
    """「쪽 p 줄 l」은 그대로, 「블록 n」은 그 블록의 첫 결과 칸, 범위 밖 블록(표)은 다음 블록 자리(대략)."""
    d = _doc()
    res = api.run(BIRD, translators.DictTranslator(BIRD_DICT), trace=True)
    loc = DASH["locate"]
    assert loc("쪽 1 줄 5", res.trace) == {"page": 1, "line": 5}
    first = res.trace.units[1].cells[0]                         # 블록 2 단락의 첫 칸
    assert loc("블록 2", res.trace) == {"page": first[0], "line": first[1], "col": first[2]}
    near = loc("블록 3", res.trace)                              # 표: 놓지 않음 → 다음 블록(4) 자리
    assert near["approx"] and (near["page"], near["line"]) == res.trace.units[2].cells[0][:2]
    assert loc("문서 전체", res.trace) == {}
    table = [a for a in d["checks"]["asks"] if a["code"] == "TABLE_SKIPPED"]
    assert table and table[0]["at"].get("approx")


def test_checks_list_has_items_with_positions():
    """2단계 checks: 검사 결과 항목 모음(종류·글·위치). 골든이 아니면 골든 대조 항목은 없다."""
    d = _doc()
    kinds = {c["kind"] for c in d["checks"]["checks"]}
    assert "asks" in kinds and "golden" not in kinds
    assert all("text" in c and "at" in c for c in d["checks"]["checks"])
    assert json.dumps(d, ensure_ascii=False)                    # JSON으로 넣을 수 있음


def test_lint_block_number_is_heading_order():
    """lint의 「블록 k」는 IR 번호가 아니라 각주를 뺀 블록 순서(check_headings) — 그 블록의 칸으로 푼다."""
    res = api.run(BIRD, translators.DictTranslator(BIRD_DICT), trace=True)
    at = DASH["locate_lint"]("블록 1: cell-5 제목 바로 뒤에 가운데 제목 (R04-029)", res.trace)
    first = res.trace.units[1].cells[0]                         # 각주 뺀 순서 1 = 단락(블록 2)
    assert (at["page"], at["line"]) == first[:2]


# ---------------------------------------------------------------------------
# 골든 = 예시 조각 대조 (12-18 사용자 확인): 골든 IR의 시험 장치(앞 채움·비교하지 않는 단락)를 원고 블록과 가린다
# ---------------------------------------------------------------------------
def _golden(stem):
    path = ROOT / "tests" / "golden" / f"{stem}.toml"
    g = tomllib.loads(path.read_text(encoding="utf-8"))
    tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
    return DASH["build_doc"](stem, "golden", json.loads(g["ir"]), tr, "Dict", overrides=g.get("config"),
                             end_statement=g.get("options", {}).get("end_statement", False),
                             golden={"file": path.name}, golden_src=g)


def test_golden_filler_then_example_in_one_paragraph():
    """Example 1-3·1-4: 앞 채움 x 낱말 뒤에 예시 점자가 같은 단락. 앞 채움 칸은 시험 장치. 예시 점자 묶음 수가
    사전 열쇠 낱말 수와 달라(그 영어는 예시에 없는 열쇠 — golden_review.md:59) 블록 단위, 대응률 0."""
    for stem in ("example_1_3", "example_1_4"):
        d = _golden(stem)
        u = d["units"][0]
        assert u["role"] == "filler+example" and u["mode"] == "block", stem
        assert "사전 열쇠 낱말" in u["reason"]
        assert u["filler_len"] > 0 and u["braille"][:u["filler_len"]].strip("⠭⠀") == ""
        flat = [r for page in d["cells"] for line in page for r in line if r]
        assert "f0" in flat and "u0" in flat                     # 앞 채움 칸과 예시 칸이 갈림
        assert d["coverage"] == 0.0                              # 예시 칸이 낱말로 대응되지 않음(채움 칸은 뺌)
        assert [f["unit"] for f in d["fallback"]] == [0]


def test_golden_coverage_counts_example_blocks_only():
    """4-2: 제목 두 개는 낱말 대응, 「[뒤 본문]」은 대응률에서 뺀다 → 100%."""
    d = _golden("example_4_2")
    assert d["coverage"] == pytest.approx(1.0)
    assert d.get("coverage_note") is None


def test_golden_dictionary_key_only_has_coverage_note():
    """1-3·1-4·1-5: 예시가 모두 사전 열쇠로만 찾는 블록이라 대응률 0은 실패가 아님 → 화면이 「0.0%」 대신 쓸 표시."""
    for stem in ("example_1_3", "example_1_4", "example_1_5"):
        d = _golden(stem)
        assert d["coverage"] == 0.0
        assert d["coverage_note"] == "블록 단위(사전 열쇠)", stem


def test_golden_pure_filler_and_uncompared_blocks():
    """앞 채움만 있는 단락(1-10)과 비교하지 않는 단락(4-2 「[뒤 본문]」)은 시험 장치로 표시, 대응률에서 뺀다."""
    d = _golden("example_1_10")
    assert d["units"][0]["role"] == "filler" and d["units"][0]["mode"] == "filler"
    d = _golden("example_4_2")
    roles = [u["role"] for u in d["units"]]
    assert roles == ["example", "example", "uncompared"]
    assert all(f["unit"] != 2 for f in d["fallback"])


def test_golden_meta_has_note_and_compared_lines():
    """골든 문서 메타: ir_note, 비교하는 칸(쪽·줄·첫 칸·끝 칸)."""
    d = _golden("example_1_4")
    assert "앞 채움" in d["golden"]["ir_note"]
    assert [(r["page"], r["line"], r["start"], r["end"]) for r in d["golden"]["rows"]][-1] == (1, 25, 1, 30)


def test_golden_example_then_trailing_filler():
    """Sample 1-3·1-4: 예시 글 끝에 「[앞 채움]」, 점자 끝에 x 낱말 — 예시 부분은 낱말 대응, 끝 x는 시험 장치."""
    for stem, first in (("sample_1_4", "Text"), ("sample_1_3", "What")):
        d = _golden(stem)
        u = next(u for u in d["units"] if u["role"] == "example+filler")
        assert u["mode"] == "word" and u["words"][0]["t"] == first, stem
        assert u["braille"][u["filler_from"]:].strip("⠭⠀") == ""
        assert all(w["cells"] for w in u["words"])
        flat = [r for page in d["cells"] for line in page for r in line if r]
        assert f"f{u['id']}" in flat
        assert d["coverage"] == pytest.approx(1.0) and not d["fallback"], stem


def test_golden_filler_then_example_words_when_counts_match():
    """Sample 1-2: 앞 채움 뒤 예시 글이 점자 묶음과 낱말 수가 같으면 예시 블록처럼 낱말 대응."""
    d = _golden("sample_1_2")
    u = d["units"][0]
    assert u["role"] == "filler+example" and u["mode"] == "word" and u["words"][0]["t"] == "Others"
    assert d["coverage"] == pytest.approx(1.0)

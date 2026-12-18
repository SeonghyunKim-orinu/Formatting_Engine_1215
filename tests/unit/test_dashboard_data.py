"""확인 대시보드 데이터(scripts/dashboard_data.py) 시험 — 2단계 검증 패널 (12-18).

페이지는 검사를 다시 계산하지 않고 파이썬이 계산한 것을 보이기만 한다. 그래서 여기서 확인한다:
- 골든 칸 대조가 골든 시험(tests/test_golden.py의 _diffs)과 같은 줄을 다르다고 하는지
- 알림·lint 위치 글이 결과 쪽의 (쪽, 줄, 칸)으로 풀리는지
"""
import json
import runpy
import tomllib
from pathlib import Path

import pytest

from en_braille_formats import api
from en_braille_formats.translate import translators

ROOT = Path(__file__).resolve().parents[2]
DASH = runpy.run_path(str(ROOT / "scripts" / "dashboard_data.py"), run_name="dashboard_test")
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
    res = api.format_ir(BIRD, translators.DictTranslator(BIRD_DICT), trace=True)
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
    res = api.format_ir(BIRD, translators.DictTranslator(BIRD_DICT), trace=True)
    at = DASH["locate_lint"]("블록 1: cell-5 제목 바로 뒤에 가운데 제목 (R04-029)", res.trace)
    first = res.trace.units[1].cells[0]                         # 각주 뺀 순서 1 = 단락(블록 2)
    assert (at["page"], at["line"]) == first[:2]

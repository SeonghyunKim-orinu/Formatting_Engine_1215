"""무작위 원고 검사의 작은 판 (12-17 F1) — 커밋 전 훅에서도 돌도록 80개만.

scripts/fuzz_layout.py의 원고·번역기(결과 빈칸 모양, 여러 칸 기호·대문자·하이픈 낱말, 줄보다 긴 낱말)를 그대로 쓴다.
예외·점자 보존 실패·줄 끝 위반(R01-088)·R04-016은 없어야 한다. R04-029·038·빈 본문은 원고 자체의 문제라 세지 않는다.
"""
import random
import runpy
import sys
from pathlib import Path

import pytest

from en_braille_formats import api

FUZZ = runpy.run_path(str(Path(__file__).parents[2] / "scripts" / "fuzz_layout.py"), run_name="fuzz_smoke")
ALLOWED = ("R04-029", "R04-038", "본문이 비어 있습니다")


@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("seed", range(80))
def test_random_manuscript_with_translator_variants(seed):
    rng = random.Random(seed)
    d = FUZZ["doc"](rng)
    cfg = FUZZ["cfg_rh"] if rng.random() < .5 else None
    res = api.format_ir(d, FUZZ["FakeTr"](rng.choice(["plain", "space", "messy"])), cfg)
    problems = [v for v in res.lint + res.preserve_problems + res.engine_errors if not any(a in v for a in ALLOWED)]
    assert problems == [], problems

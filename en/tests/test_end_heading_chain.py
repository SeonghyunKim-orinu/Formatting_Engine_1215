"""문서 끝 「제목 사슬 + 짧은 단락」 (12-28 W53).

마지막 줄이 25줄에서 끝나 권 끝 문구 자리가 없으면 본문 한 줄을 다음 쪽으로 넘긴다(R01-048). 그 위의 제목도 함께
넘기는데(R04-016), 제목 사이에 빈 줄이 있는 사슬(가운데 제목 · 빈 줄 · cell-5 · cell-7)은 빈 줄에서 멈춰
위쪽 제목만 쪽 끝에 남았다(무작위 3,000개 중 66개). 이제 사슬을 통째로 넘긴다.
"""
import random
import runpy
from pathlib import Path

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.layout import paginator

FUZZ = runpy.run_path(str(Path(__file__).parents[1] / "tools" / "fuzz_layout.py"), run_name="w53")


def _doc(seed):
    rng, words = random.Random(seed), FUZZ["words"]
    body = [{"type": "page", "n": "1"}]
    for _ in range(rng.randint(1, 6)):
        body.append({"type": "para", "style": "indented", "text": words(rng, rng.randint(5, 90), 9)})
    for lv in sorted(rng.sample([1, 2, 3], rng.randint(2, 3))):
        body.append({"type": "heading", "level": lv, "text": words(rng, rng.randint(1, 6), 8)})
    body.append({"type": "para", "style": "indented", "text": words(rng, rng.randint(1, 8), 6)})
    return {"meta": {"language": "en", "title": None, "running_head": None}, "body": body}


def _pages(seed, monkeypatch):
    got = {}
    orig = paginator.fill

    def fill(*a, **k):
        got["r"] = orig(*a, **k)
        return got["r"]

    monkeypatch.setattr(paginator, "fill", fill)
    res = api.run(_doc(seed), FUZZ["FakeTr"](), hyphenation=None)
    assert not res.engine_errors and not res.preserve_problems
    return got["r"].pages


def _ends_with_heading(page):
    content = [t for t in page.tags if t and t != "blank"]
    return bool(content) and content[-1].startswith("heading")


@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("seed", [38, 118, 220])
def test_w53_whole_chain_moves_with_the_last_line(seed, monkeypatch):
    pages = _pages(seed, monkeypatch)
    assert not any(_ends_with_heading(p) for p in pages[:-1])
    last = [t for t in pages[-1].tags if t]
    assert last[0].startswith("heading") and last[-1] == "end_statement"


@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("seed", range(0, 400, 7))
def test_w53_no_page_ends_with_a_heading(seed, monkeypatch):
    pages = _pages(seed, monkeypatch)
    assert not any(_ends_with_heading(p) for p in pages[:-1])

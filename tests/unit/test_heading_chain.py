"""12-23 웹 검증 W49: 빈 점자 쪽 한 장보다 긴 제목 사슬 (R04-016).

제목 뒤 같은 점자 쪽에 본문 한 줄 이상(R04-016, 통합본 §4.2.4)을 지키려고 사슬 전체와 본문 첫 줄이 들어갈
자리를 세는데, 사슬이 빈 쪽보다 길면 어느 쪽에서도 맞지 않는다. 고치기 전에는 쪽 첫머리가 아닐 때마다
새 쪽을 열어, 제목 한 줄과 쪽 번호뿐인 점자 쪽이 잇달아 생겼다(실물: GOV.UK 환경청 요금표, 점자 128쪽 중 20쪽).
새 쪽에서도 들어가지 않으면 옮기지 않는다 — `_first_item_fits`(R08-024)와 같은 방식.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.common.brf import BLANK, to_unicode as U


class Tr:
    """원문 낱말(BRF 글자) → 같은 글자의 점자. 낱말 사이 빈칸은 U+2800."""

    def translate(self, texts):
        return [BLANK.join(U(w) for w in t.lower().split()) for t in texts]


CFG = config.load()


def _run(n_headings, level=3, tail=3, lead=1):
    body = [{"type": "page", "n": "1"}]
    body += [{"type": "para", "text": "lead text here"}] * lead
    body += [{"type": "heading", "level": level, "text": f"river {chr(97 + i % 26)}"} for i in range(n_headings)]
    body += [{"type": "para", "text": "body text follows the headings"}] * tail
    return api.format_ir({"meta": {"language": "en"}, "body": body}, Tr(), CFG)


def _filled(page):
    return sum(1 for ln in page if ln.strip(BLANK))


def _first_text_page(res):
    body = U("body")
    return next(i for i, p in enumerate(res.pages) if any(ln.strip(BLANK).startswith(body) for ln in p))


def _heading_pages(res, text):
    word = U(text.split()[1])
    return [i for i, p in enumerate(res.pages) for ln in p if ln.strip(BLANK).split(BLANK)[-1:] == [word]]


@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("n", [13, 20, 30])
def test_w49_long_heading_chain_leaves_no_near_empty_pages(n):
    """사슬이 빈 쪽보다 길어도 제목 한 줄뿐인 쪽이 생기지 않는다(마지막 쪽 빼고)."""
    res = _run(n)
    thin = [i + 1 for i, p in enumerate(res.pages[:-1]) if _filled(p) <= 2]
    assert thin == [], f"제목 한 줄과 쪽 번호뿐인 쪽: {thin}"
    assert res.preserve_ok and not res.engine_errors


@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("n", [13, 20, 30])
def test_w49_last_heading_of_long_chain_stays_with_text(n):
    """사슬 마지막 제목은 본문 첫 줄과 같은 점자 쪽에 놓인다."""
    res = _run(n)
    last = f"river {chr(97 + (n - 1) % 26)}"
    assert _heading_pages(res, last)[-1] == _first_text_page(res)


@pytest.mark.rule("R04-016")
def test_w49_long_chain_uses_few_pages():
    """7칸 제목 30개(60줄 안팎)는 점자 세 쪽 안팎에 들어간다(고치기 전 20쪽)."""
    res = _run(30)
    assert len(res.pages) <= 4


@pytest.mark.rule("R04-016")
def test_short_chain_at_page_end_still_moves_whole():
    """빈 쪽 한 장에 들어가는 사슬은 지금처럼 통째로 다음 쪽으로 옮긴다(회귀 방지)."""
    res = _run(3, lead=20)
    pages = {i for k in range(3) for i in _heading_pages(res, f"river {chr(97 + k)}")}
    assert pages == {_first_text_page(res)}



@pytest.mark.rule("R04-016")
@pytest.mark.parametrize("rh", [False, True])
def test_chain_that_just_fits_fresh_page_moves_whole(rh):
    """새 쪽을 꼭 채우는 사슬(24칸×12줄, 제목 6개)은 지금처럼 통째로 옮긴다(12-23 W49 고칠 때 seed 243 회귀 방지).

    새 쪽 판정은 이 쪽 판정과 같은 식으로 센다(마지막 줄만 점자 쪽 번호 칸을 뺌). 마지막 두 줄을 빼고 세면
    옮겨지던 사슬이 쪽 끝에 남아 R04-016 위반이 된다.
    """
    cfg = config.load(overrides={"page": {"cells_per_line": 24, "lines_per_page": 12, "running_head": rh}})
    body = [{"type": "page", "n": "1"}]
    body += [{"type": "para", "text": "lead text here and more words"}] * 4
    body += [{"type": "heading", "level": 3, "text": f"river {c}"} for c in "abcdef"]
    body += [{"type": "para", "text": "body text follows the headings"}] * 3
    res = api.format_ir({"meta": {"language": "en"}, "body": body}, Tr(), cfg)
    assert not [x for x in res.lint if "R04-016" in x], res.lint
    assert res.preserve_ok and not res.engine_errors

"""2024 개정(BANA Updates to Braille Formats 2016, 2024년 3월 승인)이 엔진 범위에 닿는 곳.

통합본에 [UPDATE-2024 #n]으로 들어 있는 해설 가운데 1·4장(+ 엔진이 쓰는 단순 목록)의 것을 엔진 결과로 확인한다.
정오표(Errata 2024) 13건은 2·3·8·10·11·18·20장이라 엔진 범위·골든 예시에 닿지 않는다(12-17 점검).
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import BLANK, to_unicode

INDICATOR_CELLS = set("⠠⠨⠘⠸⠐⠈")     # 대문자·서체·부호 전환 표시에 쓰는 앞 칸들


class Plain:
    """글자·숫자만 점역하는 번역기. 대문자 표시는 붙이지 않는다(엔진이 표시를 더하는지 보기 위해)."""

    def translate(self, texts):
        return [to_unicode("".join(c for c in t.upper() if c.isalnum() or c == " ")) for t in texts]


class Caps(Plain):
    """running head 글에만 대문자 통과 표시(⠠⠠⠠ … ⠠⠄)를 붙이는 번역기."""

    def translate(self, texts):
        return ["⠠⠠⠠" + b + "⠠⠄" if t == "Run Head" else b for t, b in zip(texts, super().translate(texts))]


def fmt(body, tr=None, rh=False, **kw):
    return api.format_ir({"meta": {"running_head": "Run Head" if rh else None}, "body": body}, tr or Plain(),
                         end_statement=False, overrides={"page": {"running_head": True}} if rh else None, **kw)


I = lambda t="indented para text": {"type": "para", "text": t}                   # noqa: E731
B = lambda t="blocked para text": {"type": "para", "style": "blocked", "text": t}  # noqa: E731
H = lambda lvl, t="Head": {"type": "heading", "level": lvl, "text": t}             # noqa: E731
L = lambda *its: {"type": "list", "items": [{"text": x} for x in its]}             # noqa: E731
ONE_LINE = "w " * 17                                                                # 한 줄짜리 단락


# ---- UPDATE #1·#3·#4: 표시를 끝맺지 않아도 됨 (running head, 원본 쪽 번호, 점자 쪽 번호) ------------------

@pytest.mark.rule("R01-077")
def test_update1_running_head_braille_is_placed_as_translated():
    """running head의 대문자 통과 표시는 번역기 결과 그대로 — 엔진이 끝맺음 표시를 더하거나 빼지 않는다."""
    res = fmt([I(ONE_LINE)] * 30, tr=Caps(), rh=True)
    assert res.engine_errors == [] and res.lint == []
    second = res.pages[1][0].strip(BLANK)
    assert second == "⠠⠠⠠" + Plain().translate(["Run Head"])[0] + "⠠⠄"


@pytest.mark.rule("R01-101")
@pytest.mark.rule("R01-144")
@pytest.mark.parametrize("n", ["12", "xiv", "A-3"])
def test_update3_4_page_numbers_carry_no_indicators(n):
    """엔진이 만드는 원본 쪽 번호(1줄)·점자 쪽 번호(25줄)에는 서체·대문자 통과·부호 전환 표시가 없다 — 끝맺을 것도 없다."""
    res = fmt([{"type": "page", "n": n}, *[I(ONE_LINE)] * 30])
    assert res.engine_errors == []
    for page in res.pages:
        top = page[0].rstrip(BLANK).split(BLANK * 3)[-1]                   # 1줄 오른쪽 끝 원본 쪽 번호
        bottom = page[-1].rstrip(BLANK).split(BLANK)[-1]                   # 25줄 오른쪽 끝 점자 쪽 번호
        assert not set(top) & {"⠨", "⠘", "⠸", "⠐", "⠈"} and "⠠⠠" not in top, top   # ⠠ 한 칸은 문자·숫자 조합의 대문자
        assert not set(bottom) & INDICATOR_CELLS, bottom


# ---- UPDATE #2: 블록 단락 앞 빈 줄, cell-5·cell-7 제목 뒤는 없음 --------------------------------------

@pytest.mark.rule("R01-081")
@pytest.mark.parametrize("level, blank", [(1, True), (2, False), (3, False)], ids=["centered", "cell-5", "cell-7"])
def test_update2_blocked_paragraph_after_heading(level, blank):
    page = fmt([I(), H(level), B(), I()]).pages[0]
    head = next(i for i, ln in enumerate(page) if ln.strip(BLANK) == Plain().translate(["Head"])[0])
    assert (page[head + 1] == "") is blank
    assert page[head + 1 + blank].startswith(Plain().translate(["blocked"])[0])


@pytest.mark.rule("R01-081")
def test_update2_blocked_paragraph_after_text_has_blank():
    page = fmt([I(), B(), I()]).pages[0]
    assert page[1] == "" and page[2].startswith(Plain().translate(["blocked"])[0])


# ---- UPDATE #5: 목록 뒤 빈 줄이 24·25줄에 걸리면 다음 쪽 맨 위 -------------------------------------------

@pytest.mark.rule("R01-158")
@pytest.mark.parametrize("filler, rh, end, blank_line", [(21, False, 23, 0), (22, False, 24, 0), (21, True, 23, 1)],
                         ids=["list-ends-24", "list-ends-25", "running-head"])
def test_update5_blank_after_list_moves_to_next_page(filler, rh, end, blank_line):
    """목록이 24·25줄에서 끝나면 뒤 빈 줄은 다음 쪽 1줄(running head가 있으면 2줄)에 둔다."""
    res = fmt([*[I(ONE_LINE)] * filler, L("aa", "bb"), I("after list")], rh=rh)
    p1, p2 = res.pages[0], res.pages[1]
    assert p1[end].startswith(Plain().translate(["bb"])[0])
    assert p2[blank_line] == "" and p2[blank_line + 1].strip(BLANK).startswith(Plain().translate(["after"])[0])


# ---- UPDATE #11: cell-5 제목 뒤 목록은 빈 줄 없음 ------------------------------------------------------

@pytest.mark.rule("R04-027")
@pytest.mark.parametrize("level", [2, 3], ids=["cell-5", "cell-7"])
def test_update11_no_blank_between_heading_and_list(level):
    page = fmt([I(), H(level), L("aa", "bb"), I()]).pages[0]
    head = next(i for i, ln in enumerate(page) if ln.strip(BLANK) == Plain().translate(["Head"])[0])
    assert page[head + 1] == Plain().translate(["aa"])[0]


# ---- UPDATE #16·#17: 제목 뒤 완전한 목록 항목 하나 (R08-024, 12-17 사용자 결정으로 구현) -------------------

LONG_ITEM = "item " * 30          # 들여쓴 줄 너비에서 5줄이 되는 항목


def _words_on(page, word):
    """쪽 안에서 점자 낱말 word가 나온 수."""
    return sum(ln.split(BLANK).count(word) for ln in page)


@pytest.mark.rule("R08-024")
@pytest.mark.parametrize("level", [1, 2, 3], ids=["centered", "cell-5", "cell-7"])
@pytest.mark.parametrize("filler", [16, 17, 18, 19, 20, 21])
@pytest.mark.xfail(reason="R08-024 구현 전 (다음 커밋에서 표시 제거)", strict=False)
def test_update16_heading_keeps_whole_first_list_item(level, filler):
    """제목 뒤 같은 점자 쪽에 첫 목록 항목 전체가 와야 한다. 자리가 없으면 제목째 다음 쪽으로 (통합본 UPDATE-2024 #16·#17)."""
    res = fmt([*[I(ONE_LINE)] * filler, H(level, "List Head"), L(LONG_ITEM, "bb")])
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    head, item = Plain().translate(["List Head", "item"])
    pi = next(i for i, p in enumerate(res.pages) if any(ln.strip(BLANK) == head for ln in p))
    assert _words_on(res.pages[pi], item) == 30                       # 첫 항목이 제목 쪽에서 끝난다
    assert all(_words_on(p, item) == 0 for p in res.pages[pi + 1:])


@pytest.mark.rule("R08-024")
def test_update16_short_item_unchanged():
    """한 줄 항목은 지금처럼 제목 뒤 한 줄만 있으면 된다 (제목이 쪽 끝 23줄에 와도 됨)."""
    res = fmt([*[I(ONE_LINE)] * 21, H(2, "List Head"), L("aa", "bb")])
    head = Plain().translate(["List Head"])[0]
    p1 = res.pages[0]
    assert any(ln.strip(BLANK) == head for ln in p1)


@pytest.mark.rule("R08-024")
def test_update16_item_longer_than_a_page_falls_back_to_one_line():
    """첫 항목이 한 쪽보다 길면 어디서도 지킬 수 없으므로 한 줄 규칙(R04-016)만 쓴다 — 쪽을 비워 두지 않는다."""
    res = fmt([*[I(ONE_LINE)] * 18, H(2, "List Head"), L("item " * 200, "bb")])
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    head = Plain().translate(["List Head"])[0]
    assert any(ln.strip(BLANK) == head for ln in res.pages[0])

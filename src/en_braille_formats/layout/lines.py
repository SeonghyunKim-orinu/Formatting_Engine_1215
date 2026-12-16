"""줄 만들기 (층 2, 할 일 1-6·2-1·2-2).

쪽 채우기가 줄마다 「시작 칸, 그 줄에 쓸 수 있는 칸 수」를 정해 make_line을 부릅니다.
줄 만들기는 쪽을 알지 못합니다(3차 계획서 4.2). 점역된 점자의 모양은 바꾸지 않습니다(R01-002).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..common.brf import BLANK
from ..translate.translators import Translator


@dataclass(frozen=True)
class Split:
    """나눈 꼴 기록: 원래 낱말 점자와 윗조각(끝 ⠤ 포함)·아랫조각. forced면 강제 분할."""

    original: str
    upper: str
    lower: str
    forced: bool = False


@dataclass(frozen=True)
class Line:
    """한 줄의 결과.

    text: 줄 첫 칸부터의 내용(시작 칸 앞 빈칸 포함), rest: 다음 줄로 넘길 점자 글,
    joiner: 이 줄 끝과 rest 사이에서 빠진 글자(빈칸에서 바꾸면 U+2800, 그 밖은 ""),
    split: 나눈 꼴을 썼으면 그 기록.
    """

    text: str
    rest: str
    joiner: str = ""
    split: Split | None = None


SLASH = "⠸⠌"          # 빗금 (UEB §7.4.1): 뒤에서 줄을 바꿀 수 있음, 하이픈은 붙이지 않음
HYPHEN = "⠤"          # 하이픈 (점 3-6)
DASH_PREFIX = "⠠"     # 줄표 ⠠⠤ 의 앞 칸: 줄표에서는 바꾸지 않음 (피드백 B-5)
# ⠤ 앞이 낱말 첫머리이면(빈칸·여는 따옴표 ⠦·여는 괄호 ⠣·대문자 표시 ⠠) 하이픈이 아니라 com 약자 (12-15 검토 G7)
WORD_START = (BLANK, "⠦", "⠣", DASH_PREFIX)


def _break_points(text: str, cap: int, hyphen_break: bool) -> list[tuple[int, int, str]]:
    """줄을 바꿀 수 있는 자리 (내용 끝, 다음 글 시작, 빠진 글자). 내용 끝 ≤ cap."""
    out = []
    for p in range(1, min(cap, len(text) - 1) + 1):
        if text[p] == BLANK:                                         # R01-088 빈칸
            out.append((p, p + 1, BLANK))
    for p in range(2, min(cap, len(text) - 1) + 1):
        if text[p - 2:p] == SLASH and text[p] != BLANK:              # 빗금 뒤
            out.append((p, p, ""))
        elif (hyphen_break and text[p - 1] == HYPHEN and text[p - 2] not in WORD_START + (HYPHEN,)
              and text[p] not in (BLANK, HYPHEN)):                   # R01-089 하이픈 뒤 (켰을 때만)
            out.append((p, p, ""))
    return out


def make_line(text: str, start_col: int, width: int, *, hyphen_break: bool = False,
              divide: Callable[[str, int], tuple[str, str] | None] | None = None,
              full_width: int | None = None) -> Line:
    """남은 점자 글에서 한 줄을 만든다. start_col은 1부터, width는 그 줄에 쓸 수 있는 칸 수.

    줄은 빈칸·빗금 뒤에서만, hyphen_break가 켜졌을 때만 하이픈 뒤에서 바꾼다(R01-088·089).
    한 줄보다 긴 낱말은 divide(낱말 점자, 쓸 수 있는 칸)로 나눈 꼴을 얻고, 못 얻으면 강제 분할한다(2-2).
    full_width(한 줄 최대 칸 수)를 주면, 이 줄에만 못 들어가는 낱말(쪽 번호 자리 때문 등)은 나누지 않고
    빈 줄(text는 시작 칸 앞 빈칸뿐, rest는 그대로)을 돌려준다 — 다음 줄에 놓는다(R01-088).
    """
    if start_col < 1 or start_col > width:
        raise ValueError(f"시작 칸 {start_col}이 그 줄에 쓸 수 있는 칸 수 {width}를 벗어납니다")
    text = text.lstrip(BLANK)
    pad = BLANK * (start_col - 1)
    cap = width - (start_col - 1)
    if len(text) <= cap:
        return Line(pad + text, "")
    points = _break_points(text, cap, hyphen_break)
    if points:
        end, nxt, joiner = max(points)
        return Line(pad + text[:end], text[nxt:].lstrip(BLANK), joiner)
    first = text.split(BLANK, 1)[0]
    if full_width is not None and len(first) <= full_width - (start_col - 1):
        return Line(pad, text)
    return _long_word(text, pad, cap, divide)


def _long_word(text: str, pad: str, cap: int, divide) -> Line:
    """한 줄보다 긴 낱말 (2차 기획서 4.2). 나눈 꼴이 없으면 강제 분할(FORCED_SPLIT)."""
    end = text.find(BLANK)
    word = text if end < 0 else text[:end]
    tail = "" if end < 0 else text[end:]
    got = divide(word, cap) if divide is not None else None
    if got is not None:
        upper, lower = got
        if len(upper) <= cap and upper.endswith(HYPHEN):
            return Line(pad + upper, lower + tail, "", Split(word, upper, lower))
    upper, lower = word[:cap], word[cap:]
    return Line(pad + upper, lower + tail, "", Split(word, upper, lower, forced=True))


def make_divider(translator: Translator, candidates: dict[str, list[str]]) -> Callable[[str, int], tuple[str, str] | None]:
    """긴 낱말을 나눌 함수를 만든다 (2차 기획서 4.2 ①~④).

    candidates: 원문 낱말 → 음절 목록(나눌 자리 후보). 하이픈 사전(C-7)이 정해지기 전에는 시험 데이터로 준다.
    낱말 점자로 원문 낱말을 찾고, 윗조각이 그 줄에 들어가는 자리부터 뒤에서 앞으로 원문을 나눠
    조각마다 다시 점역한다. 조각이 단독 낱말 축약(한 칸)과 같아지면 그 자리는 버린다.
    translator는 Translator 약속(translate(texts), translators 층 1)을 따르는 객체.
    """
    words = [w for w in candidates if len(candidates[w]) > 1]
    by_braille: dict[str, str] = {}
    for w in words:
        try:
            by_braille[translator.translate([w])[0]] = w
        except KeyError:
            continue

    def divide(word: str, cap: int) -> tuple[str, str] | None:
        src = by_braille.get(word)
        if src is None:
            return None
        syl = candidates[src]
        for k in range(len(syl) - 1, 0, -1):                 # 뒤에서 앞으로
            up_t, low_t = "".join(syl[:k]), "".join(syl[k:])
            try:
                up_b, low_b = translator.translate([up_t, low_t])
            except KeyError:
                continue
            if (len(up_b) == 1 and len(up_t) > 1) or (len(low_b) == 1 and len(low_t) > 1):
                continue                                     # ④ 단독 낱말 축약과 같아짐
            if len(up_b) + 1 <= cap:
                return up_b + HYPHEN, low_b                  # ③ 윗조각 끝 ⠤
        return None

    return divide

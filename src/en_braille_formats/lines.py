"""줄 만들기 (층 2, 할 일 1-6·2-1·2-2).

쪽 채우기가 줄마다 「시작 칸, 그 줄에 쓸 수 있는 칸 수」를 정해 make_line을 부릅니다.
줄 만들기는 쪽을 알지 못합니다(3차 계획서 4.2). 점역된 점자의 모양은 바꾸지 않습니다(R01-002).
"""
from __future__ import annotations

from dataclasses import dataclass

from .brf import BLANK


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


def make_line(text: str, start_col: int, width: int, *, hyphen_break: bool = False,
              divide=None) -> Line:
    """남은 점자 글에서 한 줄을 만든다. start_col은 1부터, width는 그 줄에 쓸 수 있는 칸 수."""
    if start_col < 1 or start_col > width:
        raise ValueError(f"시작 칸 {start_col}이 그 줄에 쓸 수 있는 칸 수 {width}를 벗어납니다")
    text = text.lstrip(BLANK)
    pad = BLANK * (start_col - 1)
    cap = width - (start_col - 1)
    if len(text) <= cap:
        return Line(pad + text, "")
    p = text.rfind(BLANK, 0, cap + 1)          # R01-088: 빈칸에서만 줄을 바꾼다
    if p > 0:
        return Line(pad + text[:p], text[p + 1:].lstrip(BLANK), BLANK)
    raise ValueError("한 줄보다 긴 낱말은 아직 다루지 않습니다 (할 일 2-2)")

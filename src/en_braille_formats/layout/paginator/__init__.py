"""쪽 채우기 (층 3, 할 일 1-8·3-1·3-3~3-6). 2차 기획서 4.5의 순서를 따릅니다.

1. 쪽을 열면 번호부터 정한다(원본 쪽 번호·이어지는 쪽 글자, 점자 쪽 번호).
2. 줄마다 쓸 칸 수를 계산한다(1줄: 원본 쪽 번호 자리, 25줄: 점자 쪽 번호 자리).
3. 블록 앞 빈 줄을 처리한다(설정의 빈 줄 우선순위, 쪽 끝 빈 줄 이월 R01-158).
4. 줄 만들기에 한 줄씩 요청한다.
5. page 블록을 만나면 쪽 바뀜 표시를 넣는다(R01-095~110).
6. 원본 쪽이 끝나기 전에 그 쪽의 각주를 놓는다(R16-012~015).
7. 25줄이 차면 다음 쪽을 연다.  8. 원고 끝에서 권 끝 문구를 놓는다(R01-042~049).

쪽 번호 문자열은 여기서 정하고(numbers), 1줄·25줄에 붙이는 일은 frame이 합니다.

파일 (규칙 영역별, 12-16 paginator.py에서 나눔):

| 파일 | 담은 것 |
|---|---|
| symbols | 엔진이 직접 만드는 점자 (쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구) |
| items | 입력: Block · PageMark · BlankLine, build_blocks |
| records | 출력: Page · Placement · FillResult |
| balance | 긴 가운데 제목 고르게 나누기 (R04-023) |
| state | FillerBase: 상태, 쪽 열기 · 번호 · 칸 수 · 줄 하나 놓기 |
| placing | 가운데 줄 · 보통 블록 줄 (줄 만들기를 부름) |
| blanks | 블록 사이 빈 줄, 빈 줄 문맥 전환 |
| body | 블록 하나 놓기, 제목 붙들기 (R04-016) |
| page_breaks | 쪽 바뀜 표시, 번호 없는 쪽, 빈 원본 쪽 합치기 |
| footnotes | 각주 |
| tables | 표: 칸 표·목록형 (11장, 12-24) |
| ending | 권 끝 문구, 줄 거둬 다시 놓기 (R01-048) |
| filler | 믹스인을 합친 _Filler와 fill() |

바깥에서는 이 패키지 이름으로만 씁니다(예: paginator.fill, paginator.Block).
"""
from __future__ import annotations

from .filler import fill
from .items import BlankLine, Block, Item, PageMark, build_blocks
from .page_breaks import merge_empty_pages
from .records import FillResult, Page, Placement
from .symbols import FOOTNOTE_SEPARATOR, INDICATOR, TERMINATION, end_statement

__all__ = [
    "FOOTNOTE_SEPARATOR", "INDICATOR", "TERMINATION",
    "BlankLine", "Block", "FillResult", "Item", "Page", "PageMark", "Placement",
    "build_blocks", "end_statement", "fill", "merge_empty_pages",
]

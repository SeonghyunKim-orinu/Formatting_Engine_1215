"""[층 4] 점자 보존 검사 (할 일 3-7, 3차 계획서 6.3).

블록별 점자를 모두 이은 것 = 완성된 쪽에서 서식 요소를 걷어 내고 이은 것.
한 칸이라도 다르면 실패입니다. 나눈 꼴은 줄 만들기의 기록(Split)으로 되돌려 비교하고,
각주는 본문과 자리가 다르므로 각주끼리(블록 단위로) 비교합니다.

한계: 쪽의 줄을 찾고 되살리는 데 엔진 자신의 기록(Placement)을 씁니다. 기록까지 틀리면 함께 틀려
잡지 못합니다. 기록 없이 쪽만 보는 독립 확인은 `check.roundtrip`(왕복 검증 ①)입니다(12-22 점검 S7).
"""
from __future__ import annotations

from collections import defaultdict

from ..common.brf import BLANK
from ..layout.lines import rejoin
from ..layout.paginator import Block, Placement


def _rebuild(parts: list[Placement]) -> str:
    """한 블록·단락의 줄 기록을 원래 점자 한 덩어리로 되돌린다. 기록이 맞지 않으면 표시 글자(\x00)를 넣어 비교가 실패하게 한다."""
    if not parts:
        return ""
    got = rejoin([p.content for p in parts], [p.joiner for p in parts], [p.split for p in parts])
    return got if got is not None else "\x00나눈 꼴 기록이 맞지 않음\x00"


def check(blocks: list, pages: list[list[str]], placements: list[Placement]) -> list[str]:
    """잃거나 바뀐 점자의 위치 목록. 비어 있으면 통과."""
    problems: list[str] = []
    for p in placements:
        try:
            line = pages[p.page - 1][p.line]
        except IndexError:
            problems.append(f"쪽 {p.page} 줄 {p.line + 1}: 없는 줄")
            continue
        if not (line[p.col:] if p.col >= 0 else line.lstrip(BLANK)).startswith(p.content):
            problems.append(f"쪽 {p.page} 줄 {p.line + 1}: 쪽에 놓인 점자가 기록과 다름")
    grouped: dict[tuple[int, int], list[Placement]] = defaultdict(list)
    for p in placements:
        grouped[(p.seq, p.part)].append(p)
    for seq, b in enumerate(blocks):
        if not isinstance(b, Block):
            continue
        sources = list(b.pieces) if hasattr(b, "pieces") else [b.braille, *b.footnote_paras]   # 표는 조각들 (12-24)
        for part, src in enumerate(sources):
            src = src.strip(BLANK)
            got = _rebuild(sorted(grouped.get((seq, part), []), key=lambda x: (x.page, x.line)))
            if got != src:
                where = next(((q.page, q.line + 1) for q in grouped.get((seq, part), [])), ("?", "?"))
                problems.append(f"블록 {b.index}(순서 {seq}, 단락 {part}) 쪽 {where[0]} 줄 {where[1]}: "
                                f"점자가 다름 (원래 {len(src)}칸, 쪽에서 {len(got)}칸)")
    return problems

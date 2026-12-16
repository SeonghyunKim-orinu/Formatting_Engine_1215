"""[층 4] 점자 보존 검사 (할 일 3-7, 3차 계획서 6.3).

블록별 점자를 모두 이은 것 = 완성된 쪽에서 서식 요소를 걷어 내고 이은 것.
한 칸이라도 다르면 실패입니다. 나눈 꼴은 줄 만들기의 기록(Split)으로 되돌려 비교하고,
각주는 본문과 자리가 다르므로 각주끼리(블록 단위로) 비교합니다.
"""
from __future__ import annotations

from collections import defaultdict

from ..common.brf import BLANK
from ..layout.paginator import Block, Placement


def _rebuild(parts: list[Placement]) -> str:
    out = ""
    for k, p in enumerate(parts):
        content = p.content
        if k > 0:
            prev = parts[k - 1]
            if prev.split is not None:
                sp = prev.split
                if not (out.endswith(sp.upper) and content.startswith(sp.lower)):
                    return out + "\x00나눈 꼴 기록이 맞지 않음\x00" + content
                out = out[: len(out) - len(sp.upper)] + sp.original
                content = content[len(sp.lower):]
            else:
                out += prev.joiner
        out += content
    return out


def check(blocks: list, pages: list[list[str]], placements: list[Placement]) -> list[str]:
    """잃거나 바뀐 점자의 위치 목록. 비어 있으면 통과."""
    problems: list[str] = []
    for p in placements:
        try:
            line = pages[p.page - 1][p.line]
        except IndexError:
            problems.append(f"쪽 {p.page} 줄 {p.line + 1}: 없는 줄")
            continue
        if not line.lstrip(BLANK).startswith(p.content):
            problems.append(f"쪽 {p.page} 줄 {p.line + 1}: 쪽에 놓인 점자가 기록과 다름")
    grouped: dict[tuple[int, int], list[Placement]] = defaultdict(list)
    for p in placements:
        grouped[(p.seq, p.part)].append(p)
    for seq, b in enumerate(blocks):
        if not isinstance(b, Block):
            continue
        sources = [b.braille, *b.footnote_paras]
        for part, src in enumerate(sources):
            src = src.strip(BLANK)
            got = _rebuild(sorted(grouped.get((seq, part), []), key=lambda x: (x.page, x.line)))
            if got != src:
                where = next(((q.page, q.line + 1) for q in grouped.get((seq, part), [])), ("?", "?"))
                problems.append(f"블록 {b.index}(순서 {seq}, 단락 {part}) 쪽 {where[0]} 줄 {where[1]}: "
                                f"점자가 다름 (원래 {len(src)}칸, 쪽에서 {len(got)}칸)")
    return problems

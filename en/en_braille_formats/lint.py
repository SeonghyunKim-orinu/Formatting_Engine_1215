"""[층 5] 결과 검사 (할 일 3-7, 2차 기획서 5.6 (안)).

칸 수·줄 수·점자 글자·쪽 번호 자리·쪽 바뀜 표시 모양을 검사합니다. 위반 목록이 비면 통과.
"""
from __future__ import annotations

from collections import defaultdict

from .brf import BLANK, SIGN_PREFIX
from .config import Config
from .layout.lines import CONTINUATION, MATH_NOTE, WORD_START
from .layout.numbers import braille_label
from .layout.paginator import Placement

INDICATOR = "⠤"


def check(pages: list[list[str]], cfg: Config, print_labels: list[str] | None = None) -> list[str]:
    """쪽 목록(유니코드 점자 줄)의 위반 목록."""
    out: list[str] = []
    n, c, mb = cfg.lines_per_page, cfg.cells_per_line, cfg.min_blank_before_number
    for pi, page in enumerate(pages, start=1):
        if len(page) > n:
            out.append(f"쪽 {pi}: {len(page)}줄 (최대 {n}줄)")
        for li, line in enumerate(page, start=1):
            if len(line) > c:
                out.append(f"쪽 {pi} 줄 {li}: {len(line)}칸 (최대 {c}칸)")
            bad = [ch for ch in line if not ("\u2800" <= ch <= "\u28ff")]
            if bad:
                out.append(f"쪽 {pi} 줄 {li}: 점자가 아닌 글자 {bad[0]!r}")
            if line.startswith(INDICATOR * 3) and len(line) != c and set(line) != {INDICATOR}:
                out.append(f"쪽 {pi} 줄 {li}: 쪽 바뀜 표시가 줄 끝까지 오지 않음 (R01-096)")
        # 25줄 점자 쪽 번호 (R01-137·143)
        label = braille_label(pi)
        last = page[n - 1] if len(page) >= n else ""
        if not last.endswith(label) or len(last) != c:
            out.append(f"쪽 {pi} 줄 {n}: 점자 쪽 번호 {pi}가 오른쪽 끝에 없음 (R01-137)")
        elif last[: c - len(label)].strip(BLANK) and not last[: c - len(label)].endswith(BLANK * mb):
            out.append(f"쪽 {pi} 줄 {n}: 점자 쪽 번호 앞 빈칸이 {mb}칸보다 적음 (R01-143)")
        # 1줄 원본 쪽 번호 (R01-092~094)
        if print_labels and print_labels[pi - 1]:
            pl, first = print_labels[pi - 1], page[0] if page else ""
            if not first.endswith(pl) or len(first) != c:
                out.append(f"쪽 {pi} 줄 1: 원본 쪽 번호가 오른쪽 끝에 없음 (R01-092)")
            elif first[: c - len(pl)].strip(BLANK) and not first[: c - len(pl)].endswith(BLANK * mb):
                out.append(f"쪽 {pi} 줄 1: 원본 쪽 번호 앞 빈칸이 {mb}칸보다 적음 (R01-094)")
    return out


_NOT_BODY = {"", "blank", "indicator", "separator", "running_head", "title", "end_statement",
             "box_top", "box_bottom", "box_outer_top", "box_outer_bottom"}   # 상자선은 본문 줄이 아님 (7장)
_BOX_TOPS = ("box_top", "box_outer_top")
_BOX_BOTTOMS = ("box_bottom", "box_outer_bottom")


def check_boxes(tags: list[list[str]]) -> list[str]:
    """상자선 검사 (7장, 12-29). tags: 점자 쪽마다 줄 종류.

    - 위 상자선 뒤 같은 점자 쪽에 글 한 줄 이상 (R07-019), 아래 상자선 앞 같은 점자 쪽에 글 한 줄 이상 (R07-021).
      제목 줄도 글 줄로 센다 — 제목 뒤 본문(R07-020)은 check_headings의 R04-016이 본다
    - 위 상자선 바로 뒤·아래 상자선 바로 앞에 빈 줄 없음 (R07-007·008)
    """
    out: list[str] = []
    for pi, page in enumerate(tags, start=1):
        for li, t in enumerate(page):
            if t in _BOX_TOPS:
                if not any(x not in _NOT_BODY for x in page[li + 1:]):
                    out.append(f"쪽 {pi} 줄 {li + 1}: 위 상자선 뒤 같은 쪽에 글이 없음 (R07-019)")
                elif li + 1 < len(page) and page[li + 1] == "blank":
                    out.append(f"쪽 {pi} 줄 {li + 1}: 위 상자선 바로 뒤에 빈 줄 (R07-007)")
            elif t in _BOX_BOTTOMS:
                if not any(x not in _NOT_BODY for x in page[:li]):
                    out.append(f"쪽 {pi} 줄 {li + 1}: 아래 상자선 앞 같은 쪽에 글이 없음 (R07-021)")
                elif li > 0 and page[li - 1] == "blank":
                    out.append(f"쪽 {pi} 줄 {li + 1}: 아래 상자선 바로 앞에 빈 줄 (R07-008)")
    return out


def check_headings(kinds: list[str], tags: list[list[str]]) -> list[str]:
    """제목 검사 (할 일 5-3). kinds: 블록 종류 차례(각주 제외), tags: 점자 쪽마다 줄 종류.

    - cell-5 제목 바로 뒤 가운데 제목 금지 (R04-029), cell-7 제목 바로 뒤 제목 금지 (R04-038)
    - 제목 뒤 같은 점자 쪽에 본문 한 줄 이상 (R04-016, R04-052)
    """
    out: list[str] = []
    for k, (a, b) in enumerate(zip(kinds, kinds[1:]), start=1):
        if a == "heading_cell5" and b == "heading_center":
            out.append(f"블록 {k}: cell-5 제목 바로 뒤에 가운데 제목 (R04-029)")
        if a == "heading_cell7" and b.startswith("heading"):
            out.append(f"블록 {k}: cell-7 제목 바로 뒤에 제목 (R04-038)")
    later_body = False
    for pi in range(len(tags) - 1, -1, -1):
        page = tags[pi]
        heads = [li for li, t in enumerate(page) if t.startswith("heading")]
        if heads:
            after = [t for t in page[heads[-1] + 1:] if t not in _NOT_BODY and not t.startswith("heading")]
            if not after and later_body:
                out.append(f"쪽 {pi + 1} 줄 {heads[-1] + 1}: 제목 뒤 같은 쪽에 본문이 없음 (R04-016)")
        if any(t not in _NOT_BODY and t != "footnote" and not t.startswith("heading") for t in page):
            later_body = True             # 각주 줄은 제목 뒤 본문으로 세지 않음 (원본 쪽 끝에 따로 놓임)
    return out


SLASH = "⠸⠌"


def _hyphen_end_ok(p: Placement, body: str, nxt: Placement) -> bool:
    """줄 끝 ⠤가 맞는 자리인가 (12-21 점검 S1: ⠤로 끝난다는 것만으로 통과시키지 않음).

    기록한 나눈 꼴이면 윗조각으로 끝나고 ⠤ 앞이 여러 칸 기호의 첫 칸이 아님(L1). 기록이 없으면 원문 하이픈 뒤(R01-089)
    — 앞이 낱말 첫머리(com 약자 ⠤)·줄표(⠠⠤)·⠤가 아니고, 다음 줄이 ⠤로 시작하지 않음.
    """
    if not body.endswith(INDICATOR) or len(body) < 2:
        return False
    if p.split is not None:
        up = p.split.upper
        return body.endswith(up) and (len(up) < 2 or up[-2] not in SIGN_PREFIX)
    return body[-2] not in WORD_START + (INDICATOR,) and not nxt.content.lstrip(BLANK).startswith(INDICATOR)


def check_line_ends(placements: list[Placement]) -> list[str]:
    """줄 끝 검사 (R01-088·089, 12-17 L+): 블록 안에서 줄이 바뀐 곳은 빈칸 · 빗금 뒤 · 하이픈 뒤 · 나눈 꼴 ⠤뿐.

    placements는 쪽 채우기의 줄 기록(Placement). 같은 블록·단락의 줄을 차례로 보고 마지막 줄은 보지 않는다.
    """
    out: list[str] = []
    groups: dict[tuple[int, int], list] = defaultdict(list)
    for p in placements:
        groups[(p.seq, p.part)].append(p)
    for parts in groups.values():
        parts = sorted(parts, key=lambda q: (q.page, q.line))
        for p, nxt in zip(parts, parts[1:]):
            body = p.content.rstrip(BLANK)
            # 주소의 줄 이음 ⠐(U1)·수식 칸 경계(M4)는 줄 만들기가 기록한 나눈 꼴일 때만 (12-17)
            recorded = p.split is not None and (body.endswith(CONTINUATION) or p.split.note == MATH_NOTE)
            if p.joiner == BLANK or body.endswith(SLASH) or recorded or _hyphen_end_ok(p, body, nxt):
                continue
            out.append(f"쪽 {p.page} 줄 {p.line + 1}: 낱말 안에서 줄이 바뀜 — 빈칸·빗금·하이픈·나눈 꼴 ⠤ 뒤가 아님 (R01-088)")
    return out

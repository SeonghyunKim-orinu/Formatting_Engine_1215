"""[층 4] 결과 검사 (할 일 3-7, 2차 기획서 5.6 (안)).

칸 수·줄 수·점자 글자·쪽 번호 자리·쪽 바뀜 표시 모양을 검사합니다. 위반 목록이 비면 통과.
"""
from __future__ import annotations

from .brf import BLANK
from .config import Config
from .numbers import braille_label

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

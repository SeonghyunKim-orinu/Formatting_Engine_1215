"""[층 3] 쪽 틀 — 1줄 원본 쪽 번호, 25줄 점자 쪽 번호, running head (할 일 3-2, 2차 기획서 4.6).

쪽 채우기(paginator)가 정한 번호와 줄을 받아 1줄·25줄 오른쪽 끝에 번호를 붙입니다.
같은 층의 paginator를 import하지 않고, 쪽 객체의 속성(number, print_label, lines, tags)만 씁니다.
"""
from __future__ import annotations

from ..common.alerts import Alerts
from ..common.brf import BLANK
from ..common.config import Config
from .numbers import braille_label


def _right(content: str, label: str, cells: int, min_blank: int) -> str:
    """내용 뒤에 번호를 오른쪽 끝에 붙인다. 번호 앞 빈칸 min_blank칸 이상 (R01-094·143)."""
    content = content.rstrip(BLANK)
    pad = cells - len(content) - len(label)
    if content and pad < min_blank:
        raise ValueError(f"번호 앞 빈칸이 모자랍니다: {content!r} + {label!r}")
    return content + BLANK * pad + label


def running_head_line(rh: str, label: str, cfg: Config) -> str | None:
    """running head 줄: 1줄 가운데, 앞과 번호 앞에 빈칸 3칸 이상 (R01-071). 넘치면 None."""
    mb = cfg.min_blank_before_number
    room = cfg.cells_per_line - (len(label) + mb if label else 0)
    if len(rh) > room - mb:
        return None
    pad = max((cfg.cells_per_line - len(rh)) // 2, mb)
    pad = min(pad, room - len(rh))
    return BLANK * pad + rh


def apply(page, cfg: Config, running_head: str | None = None, alerts: Alerts | None = None) -> list[str]:
    """채운 쪽에 쪽 틀을 씌운 줄 목록(lines_per_page줄)을 돌려준다."""
    lines = list(page.lines)
    n, mb, cells = cfg.lines_per_page, cfg.min_blank_before_number, cfg.cells_per_line
    if page.tags[0] == "running_head" and running_head:
        rh = running_head_line(running_head, page.print_label, cfg)
        if rh is None:
            if alerts is not None:
                alerts.add("RUNNING_HEAD_TOO_LONG", f"쪽 {page.number} 줄 1", ("R01-076",),
                           "running head가 한 줄을 넘음")
            rh = ""
        lines[0] = rh
    if page.print_label:
        lines[0] = _right(lines[0], page.print_label, cells, mb)          # R01-092~094
    lines[n - 1] = _right(lines[n - 1], braille_label(page.number), cells, mb)   # R01-137·143
    return [ln.rstrip(BLANK) if ln.strip(BLANK) else "" for ln in lines]

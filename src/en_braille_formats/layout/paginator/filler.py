"""쪽 채우기 입구 — 기능별 믹스인을 합친 Filler와 fill()."""
from __future__ import annotations

from typing import Callable

from ...common.alerts import Alerts
from ...common.config import Config
from .blanks import Blanks
from .body import Body
from .ending import Ending
from .footnotes import Footnotes
from .items import BlankLine, Block, Item, PageMark
from .page_breaks import PageBreaks, merge_empty_pages
from .placing import Placing
from .records import FillResult
from .state import FillerBase
from .tables import Tables


class _Filler(Body, Tables, PageBreaks, Footnotes, Ending, Blanks, Placing, FillerBase):
    """쪽 채우는 일꾼. 상태는 FillerBase, 동작은 기능별 믹스인에 있습니다."""


def fill(items: list[Item], cfg: Config, title: str | None = None, running_head: str | None = None,
         alerts: Alerts | None = None, divide: Callable | None = None,
         end_statement_braille: str | None = None) -> FillResult:
    """블록 목록을 점자 쪽들로 채운다. end_statement_braille이 있으면 끝에 권 끝 문구를 놓는다."""
    alerts = alerts if alerts is not None else Alerts()
    items = merge_empty_pages(items)
    f = _Filler(cfg, title, running_head, alerts, divide)
    f.items = items
    for seq, it in enumerate(items):
        nxt = next((x for x in items[seq + 1:] if not (isinstance(x, Block) and x.kind == "footnote")), None)
        if isinstance(it, PageMark):
            f.page_mark(it, nxt)
        elif isinstance(it, BlankLine):
            f.blank_line()
        else:
            if f.page is None:
                f.open_page()
            f.block(it, seq, nxt)
    if end_statement_braille:
        f.end(end_statement_braille)
    else:
        f.flush_footnotes(nxt_is_page=False)
    if not f.pages:
        f.open_page()
    return FillResult(f.pages, f.placements, items, alerts)

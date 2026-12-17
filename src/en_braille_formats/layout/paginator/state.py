"""쪽 채우기의 상태와 바탕 동작 — 쪽 열기 · 번호 · 줄마다 쓸 칸 수 · 줄 하나 놓기 (2차 기획서 4.5 ①②⑦).

Filler는 이 클래스와 기능별 믹스인(placing · blanks · body · page_breaks · footnotes · ending)을 합친 것입니다.
믹스인은 모두 FillerBase를 이어받아 같은 상태(self.page, self.next …)를 씁니다.
"""
from __future__ import annotations

from typing import Callable

from ...common.alerts import Alerts
from ...common.config import Config
from .. import numbers
from .items import Block, Item, PageMark
from .records import Page, Placement


class FillerBase:
    def __init__(self, cfg: Config, title: str | None, running_head: str | None, alerts: Alerts,
                 divide: Callable | None):
        self.cfg = cfg
        self.N = cfg.lines_per_page
        self.C = cfg.cells_per_line
        self.MB = cfg.min_blank_before_number
        self.title = title
        self.rh = running_head
        self.alerts = alerts
        self.divide = divide
        self.pages: list[Page] = []
        self.placements: list[Placement] = []
        self.page: Page | None = None
        self.next = 0                 # 다음에 쓸 줄 (0부터)
        self.body_lines = 0           # 이 쪽에 놓인 본문 줄 수 (빈 줄 제외)
        self.mark: PageMark | None = None
        self.cont = 0
        self.prev_kind: str | None = None
        self.prev_end_line = -1       # 앞 블록이 끝난 줄
        self.prev_page = -1
        self.footnotes: list[tuple[int, Block]] = []
        self.items: list[Item] = []      # 제목 뒤를 미리 보기 위한 블록 목록 (fill이 넣음)

    def _label(self) -> str:
        m = self.mark
        if m is None or m.kind == "unnumbered" or not m.first:
            return ""
        if m.kind == "combined" and self.cont > 0:
            return numbers.print_label(m.last or m.first, None, self.cont)   # R01-116 실제 쪽만
        if m.kind in ("combined", "facing"):
            return numbers.print_label(m.first, m.last, self.cont)            # R01-120·121
        return numbers.print_label(m.first, None, self.cont)

    def open_page(self, new_print: bool = False) -> None:
        if self.page is not None and not new_print and self.mark is not None:
            self.cont += 1                                     # 이어지는 쪽 R01-111
        if new_print:
            self.cont = 0
        first_body = not self.pages
        self.page = Page(len(self.pages) + 1, self._label(), [""] * self.N, [""] * self.N, first_body)
        self.pages.append(self.page)
        self.next = 0
        self.body_lines = 0
        if first_body and self.title:
            self._centered(self.title, "title")                # R01-064~069 서명 줄
            self._blank()                                      # R01-069 뒤 빈 줄
            self.prev_kind = None
        elif self.rh and not first_body:
            self.page.tags[0] = "running_head"                 # R01-070: 본문 1쪽 빼고 1줄
            self.next = 1

    def relabel(self) -> None:
        """본문이 아직 없는 쪽에서 새 원본 쪽이 시작되면 1줄 번호만 바꾼다(R01-092)."""
        self.cont = 0
        self.page.print_label = self._label()

    def label_too_long(self) -> str:
        """원본 쪽 번호가 1줄 본문 자리를 다 차지할 때의 오류 문구 (12-17 P3, R01-094)."""
        label = self.page.print_label
        return (f"원본 쪽 번호가 너무 깁니다: 점자 {len(label)}칸 + 앞 빈칸 {self.MB}칸이라 쪽 {self.page.number}의 "
                f"1줄({self.C}칸)에 본문을 쓸 자리가 없음 (R01-094) — 원고의 쪽 번호를 확인해야 함")

    def width(self, li: int) -> int:
        """그 줄에 쓸 수 있는 칸 수 (R01-094·137·143)."""
        w = self.C
        if li == 0 and self.page.tags[0] != "running_head" and self.page.print_label:
            w -= len(self.page.print_label) + self.MB
            if w < 1:
                raise ValueError(self.label_too_long())
        if li == self.N - 1:
            w -= len(numbers.braille_label(self.page.number)) + self.MB
        return w

    def room(self) -> int:
        return self.N - self.next

    def top_line(self) -> int:
        return 1 if self.rh and not self.page.first_body else 0

    def at_top(self) -> bool:
        return self.page is None or self.body_lines == 0 and self.next <= self.top_line() + (
            2 if self.page.first_body and self.title else 0)

    def _put(self, text: str, tag: str) -> int:
        if self.page is None or self.next >= self.N:
            self.open_page()
        li = self.next
        self.page.lines[li] = text
        self.page.tags[li] = tag
        self.next += 1
        if tag not in ("blank",):
            self.body_lines += 1
        return li

    def _blank(self) -> None:
        self._put("", "blank")

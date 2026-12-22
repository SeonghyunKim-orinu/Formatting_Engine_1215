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
    """쪽 채우기의 상태(지금 쪽, 다음 줄, 원본 쪽 표시, 앞 블록 종류 등)와 공통 동작. 규칙 영역별 믹스인이 이것을 잇는다."""
    def __init__(self, cfg: Config, title: str | None, running_head: str | None, alerts: Alerts,
                 divide: Callable | None):
        """설정·서명·running head·알림·나누기 함수를 받아 빈 상태로 시작한다."""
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
        self.mark_has_text = False    # 지금 원본 쪽에 글(블록·각주 줄)이 놓였는가 — 본문 없는 원본 쪽 번호를 지키는 데 씀 (12-22 P1)
        self.cont = 0
        self.prev_kind: str | None = None
        self.prev_end_line = -1       # 앞 블록이 끝난 줄
        self.prev_page = -1
        self.footnotes: list[tuple[int, Block]] = []
        self.items: list[Item] = []      # 제목 뒤를 미리 보기 위한 블록 목록 (fill이 넣음)

    def _label(self) -> str:
        """지금 점자 쪽 1줄에 쓸 원본 쪽 번호 문자열(이어지는 쪽 a·b, 결합·마주 보는 쪽 포함). 번호 없는 쪽이면 "" (R01-111·116·120·121)."""
        m = self.mark
        if m is None or m.kind == "unnumbered" or not m.first:
            return ""
        if m.kind == "combined" and self.cont > 0:
            return numbers.print_label(m.last or m.first, None, self.cont)   # R01-116 실제 쪽만
        if m.kind in ("combined", "facing"):
            return numbers.print_label(m.first, m.last, self.cont)            # R01-120·121
        return numbers.print_label(m.first, None, self.cont)

    def open_page(self, new_print: bool = False) -> None:
        """새 점자 쪽을 연다. 같은 원본 쪽이 이어지면 cont += 1(R01-111). 본문 1쪽이면 서명 줄과 빈 줄(R01-064~069), 그 밖에는 running head 자리(R01-070)."""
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
        """이 쪽에 남은 줄 수."""
        return self.N - self.next

    def top_line(self) -> int:
        """본문이 시작하는 줄 (running head가 있으면 1, 없으면 0; 0부터 셈)."""
        return 1 if self.rh and not self.page.first_body else 0

    def at_top(self) -> bool:
        """아직 본문이 놓이지 않은 쪽 첫머리인가 (서명 줄·running head 뒤 포함)."""
        return self.page is None or self.body_lines == 0 and self.next <= self.top_line() + (
            2 if self.page.first_body and self.title else 0)

    def _put(self, text: str, tag: str) -> int:
        """다음 줄에 글과 줄 종류(tag)를 쓴다. 쪽이 차 있으면 새 쪽을 연다. 쓴 줄 번호를 돌려준다."""
        if self.page is None or self.next >= self.N:
            self.open_page()
        li = self.next
        self.page.lines[li] = text
        self.page.tags[li] = tag
        self.next += 1
        if tag not in ("blank",):
            self.body_lines += 1
        if tag not in ("blank", "indicator", "running_head", "title"):
            self.mark_has_text = True
        return li

    def _blank(self) -> None:
        """빈 줄 하나를 쓴다."""
        self._put("", "blank")

    # ---- 다른 믹스인이 채우는 동작 (12-17 모듈 점검) -----------------------------------------------------
    # 믹스인끼리 self로 서로 부르므로, 누가 무엇을 맡는지 여기에 약속으로 적어 둔다. _Filler의 상속 순서에서
    # FillerBase가 맨 뒤라 실제 구현(오른쪽 파일)이 쓰이고, 아래는 빠졌을 때 바로 알리는 자리다.

    def _centered(self, text: str, tag: str, seq: int = -1) -> None:
        """가운데 정렬 줄들을 놓는다 — placing.py (Placing). 서명 줄·가운데 제목·권 끝 문구가 쓴다."""
        raise NotImplementedError("Placing._centered")

    def _lines(self, braille: str, first_col: int, runover: int, seq: int, part: int, tag: str) -> None:
        """왼쪽 정렬 블록을 줄마다 놓는다 — placing.py (Placing). 본문·각주·권 끝 다시 놓기가 쓴다."""
        raise NotImplementedError("Placing._lines")

    def _wants_blank(self, prev: str, kind: str, list_start: bool) -> bool:
        """두 블록 사이에 빈 줄이 필요한가 — blanks.py (Blanks). 쪽 바뀜 표시 앞뒤 빈 줄에도 쓴다."""
        raise NotImplementedError("Blanks._wants_blank")

    def _blank_before(self, kind: str, list_start: bool = False) -> None:
        """블록 앞 빈 줄을 놓는다 — blanks.py (Blanks)."""
        raise NotImplementedError("Blanks._blank_before")

    def flush_footnotes(self, nxt_is_page: bool) -> None:
        """모아 둔 각주를 원본 쪽 끝에 놓는다 — footnotes.py (Footnotes). 쪽 바뀜·권 끝 전에 부른다."""
        raise NotImplementedError("Footnotes.flush_footnotes")

"""줄 놓기 — 가운데 정렬 줄과 보통 블록 줄 (줄 만들기를 부르는 곳, R01-067·071·088, R04-022·023)."""
from __future__ import annotations

from ...common.brf import BLANK
from ..lines import Line, make_line
from .balance import _balance
from .records import Placement
from .state import FillerBase


class Placing(FillerBase):
    def _centered(self, text: str, tag: str, seq: int = -1) -> None:
        """가운데 정렬 줄들. 양옆 빈칸 3칸 이상, 쪽 번호 앞 3칸 이상 (R01-067·071, R04-022).

        제목이 한 줄보다 길면 줄 길이를 고르게 나눈다 (R04-023).
        """
        balanced: list[str] = []
        while text:
            if self.page is None or self.next >= self.N:
                self.open_page()
            li = self.next
            cap = min(self.C - 2 * self.MB, self.width(li) - self.MB)
            if tag.startswith("heading") and not balanced:
                balanced = _balance(text, cap)
            if balanced:
                content = balanced.pop(0)
                rest = text[len(content):]
                ln = Line(content, rest.lstrip(BLANK), BLANK if rest else "", None)
            else:
                ln = make_line(text, 1, cap)
            content = ln.text
            pad = max((self.C - len(content)) // 2, self.MB)
            pad = min(pad, self.width(li) - len(content))
            self._put(BLANK * pad + content, tag)
            if seq >= 0:
                self.placements.append(Placement(self.page.number, li, seq, 0, content, ln.joiner, ln.split))
            text = ln.rest

    def _lines(self, braille: str, first_col: int, runover: int, seq: int, part: int, tag: str) -> None:
        text, first = braille, True
        while True:
            if self.page is None or self.next >= self.N:
                self.open_page()
            li = self.next
            start = first_col if first else runover
            ln: Line = make_line(text, start, self.width(li), **self._line_opts())
            if not ln.text.strip(BLANK):
                self._put("", "blank")   # 이 줄(쪽 번호 자리)에만 못 들어가는 낱말: 다음 줄로 (R01-088)
                continue
            self._put(ln.text, tag)
            if ln.split is not None and ln.split.forced:
                self.alerts.add("FORCED_SPLIT", f"쪽 {self.page.number} 줄 {li + 1}", ("R01-088",),
                                "긴 낱말의 나눈 꼴을 얻지 못해 그 줄에 쓸 수 있는 칸 수에서 자름")
            self.placements.append(Placement(self.page.number, li, seq, part, ln.text.lstrip(BLANK),
                                             ln.joiner, ln.split))
            text, first = ln.rest, False
            if not text:
                break

    def _line_opts(self) -> dict:
        return {"hyphen_break": self.cfg.hyphen_break, "divide": self.divide, "full_width": self.C}

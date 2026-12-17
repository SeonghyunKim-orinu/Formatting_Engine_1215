"""본문 블록 하나 놓기와 제목 붙들기 — 제목 뒤 같은 쪽에 본문 한 줄 이상 (R04-016·017·052)."""
from __future__ import annotations

from ...common.brf import BLANK
from ..lines import make_line
from .balance import _balance
from .items import BlankLine, Block, Item, PageMark
from .state import FillerBase


class Body(FillerBase):
    """본문 블록 하나를 놓는 일 (빈 줄 → 제목 붙들기 → 가운데·왼쪽 줄 놓기)."""
    def block(self, b: Block, seq: int, nxt: Item | None) -> None:
        """블록 하나를 쪽에 놓는다. 각주는 모아 두었다가 원본 쪽 끝에, 제목은 뒤 본문 한 줄과 같은 쪽에 (R04-016), running head 바로 뒤 빈 줄 (R01-072)."""
        fmt = self.cfg.block(b.kind)
        if b.kind == "footnote":
            self.footnotes.append((seq, b))
            return
        self._blank_before(b.kind, b.list_start)
        if b.kind.startswith("heading"):
            self._keep_heading_with_text(seq)
        if self.page is None or self.next >= self.N:
            self.open_page()
        if fmt.blank_before and self.page.tags[0] == "running_head" and self.next == 1:
            self._blank()                # running head 바로 뒤: 빈 줄을 요구하는 서식이면 2줄을 비움 (R01-072, R04-007)
        if fmt.align == "center":
            self._centered(b.braille, b.kind, seq)
        else:
            first = fmt.runover if b.cont else fmt.first
            self._lines(b.braille, first, fmt.runover, seq, 0, b.kind)
        self.prev_kind = b.kind

    def _heading_lines(self, b: Block) -> int:
        """제목 블록이 차지할 줄 수 (보통 줄 칸 수로 셈)."""
        fmt = self.cfg.block(b.kind)
        if fmt.align == "center":
            cap = self.C - 2 * self.MB
            bal = _balance(b.braille, cap)
            if bal:
                return len(bal)
            first = runover = 1
        else:
            cap, first, runover = self.C, fmt.first, fmt.runover
        n, text, col = 0, b.braille, first
        while text:
            text = make_line(text, col, cap).rest
            n, col = n + 1, runover
        return max(n, 1)

    def _keep_heading_with_text(self, seq: int) -> None:
        """제목 뒤 같은 점자 쪽에 본문 한 줄 이상 (R04-016·017·052). 자리가 없으면 다음 쪽으로.

        이어지는 제목들, 그 사이 빈 줄, 문맥 전환 빈 줄, 쪽 바뀜 표시까지 세고, 본문 첫 낱말이
        그 줄(25줄이면 쪽 번호 자리를 뺀 칸)에 실제로 들어가는지 본다. 뒤에 본문이 없으면 옮기지 않는다.
        """
        if self.page is None or self.at_top():
            return
        need, prev = 0, None
        for it in self.items[seq:]:
            if isinstance(it, BlankLine):
                need += 1
                continue
            if isinstance(it, PageMark):
                need += 2                                     # 쪽 바뀜 표시 + 그 앞뒤 빈 줄 하나
                prev = None
                continue
            if it.kind == "footnote":
                continue
            if prev is not None and self.cfg.blank_between(prev, it.kind):
                need += 1
            if it.kind.startswith("heading"):
                need += self._heading_lines(it)
                prev = it.kind
                continue
            fmt = self.cfg.block(it.kind)
            first = fmt.runover if it.cont else fmt.first
            word = it.braille.lstrip(BLANK).split(BLANK, 1)[0]
            land = self.next + need                          # 본문 첫 줄이 올 줄 (0부터)
            fits = land < self.N and (len(word) > self.C - (first - 1)
                                      or self.width(land) - (first - 1) >= len(word))
            if not fits:
                self.open_page()
            return

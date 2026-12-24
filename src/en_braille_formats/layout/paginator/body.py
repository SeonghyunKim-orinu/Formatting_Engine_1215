"""본문 블록 하나 놓기와 제목 붙들기 — 제목 뒤 같은 쪽에 본문 한 줄 이상 (R04-016·017·052)."""
from __future__ import annotations

from ...common.brf import BLANK
from .. import numbers
from ..lines import make_line
from .balance import _balance
from .items import BlankLine, Block, Item, PageMark
from .state import FillerBase
from .tables import TableBlock


class Body(FillerBase):
    """본문 블록 하나를 놓는 일 (빈 줄 → 제목 붙들기 → 가운데·왼쪽 줄 놓기)."""
    def block(self, b: Block, seq: int, nxt: Item | None) -> None:
        """블록 하나를 쪽에 놓는다. 각주는 모아 두었다가 원본 쪽 끝에, 제목은 뒤 본문 한 줄과 같은 쪽에 (R04-016), running head 바로 뒤 빈 줄 (R01-072)."""
        fmt = self.cfg.block(b.kind)
        if b.kind == "footnote":
            self.footnotes.append((seq, b))
            return
        if isinstance(b, TableBlock):
            self.table(b, seq)                   # 표 (tables.py, 12-24)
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
            if fits and it.kind == "list_item" and it.list_start:
                fits = self._first_item_fits(it, land, need, first, fmt.runover)
            if not fits and self._fits_fresh_page(need, len(word), first):
                self.open_page()
            return

    def _fits_fresh_page(self, need: int, word: int, first: int) -> bool:
        """이어지는 제목들과 본문 첫 낱말이 새 점자 쪽에는 들어가는가 (R04-016, 12-23 W49).

        빈 쪽 한 장보다 긴 제목 사슬은 어디서도 R04-016을 지킬 수 없다. 그때 옮기면 제목 하나마다
        제목 한 줄과 쪽 번호뿐인 쪽이 생기므로 옮기지 않고 이어 채운다. 사슬이 줄어 새 쪽에 들어가게 되는
        제목에서 그 뒤를 통째로 옮긴다. `_first_item_fits`(새 쪽에서도 못 지키면 한 줄 규칙만)와 같은 방식.
        세는 법은 이 쪽의 판정과 같다: 새 쪽 본문은 running head가 있으면 1줄 뒤에서 시작하고,
        마지막 줄이면 다음 점자 쪽 번호 칸과 그 앞 빈칸을 뺀다(R01-137·143).
        """
        land = (1 if self.rh else 0) + need
        if land >= self.N:
            return False
        if land < self.N - 1 or word > self.C - (first - 1):
            return True
        return self.C - len(numbers.braille_label(self.page.number + 1)) - self.MB - (first - 1) >= word

    def _first_item_fits(self, it: Block, land: int, need: int, first: int, runover: int) -> bool:
        """제목 뒤 첫 목록 항목이 통째로 이 쪽에 들어가는가 (R08-024, 통합본 UPDATE-2024 #16·#17).

        항목 줄을 줄마다 쓸 칸 수(self.width)로 세어 본다. 새 쪽에서도 다 못 들어가는 긴 항목이면
        어디서도 지킬 수 없으므로 한 줄 규칙(R04-016)만 남긴다(True를 돌려줌).
        """
        n, text, col = 0, it.braille, first
        while text:
            width = self.width(land + n) if land + n < self.N else self.C
            text = make_line(text, col, width).rest
            n, col = n + 1, runover
        if land + n <= self.N:
            return True
        return need + n > self.N - 2          # 새 쪽 첫머리(쪽 번호·running head 줄)에서도 못 들어감

"""원본 쪽 바뀜 — 쪽 바뀜 표시와 앞뒤 빈 줄, 번호 없는 쪽, 빈 원본 쪽 합치기 (R01-095~110·119, RC-082~088)."""
from __future__ import annotations

from ...model import ir
from .. import numbers
from .items import Block, Item, PageMark
from .state import FillerBase
from .symbols import INDICATOR


class PageBreaks(FillerBase):
    """원본 쪽 바뀜 처리 (쪽 바뀜 표시, 앞뒤 빈 줄, 번호 없는 쪽, 다음 점자 쪽으로 넘기기)."""
    def page_mark(self, m: PageMark, nxt: Item | None) -> None:
        """원본 쪽 시작 m을 놓는다: 쪽 첫머리면 1줄 번호만 바꾸고, 아니면 ⠤ 표시 줄(R01-095·096)과 앞뒤 빈 줄(R01-098~100). 표시 + 본문 한 줄 자리가 없으면 다음 점자 쪽에서 시작(R01-102)."""
        self.flush_footnotes(nxt_is_page=True)
        if self._keeps_empty_page(m):
            if self.page is None:
                self.open_page(new_print=True)           # 1줄에 본문 없는 앞 원본 쪽 번호
            self._indicator_at_top(m, nxt)
            return
        if self.page is None:
            self.mark, self.mark_has_text = m, False
            self.cont = 0
            return
        if self.at_top() and self.next < self.N:
            self.mark, self.mark_has_text = m, False
            self.relabel()
            return
        prev_after = self.prev_kind is not None and self.cfg.block(self.prev_kind).blank_after
        if self.prev_kind == "footnote" and isinstance(nxt, Block):     # RC-087
            nf, fn = self.cfg.block(nxt.kind), self.cfg.block("footnote")
            start = nf.runover if nxt.cont else nf.first
            if nf.align != "center" and start in (fn.runover, fn.next_para_runover or fn.runover):
                prev_after = True            # 표시 뒤 본문이 주의 이월 칸과 같은 칸에서 시작하면 표시 앞 빈 줄
        nxt_kind = nxt.kind if isinstance(nxt, Block) else None
        # 이어지는 단락의 뒷부분은 새 서식의 시작이 아니므로 표시 뒤 빈 줄을 요구하지 않음 (R01-097·099, §1.11.3 a·c, 12-21 다시 놓아 보기)
        next_before = nxt_kind is not None and not nxt.cont and self.cfg.block(nxt_kind).blank_before and (
            not self.prev_kind or self._wants_blank(self.prev_kind, nxt_kind, nxt.list_start))  # R08-012·014
        blank_before = prev_after and not next_before         # R01-098~100: 둘 다면 뒤에만
        need = (1 if blank_before else 0) + 1 + (1 if next_before else 0) + 1
        if nxt_kind and nxt_kind.startswith("heading"):
            need += 1 + (1 if self.cfg.block(nxt_kind).blank_after else 0)
        if m.kind == "unnumbered":
            self._unnumbered(m, blank_before, next_before, need)
            return
        if self.room() < need:                               # R01-102: 자리가 없으면 다음 쪽
            placed = False
            if blank_before and self.next <= self.N - 2:     # 23줄 이전에 끝남: 빈 줄은 이 쪽에
                self._blank()
                placed = True
            carried = prev_after and not placed and not next_before   # R01-158 쪽 끝 빈 줄 이월
            self.mark, self.mark_has_text = m, False
            self.open_page(new_print=True)
            if carried:
                self._blank()
            self.prev_kind = None
            return
        if blank_before:
            self._blank()
        self.mark, self.mark_has_text = m, False
        label = numbers.print_label(m.first, m.last if m.kind in ("combined", "facing") else None)
        self._put(INDICATOR * (self.C - len(label)) + label, "indicator")   # R01-095·096
        self.cont = 0                                        # 다음 점자 쪽은 이 원본 쪽의 a
        if next_before:
            self._blank()
        self.prev_kind = None

    def _keeps_empty_page(self, m: PageMark) -> bool:
        """점자 쪽 첫머리(문서 첫머리 포함)에서 앞 원본 쪽에 글이 없고 결합도 못 했는데(번호 체계가 다름 R01-115, 빈 줄
        문맥 전환만 있음 등) 새 번호 있는 원본 쪽이 오는가. 그대로 바꾸면 앞 번호가 알림 없이 사라진다(12-22 독립검사 ②③).

        12-22 사용자 결정: 쪽 가운데와 같게 — 1줄에 앞 번호를 두고 새 쪽은 쪽 바뀜 표시로. 뒤가 번호 없는 쪽이면
        (전수 검사 B·②′, 점역 전문가 질문 Q9) 여기서 다루지 않는다 — 사용자 결정으로 답을 기다림.
        """
        prev = self.mark
        if prev is None or self.mark_has_text or m.kind == "unnumbered" or prev.kind == "unnumbered":
            return False
        if not prev.first or not m.first:
            return False
        return self.page is None or (self.at_top() and self.next < self.N)

    def _indicator_at_top(self, m: PageMark, nxt: Item | None) -> None:
        """점자 쪽 첫머리에서 본문 없는 앞 원본 쪽 번호는 1줄에 두고, 새 원본 쪽은 바로 아래 쪽 바뀜 표시로 (R01-095·096).
        표시 뒤 빈 줄은 쪽 가운데 표시와 같음(R01-099). 빈 줄 문맥 전환은 쪽 첫머리라 놓지 않음(R01-158)."""
        nxt_kind = nxt.kind if isinstance(nxt, Block) else None
        next_before = nxt_kind is not None and not nxt.cont and self.cfg.block(nxt_kind).blank_before
        label = numbers.print_label(m.first, m.last if m.kind in ("combined", "facing") else None)
        line = INDICATOR * (self.C - len(label)) + label
        if len(line) > self.width(self.next):            # 1줄은 앞 원본 쪽 번호 자리 — 표시는 2줄에 (§1.11.4)
            self._blank()
        self._put(line, "indicator")
        self.mark, self.mark_has_text = m, False
        self.cont = 0
        if next_before:
            self._blank()
        self.prev_kind = None

    def _unnumbered(self, m: PageMark, blank_before: bool, next_before: bool, need: int) -> None:
        """번호 없는 원본 쪽: 줄 전체 ⠤ (R01-106~110). 25줄이면 다음 쪽으로. 표시 앞뒤 빈 줄은 번호 있는 표시와 같음
        (R01-097~100, 12-21 왕복 검증)."""
        if blank_before and self.room() >= need:
            self._blank()
        if self.next >= self.N - 1:
            self.mark, self.mark_has_text = m, False
            self.open_page(new_print=True)
            if self.rh and not self.page.first_body:
                pass                                         # R01-110: running head 다음 2줄
            self._put(INDICATOR * self.C, "indicator")
        else:
            self.mark, self.mark_has_text = m, False
            self._put(INDICATOR * self.C, "indicator")
        self.cont = 0
        if next_before:                                      # R01-099: 새 쪽이 앞 빈 줄 서식으로 시작
            self._blank()
        self.prev_kind = None


def _combinable(a: PageMark, b: PageMark) -> bool:
    """본문 없는 원본 쪽 a를 다음 쪽 b와 결합 번호로 합칠 수 있는가 (R01-119, R01-115)."""
    if a.kind == "unnumbered" or b.kind == "unnumbered" or not a.first or not b.first:
        return False
    return ir.numbering_system(a.first) == ir.numbering_system(b.last or b.first) != "mixed"


def merge_empty_pages(items: list[Item]) -> list[Item]:
    """본문 없이 이어지는 원본 쪽 표시를 결합 번호 하나로 합친다 (R01-119, R01-117).

    빈 쪽이나 설명 없는 그림만 있는 쪽(그림은 블록이 되지 않음)은 다음에 글이 나오는 쪽과 결합 번호로 쓴다(§1.11.8 d).
    제목(책 제목·부·단원·장)만 있는 쪽도 그 제목을 뒤따르는 본문과 한 점자 쪽에 합치고 결합 번호로 쓴다(§1.11.8 b,
    Sample 1-3의 4-5) — 제목 블록은 그대로 두고 다음 쪽 표시만 앞 쪽 표시에 합친다.
    번호 체계가 다르거나 번호 없는 쪽이면 합치지 않는다(R01-115).
    """
    out: list[Item] = []
    last_mark = None                                  # out 안의 마지막 쪽 표시 자리
    for it in items:
        if isinstance(it, PageMark):
            prev = out[last_mark] if last_mark is not None else None
            between = out[last_mark + 1:] if last_mark is not None else []
            if (isinstance(prev, PageMark) and _combinable(prev, it)
                    and all(isinstance(b, Block) and b.kind.startswith("heading") for b in between)):
                out[last_mark] = PageMark(prev.first, it.last or it.first, "combined", prev.index)
                continue
            last_mark = len(out)
        out.append(it)
    return out

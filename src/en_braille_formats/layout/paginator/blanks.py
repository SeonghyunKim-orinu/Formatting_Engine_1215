"""블록 사이 빈 줄과 빈 줄 문맥 전환 (설정 우선순위, 쪽 끝 이월 R01-158, 새 목록 R08-011, R01-084)."""
from __future__ import annotations

from .state import FillerBase


class Blanks(FillerBase):
    """블록 사이 빈 줄 정하기 (「없음」 조합 우선, 둘 중 하나라도 요구하면 하나, 쪽 첫머리 이월 — 2차 기획서 4.3, R01-158)."""
    def _wants_blank(self, prev: str, kind: str, list_start: bool) -> bool:
        """두 블록 사이에 빈 줄을 요구하는가. list_item끼리는 「없음」 조합이지만 새 목록이면 둔다(R08-011)."""
        new_list = list_start and prev == "list_item" and kind == "list_item"
        return new_list or self.cfg.blank_between(prev, kind)

    def _blank_before(self, kind: str, list_start: bool = False) -> None:
        """앞 블록과 이 블록 사이 빈 줄 (설정 우선순위 ①②, 쪽 끝 이월 ④ R01-158).

        list_item끼리는 「없음」 조합이지만, 새 목록의 첫 항목이면 앞 목록과 사이에 빈 줄을 둔다(R08-011).
        """
        if self.prev_kind is None or not self._wants_blank(self.prev_kind, kind, list_start):
            return
        carried = self.cfg.block(self.prev_kind).blank_after
        if self.page is None or self.next >= self.N:
            self.open_page()
            if carried:
                self._blank()            # R01-158: 24·25줄에서 끝났으면 다음 쪽 맨 위에
            return
        if carried and self.next >= self.N - 1:
            self.open_page()
            self._blank()                # R01-158 (24줄에서 끝남 → 25줄 대신 다음 쪽 1줄)
            return
        if self.at_top():
            return                       # 쪽 첫머리에는 앞 빈 줄을 두지 않음 (1-7, Sample 1-3)
        self._blank()

    def blank_line(self) -> None:
        """빈 줄로 나타낸 문맥 전환 (R01-084)."""
        if self.page is not None and not self.at_top() and self.next < self.N:
            self._blank()

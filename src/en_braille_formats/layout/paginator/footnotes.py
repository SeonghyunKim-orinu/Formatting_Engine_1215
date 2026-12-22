"""각주 — 원본 쪽 끝에 7칸 구분선과 함께 놓기 (R16-012~015·021, RC-081)."""
from __future__ import annotations

from .state import FillerBase
from .symbols import FOOTNOTE_SEPARATOR


class Footnotes(FillerBase):
    """각주 모으기와 원본 쪽 끝에 구분선 뒤 놓기 (R16-012~015·021·054)."""
    def flush_footnotes(self, nxt_is_page: bool) -> None:
        """원본 쪽 끝에 각주를 놓는다: 7칸 구분선, 1-3, 둘째 단락부터 5-3 (R16-012~015·021)."""
        if not self.footnotes:
            return
        fmt = self.cfg.block("footnote")
        if self.page is None:
            self.open_page()
        # 구분선 앞 빈 줄은 목록 끝처럼 앞 서식이 요구할 때만 (R16-015, RC-081)
        blank = (self.prev_kind is not None and self.cfg.block(self.prev_kind).blank_after
                 and not self.at_top())
        if self.next >= self.N - (2 if blank else 1):        # 구분선은 마지막 줄에 오지 않음 (R16-014)
            self.open_page()
            blank = False
        if blank:
            self._blank()
        if self.next < self.N and len(FOOTNOTE_SEPARATOR) > self.width(self.next):
            # 좁은 지면에서 1줄 원본 쪽 번호 옆에 구분선이 들어가지 않으면 다음 줄에 (번호 앞 빈칸 3칸 R01-094, 12-22 P2)
            self._blank()
            if self.next >= self.N - 1:                      # 구분선은 마지막 줄에 오지 않음 (R16-014)
                self.open_page()
                if len(FOOTNOTE_SEPARATOR) > self.width(self.next):
                    self._blank()
        self._put(FOOTNOTE_SEPARATOR, "separator")
        for seq, b in self.footnotes:
            self._lines(b.braille, fmt.first, fmt.runover, seq, 0, "footnote")
            for k, para in enumerate(b.footnote_paras, start=1):
                self._lines(para, fmt.next_para_first or fmt.first, fmt.next_para_runover or fmt.runover,
                            seq, k, "footnote")
            self.alerts.add("FOOTNOTE_PLACED", f"블록 {b.index}", ("R16-012", "R16-013"),
                            "각주를 원본 쪽 끝에 배치함 (범위 밖 규정을 빌린 처리)")
        self.footnotes = []
        self.prev_kind = "footnote"

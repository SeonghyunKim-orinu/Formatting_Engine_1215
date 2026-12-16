"""권 끝 문구 놓기 — 끝난 줄에 따라 세 갈래, 자리가 없으면 본문 줄을 다음 쪽으로 (R01-042~049, R04-016)."""
from __future__ import annotations

from ...common.brf import BLANK
from .records import Placement
from .state import FillerBase


class Ending(FillerBase):
    def end(self, statement: str) -> None:
        """권 끝 문구 (R01-042~049)."""
        self.flush_footnotes(nxt_is_page=False)
        if self.page is None:
            self.open_page()
        last = self.N - 1
        if self.next < last:                                 # 23줄 이전에 끝남: 빈 줄 하나 뒤 가운데 (R01-043·045)
            if not self.at_top():
                self._blank()
            self._centered(statement, "end_statement")
            return
        if self.next == last:                                # 24줄에서 끝남: 빈 줄 없이 25줄에 (R01-046, RC-049)
            self._centered(statement, "end_statement")
            return
        # 25줄에서 끝남: 같은 줄에 앞뒤 빈칸 3칸씩 (R01-047)
        line = self.page.lines[last]
        if len(line) + self.MB + len(statement) <= self.width(last):
            self.page.lines[last] = line + BLANK * self.MB + statement
            self.page.tags[last] = "end_statement+" + self.page.tags[last]
            return
        # 자리가 없음: 본문 한 줄을 다음 쪽으로 넘겨 함께 둠 (R01-048)
        # 바로 위가 제목(뒤 빈 줄 포함)이면 제목도 함께 넘김 — 제목만 쪽 끝에 남지 않게 (R04-016)
        tags = self.page.tags
        i, heads = last - 1, []
        if i > 0 and tags[i] == "blank" and tags[i - 1].startswith("heading"):
            heads.append(i)
            i -= 1
        while i > 0 and tags[i].startswith("heading"):
            heads.append(i)
            i -= 1
        if not any(tags[h].startswith("heading") for h in heads):
            heads = []
        moved = [self._take_back(k) for k in sorted(heads) + [last]]
        self.open_page()
        k = 0
        while k < len(moved):
            m = moved[k]
            if m is None:
                self._blank()
                k += 1
                continue
            group = [m]                                      # 같은 블록의 이어진 줄은 한 덩어리로 다시 놓음
            while k + len(group) < len(moved) and moved[k + len(group)] is not None \
                    and moved[k + len(group)][0].seq == m[0].seq and moved[k + len(group)][0].part == m[0].part:
                group.append(moved[k + len(group)])
            k += len(group)
            self._replace_lines(group)
        self._blank()
        self._centered(statement, "end_statement")

    def _take_back(self, line: int):
        """이 쪽 line줄을 비우고 (기록, 시작 칸, 줄 종류)를 돌려준다. 빈 줄이면 None."""
        tag, text = self.page.tags[line], self.page.lines[line]
        self.page.lines[line], self.page.tags[line] = "", ""
        for k in range(len(self.placements) - 1, -1, -1):
            p = self.placements[k]
            if p.page == self.page.number and p.line == line:
                self.placements.pop(k)
                return (p, len(text) - len(text.lstrip(BLANK)) + 1, tag)
        return None

    def _replace_lines(self, group: list) -> None:
        """거둔 줄들을 새 쪽에 다시 놓는다. 줄 사이 잇는 빈칸·나눈 꼴 기록을 지킨다 (점자 보존)."""
        text = ""
        for i, (p, _, _) in enumerate(group):
            text += p.content
            if i < len(group) - 1:
                if p.split is not None:
                    text = text[: len(text) - len(p.split.upper)] + p.split.original
                    nxt = group[i + 1][0]
                    group[i + 1] = (Placement(nxt.page, nxt.line, nxt.seq, nxt.part, nxt.content[len(p.split.lower):],
                                              nxt.joiner, nxt.split), group[i + 1][1], group[i + 1][2])
                else:
                    text += p.joiner
        first, start, tag = group[0]
        last = group[-1][0]
        before = len(self.placements)
        if tag.startswith("heading") and self.cfg.block(tag).align == "center":
            self._centered(text, tag, first.seq)
        else:
            runover = self.cfg.block(tag).runover if tag.startswith("heading") else start
            self._lines(text, start, runover, first.seq, first.part, tag)
        if len(self.placements) > before:                    # 덩어리 끝의 잇는 기록은 원래대로
            q = self.placements[-1]
            q.joiner, q.split = last.joiner, last.split

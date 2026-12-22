"""줄 놓기 — 가운데 정렬 줄과 보통 블록 줄 (줄 만들기를 부르는 곳, R01-067·071·088, R04-022·023)."""
from __future__ import annotations

from ...common.brf import BLANK
from ..lines import CONTINUATION, Line, make_line
from .balance import _balance
from .records import Placement
from .state import FillerBase


class Placing(FillerBase):
    """줄 놓기: 가운데 정렬 줄과 왼쪽 정렬 블록 줄 (줄 만들기 make_line을 부르는 곳)."""
    def _centered(self, text: str, tag: str, seq: int = -1) -> None:
        """가운데 정렬 줄들. 양옆 빈칸 3칸 이상, 쪽 번호 앞 3칸 이상 (R01-067·071, R04-022).

        제목이 한 줄보다 길면 줄 길이를 고르게 나눈다 (R04-023). 수식·주소는 make_line의 규칙(여는 지시자를 줄 끝에
        두지 않음 4.8.1, 주소 줄 이음 ⠐ GTM 17.2), 강제로 나눈 곳은 FORCED_SPLIT (12-17 N3).
        """
        balanced: list[str] = []
        cont_address = False
        while text:
            if self.page is None or self.next >= self.N:
                self.open_page()
            li = self.next
            cap = min(self.C - 2 * self.MB, self.width(li) - self.MB)
            if tag.startswith("heading") and (not balanced or len(balanced[0]) > cap):
                # 처음, 또는 다음 점자 쪽으로 넘어가 이 줄(1줄: 이어지는 쪽 번호 자리)이 더 짧으면 남은 제목을 이 줄
                # 칸 수로 다시 고르게 나눈다 — 번호 앞 빈칸 3칸 이상(R01-094), 고른 줄(R04-023). (12-22 /fix-page-loss P2)
                balanced = _balance(text, cap)
            first_word = text.split(BLANK, 1)[0]
            if not balanced and cap < len(first_word) <= self.C - 2 * self.MB:
                # 이 줄(1줄: 원본 쪽 번호 자리)에만 못 들어가는 낱말·종결선은 나누지 않고 다음 줄에 놓는다 — 보통 블록과
                # 같음(R01-088). 종결선은 가운데 새 줄의 한 덩이(§1.5, R01-026). (12-22 /fix-page-loss P3)
                self._blank()
                continue
            if balanced:
                content = balanced.pop(0)
                rest = text[len(content):]
                ln = Line(content, rest.lstrip(BLANK), BLANK if rest else "", None)
            else:
                ln = make_line(text, 1, cap, divide=self.divide, cont_address=cont_address, centered=True)
                self._report_split(ln, li)
                cont_address = ln.split is not None and ln.split.upper.endswith(CONTINUATION)
            content = ln.text
            pad = max((self.C - len(content)) // 2, self.MB)
            pad = min(pad, self.width(li) - len(content))
            self._put(BLANK * pad + content, tag)
            if seq >= 0:
                self.placements.append(Placement(self.page.number, li, seq, 0, content, ln.joiner, ln.split))
            text = ln.rest

    def _lines(self, braille: str, first_col: int, runover: int, seq: int, part: int, tag: str) -> None:
        """왼쪽 정렬 블록의 점자를 줄마다 make_line으로 잘라 놓는다. 첫 줄은 first_col, 이어지는 줄은 runover 칸에서 시작. 나눈 꼴·잇는 빈칸은 Placement에 기록(점자 보존 검사용), 강제 분할이면 FORCED_SPLIT."""
        if not braille.strip(BLANK):
            return   # 빈 점자는 놓을 것이 없다. 번역기 결과는 GuardedTranslator가 먼저 막는다 (12-17 V1)
        text, first, skipped, cont_address = braille, True, 0, False
        while True:
            if self.page is None or self.next >= self.N:
                self.open_page()
            li = self.next
            start = first_col if first else runover
            if li == 0 and start > self.width(li) and self.page.print_label and self.page.tags[0] != "running_head":
                raise ValueError(self.label_too_long())
            ln: Line = make_line(text, start, self.width(li), cont_address=cont_address, **self._line_opts())
            if not ln.text.strip(BLANK):
                # 이 줄(쪽 번호 자리)에만 못 들어가는 낱말: 다음 줄로 (R01-088). 짧은 줄은 쪽마다 1줄·25줄뿐이라
                # 연달아 둘(25줄 → 다음 쪽 1줄)까지만 정상이다. 그보다 많으면 끝나지 않으므로 멈춘다 (12-17 V1)
                skipped += 1
                if skipped > 2:
                    raise ValueError(f"쪽 {self.page.number}: 낱말 {text[:20]!r}을 놓을 줄을 찾지 못함")
                self._put("", "blank")
                continue
            skipped = 0
            self._put(ln.text, tag)
            self._report_split(ln, li)
            self.placements.append(Placement(self.page.number, li, seq, part, ln.text.lstrip(BLANK),
                                             ln.joiner, ln.split))
            text, first = ln.rest, False
            cont_address = ln.split is not None and ln.split.upper.endswith(CONTINUATION)   # 주소의 나머지 (U1)
            if not text:
                break

    def _report_split(self, ln: Line, li: int) -> None:
        """강제 분할이나 수식 안 억지 자리면 FORCED_SPLIT (2-2, 12-17 M4·N3)."""
        if ln.split is not None and ln.split.forced:
            self.alerts.add("FORCED_SPLIT", f"쪽 {self.page.number} 줄 {li + 1}", ("R01-088",),
                            ln.split.note or "긴 낱말의 나눈 꼴을 얻지 못해 강제로 나눔")
        elif ln.note:                                           # 수식 안 다른 빈칸에서 바꿈 (12-17 M4)
            self.alerts.add("FORCED_SPLIT", f"쪽 {self.page.number} 줄 {li + 1}", ("R01-088",), ln.note)

    def _line_opts(self) -> dict:
        """make_line에 넘길 공통 선택: 하이픈 뒤 줄 바꿈 여부(RB-030), 긴 낱말 나누기 함수, 한 줄 최대 칸 수."""
        return {"hyphen_break": self.cfg.hyphen_break, "divide": self.divide, "full_width": self.C}

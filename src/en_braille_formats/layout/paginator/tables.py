"""표 — 칸 표와 목록형 (11장, 12-24 /expand-scope 표 1단계, 사용자 결정).

병합 없는 단순 표만 놓는다. 줄 너비에 칸 표가 들어가면 칸 표(§11.2·11.4·11.5·11.6), 아니면 목록형(§11.16, R11-148·176).
상자 선 없이 앞뒤 빈 줄(R11-009·011), 전사자 주는 설정의 고정 문장을 ⠈⠨⠣ … ⠈⠨⠜로 감싸 7-5(R11-083·186·190).

- layout_table: IR 표 + 칸 점자 → TableBlock (서식을 고르고 줄에 놓을 조각을 만든다, format_ir ②)
- Tables: 쪽 채우기 믹스인 — TableBlock을 쪽에 놓는다

조각(pieces)은 쪽에 놓는 점역 결과 덩어리다(점자 보존 검사의 원래 점자). 칸 표는 칸 하나가 조각 하나, 목록형은
「열 제목: 항목」 줄 하나가 조각 하나다(열 제목과 쌍점은 번역기가 「제목:」을 점역한 것). 안내점·구분선·전사자 주
표시는 엔진이 만드는 점자다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ...common.alerts import Alerts
from ...common.brf import BLANK
from ...common.config import Config
from ...model import ir
from ..lines import Line, make_line
from .items import Block
from .records import Placement
from .state import FillerBase

TN_OPEN, TN_CLOSE = "⠈⠨⠣", "⠈⠨⠜"       # 전사자 주 표시 (UEB §3.27, 12-24 사용자 결정으로 엔진이 넣음)
GUIDE = "⠐"                              # 안내점 (점 5, §11.6.1 f)
SEP_START, SEP = "⠐", "⠒"                # 열 구분선 "3333 (§11.4.2 b, R11-042)
BLANK_ENTRY = GUIDE * 3                  # 목록형의 빈 항목 (R11-185)

NoteTranslate = Callable[[list[str]], list[str]]


@dataclass
class TableBlock(Block):
    """쪽 채우기에 넘기는 표 하나. braille은 첫 조각(제목 붙들기가 첫 낱말을 본다)."""

    fmt: str = "column"                                       # column | listed
    pieces: tuple[str, ...] = ()                              # 점역 결과 조각 (점자 보존 검사의 원래 점자)
    note: int | None = None                                   # 전사자 주 조각 번호
    head: list[list[tuple[int, str, str, Line | None, int]]] = field(default_factory=list)   # 칸 표 열 제목 줄들
    rows: list[list[list[tuple[int, str, str, Line | None, int]]]] = field(default_factory=list)  # 칸 표 행들
    listed: list[list[tuple[int, int, int]]] = field(default_factory=list)   # 목록형 행마다 (조각, 시작 칸, 이월 칸)


def _wrap(text: str, width: int, first: int, runover: int, max_lines: int) -> list[Line] | None:
    """칸 글을 열 너비 안에서 줄로 나눈다. 낱말을 나눠야 하거나 max_lines를 넘으면 None (R11-037·067·073)."""
    out: list[Line] = []
    start = first
    while text:
        if start > width or len(out) >= max_lines:
            return None
        ln = make_line(text, start, width)
        if ln.split is not None or ln.note or not ln.text.strip(BLANK):
            return None
        out.append(ln)
        text, start = ln.rest, runover
    return out


def _cell(units: list[str]) -> str:
    """칸 하나의 점자 (칸 안 단락은 빈칸 하나로 잇는다 — 칸 표에서는 단락이 하나뿐)."""
    return BLANK.join(units)


def _widths(cols: list[list[str]], heads: list[str], cfg: Config) -> list[int] | None:
    """칸 표의 열 너비. 열 너비는 가장 넓은 항목(R11-007), 줄 너비를 넘으면 2줄 이내에서 좁힌다(R11-067). 안 되면 None.

    좁히는 차례(Claude 제안): 가장 넓은 열부터 한 칸씩(같으면 오른쪽 열부터), 그 열의 모든 칸·열 제목이 2줄 안에
    낱말을 나누지 않고 들어가는 동안만.
    """
    t = cfg.table
    run = 1 + t.entry_runover

    def ok(c: int, w: int) -> bool:
        if w < 1:
            return False
        if heads[c] and _wrap(heads[c], w, 1, 1, t.max_lines) is None:
            return False
        return all(not x or _wrap(x, w, 1, run, t.max_lines) is not None for x in cols[c])

    w = [max([len(heads[c]), 1] + [len(x) for x in cols[c]]) for c in range(len(cols))]
    total = lambda: sum(w) + t.column_gap * (len(w) - 1)  # noqa: E731
    if not all(ok(c, w[c]) for c in range(len(w))):
        return None
    while total() > cfg.cells_per_line:
        order = sorted(range(len(w)), key=lambda c: (-w[c], -c))
        for c in order:
            if ok(c, w[c] - 1):
                w[c] -= 1
                break
        else:
            return None
    return w


def layout_table(node: ir.Table, units: list[str], index: int, cfg: Config, note_tr: NoteTranslate | None,
                 alerts: Alerts) -> TableBlock | None:
    """IR 표와 칸 점자(행 차례 칸 안 단락) → TableBlock. 놓을 수 없으면 None과 TABLE_SKIPPED."""
    if note_tr is None:
        alerts.add("TABLE_SKIPPED", f"블록 {index}", (), "표를 놓으려면 전사자 주·열 제목을 점역할 번역기가 필요함")
        return None
    if node.header_rows is not None and node.header_rows > 1:
        alerts.add("TABLE_SKIPPED", f"블록 {index}", ("R11-044",), "열 제목이 여러 행인 표(복합 표)는 아직 놓지 않음")
        return None
    if not node.header_rows:
        alerts.add("TABLE_REFORMATTED", f"블록 {index}", ("R11-037",),
                   "원고에 열 제목 행 표시가 없어 첫 행을 열 제목으로 봄 — 인쇄본과 대조 필요")
    it = iter(units)
    cells = [[[next(it) for _ in ir.cell_paras(c)] for c in row] for row in node.rows]
    heads = [_cell(c) for c in cells[0]]
    body = cells[1:]
    n = len(heads)
    multi = any(len(c) > 1 for row in body for c in row)
    widths = None if multi else _widths([[_cell(row[c]) for row in body] for c in range(n)], heads, cfg)
    if widths is not None:
        return _column(node, cells, widths, index, cfg, note_tr)
    alerts.add("TABLE_REFORMATTED", f"블록 {index}", ("R11-176", "R11-190"),
               "칸 표가 줄 너비에 들어가지 않아 목록형으로 바꿈 (전사자 주를 넣음) — 서식 선택은 사람이 확인(R11-002)")
    return _listed(node, cells, index, cfg, note_tr)


def _note(texts: list[str], note_tr: NoteTranslate) -> str:
    """설정의 전사자 주 문장들을 점역해 전사자 주 표시로 감싼다."""
    return TN_OPEN + BLANK.join(note_tr(texts)) + TN_CLOSE


def _column(node: ir.Table, cells: list[list[list[str]]], widths: list[int], index: int, cfg: Config,
            note_tr: NoteTranslate) -> TableBlock:
    """칸 표 (§11.2·11.4·11.5·11.6). 열 시작 = 앞 열 끝 + 2칸(R11-006), 열 제목은 아래로 맞춰 같은 줄에서 끝나고
    (R11-041) 이월도 열 왼쪽(R11-040), 칸 글 이월은 열보다 2칸 오른쪽(R11-068), 모든 칸은 행 제목이 끝나는 줄에서 시작
    (R11-057·070). 빈 칸은 열 너비 전체 안내점(R11-082)과 전사자 주(R11-083)."""
    t = cfg.table
    starts = [0]
    for w in widths[:-1]:
        starts.append(starts[-1] + w + t.column_gap)
    pieces: list[str] = []
    note = None
    if any(not c for row in cells[1:] for c in row):
        note = 0
        pieces.append(_note([t.column_blank_note], note_tr))

    def put(units: list[str], c: int, first: int, runover: int, max_lines: int):
        """칸 하나 → 줄마다 (절대 시작 칸, 내용, 잇는 글자, 줄, 조각). 빈 칸이면 안내점 한 줄(조각 없음)."""
        if not units:
            return [(starts[c], GUIDE * widths[c], "", None, -1)]
        k = len(pieces)
        pieces.append(_cell(units))
        lines = _wrap(pieces[k], widths[c], first, runover, max_lines) or []
        return [(starts[c] + len(ln.text) - len(ln.text.lstrip(BLANK)), ln.text.lstrip(BLANK), ln.joiner, ln, k)
                for ln in lines]

    heads = [put(c, k, 1, 1, t.max_lines) if c else [] for k, c in enumerate(cells[0])]
    h = max(len(x) for x in heads)
    head = [[] for _ in range(h)]
    for col in heads:
        for j, seg in enumerate(col):
            head[h - len(col) + j].append(seg)                 # 아래로 맞춤 (R11-041)
    sep = [(starts[c], SEP_START + SEP * (widths[c] - 1), "", None, -1)
           for c, x in enumerate(cells[0]) if x]                # 구분선, 제목 없는 열은 없음 (R11-042·043)
    if sep:
        head.append(sep)
    rows = []
    for row in cells[1:]:
        lead = put(row[0], 0, 1, 1 + t.entry_runover, t.max_lines)
        e0 = len(lead) - 1
        lines: list[list] = [[] for _ in range(len(lead))]
        for j, seg in enumerate(lead):
            lines[j].append(seg)
        for c in range(1, len(row)):
            for j, seg in enumerate(put(row[c], c, 1, 1 + t.entry_runover, t.max_lines)):
                while len(lines) <= e0 + j:
                    lines.append([])
                lines[e0 + j].append(seg)
        rows.append(lines)
    first = pieces[1 if note is not None else 0] if len(pieces) > (1 if note is not None else 0) else ""
    return TableBlock("table", first, index, fmt="column", pieces=tuple(pieces), note=note, head=head, rows=rows)


def _listed(node: ir.Table, cells: list[list[list[str]]], index: int, cfg: Config,
            note_tr: NoteTranslate) -> TableBlock:
    """목록형 (§11.16): 첫 열 제목: 행 제목은 cell-5 제목(R11-182), 항목 하나인 열은 「제목: 항목」 1-3(R11-183),
    여럿이면 제목 1-5·항목 3-5(R11-184), 빈 항목은 안내점 셋(R11-185). 열 제목마다 쌍점(R11-181) — 「제목:」을 점역."""
    t = cfg.table
    heads = [" ".join(ir.cell_paras(c)) for c in node.rows[0]]
    labels = note_tr([h + ":" for h in heads if h])
    label = {}
    for c, h in enumerate(heads):
        if h:
            label[c] = labels[len(label)]
    blank = any(not c for row in cells[1:] for c in row)
    pieces = [_note([t.listed_note] + ([t.listed_blank_note] if blank else []), note_tr)]
    c5 = cfg.block("heading_cell5")

    def with_label(c: int, text: str) -> str:
        return label[c] + BLANK + text if c in label else text

    listed = []
    for row in cells[1:]:
        out = []
        pieces.append(with_label(0, _cell(row[0]) if row[0] else BLANK_ENTRY))
        out.append((len(pieces) - 1, c5.first, c5.runover))
        for c in range(1, len(row)):
            if len(row[c]) <= 1:
                pieces.append(with_label(c, row[c][0] if row[c] else BLANK_ENTRY))
                out.append((len(pieces) - 1, 1, 3))
            else:
                if c in label:
                    pieces.append(label[c])
                    out.append((len(pieces) - 1, 1, 5))
                for u in row[c]:
                    pieces.append(u)
                    out.append((len(pieces) - 1, 3, 5))
        listed.append(out)
    return TableBlock("table", pieces[1], index, fmt="listed", pieces=tuple(pieces), note=0, listed=listed)


class Tables(FillerBase):
    """표 놓기 (R11-009·018·019·049·050·061·188·189)."""

    def table(self, b: TableBlock, seq: int) -> None:
        """표 하나를 놓는다: 앞 빈 줄, 전사자 주(7-5)와 빈 줄, 칸 표나 목록형. 한 쪽에 들어가면 쪽을 넘기지 않는다(R11-018)."""
        t = self.cfg.table
        pieces = [(b.pieces[b.note], t.note_first, t.note_runover)] if b.note is not None else []
        if b.fmt == "column":
            total = self._count(pieces) + (1 if pieces else 0) + len(b.head) + sum(len(r) for r in b.rows)
        else:
            total = self._count(pieces) + sum(self._count(self._row_pieces(b, r)) + 1 for r in b.listed)
        fresh = self.N - (1 if self.rh else 0) - 1               # 새 쪽에 쓸 줄 (마지막 줄은 쪽 번호로 짧아 빼고 셈)
        if not self.at_top() and total + 1 > self.room() and total <= fresh:
            self.open_page()                                       # 표는 가능하면 한 점자 쪽에 (R11-018)
        else:
            self._blank_before("table")
        if self.page is None or self.next >= self.N:
            self.open_page()
        if b.note is not None:
            self._lines(b.pieces[b.note], t.note_first, t.note_runover, seq, b.note, "table")
            self._blank()
        if b.fmt == "column":
            self._column_table(b, seq)
        else:
            self._listed_table(b, seq)
        self.prev_kind = "table"

    def _count(self, pieces: list[tuple[str, int, int]]) -> int:
        """조각들을 한 줄 최대 칸 수로 놓았을 때의 줄 수 (쪽 넘김 판정용 어림)."""
        n = 0
        for braille, first, runover in pieces:
            col = first
            while braille:
                braille = make_line(braille, col, self.C, divide=self.divide).rest
                n, col = n + 1, runover
        return n

    def _fits_here(self, pieces: list[tuple[str, int, int]], at: int) -> bool:
        """조각들이 이 쪽 at 줄부터 그 줄에 쓸 수 있는 칸 수로 다 들어가는가 (1줄·마지막 줄 번호 자리 포함)."""
        li = at
        for braille, first, runover in pieces:
            col = first
            while braille:
                if li >= self.N or col > self.width(li):
                    return False
                ln = make_line(braille, col, self.width(li), divide=self.divide)
                if not ln.text.strip(BLANK):
                    return False
                braille, li, col = ln.rest, li + 1, runover
        return True

    @staticmethod
    def _row_pieces(b: TableBlock, row: list[tuple[int, int, int]]) -> list[tuple[str, int, int]]:
        return [(b.pieces[k], first, runover) for k, first, runover in row]

    # ---- 칸 표 ----
    def _fits(self, lines: list[list], at: int) -> bool:
        """줄 묶음이 이 쪽 at 줄부터 그 줄에 쓸 수 있는 칸 수 안에 들어가는가 (1줄·마지막 줄의 쪽 번호 자리)."""
        for k, segs in enumerate(lines):
            li = at + k
            if li >= self.N:
                return False
            end = max((col + len(text) for col, text, *_ in segs), default=0)
            if end > self.width(li):
                return False
        return True

    def _put_segs(self, segs: list, seq: int, record: bool) -> None:
        """한 줄에 칸 조각들을 놓는다. record면 점자 보존 검사용 기록(줄 안 칸 위치 col 포함)."""
        line = ""
        for col, text, *_ in sorted(segs, key=lambda s: s[0]):
            line += BLANK * (col - len(line)) + text
        li = self._put(line, "table")
        if record:
            for col, text, joiner, ln, k in segs:
                if k >= 0:
                    self.placements.append(Placement(self.page.number, li, seq, k, text, joiner,
                                                     ln.split if ln else None, col))

    def _place_group(self, lines: list[list], seq: int, record: bool) -> None:
        """줄 묶음을 놓는다. 1줄(원본 쪽 번호 자리)에만 안 들어가면 한 줄 비우고(R01-094)."""
        if self.page is None or self.next >= self.N:
            self.open_page()
        if self.next == 0 and not self._fits(lines, 0) and self._fits(lines, 1):
            self._blank()
        for segs in lines:
            self._put_segs(segs, seq, record)

    def _new_table_page(self, b: TableBlock, seq: int) -> None:
        """이어지는 쪽: running head 뒤 빈 줄(R11-050), 열 제목과 구분선 반복(R11-049)."""
        self.open_page()
        if self.page.tags[0] == "running_head":
            self._blank()
        self._place_group(b.head, seq, record=False)

    def _column_table(self, b: TableBlock, seq: int) -> None:
        """칸 표: 열 제목·구분선, 행마다 — 행은 쪽 사이에서 나누지 않고 새 행 앞에서 쪽을 넘긴다(R11-019·061)."""
        if not self.at_top() and not self._fits(b.head + (b.rows[0] if b.rows else []), self.next):
            self.open_page()
        self._place_group(b.head, seq, record=True)
        for row in b.rows:
            if not self._fits(row, self.next):
                self._new_table_page(b, seq)
            if self._fits(row, self.next):
                for segs in row:
                    self._put_segs(segs, seq, record=True)
                continue
            for segs in row:                     # 새 쪽에도 안 들어가는 행: 줄마다 놓음 (드묾)
                if not self._fits([segs], self.next):
                    self._new_table_page(b, seq)
                self._put_segs(segs, seq, record=True)

    # ---- 목록형 ----
    def _listed_table(self, b: TableBlock, seq: int) -> None:
        """목록형: 행마다 앞 빈 줄(R11-189), 한 행은 가능하면 한 점자 쪽에(R11-188)."""
        fresh = self.N - (1 if self.rh else 0) - 1
        for k, row in enumerate(b.listed):
            pieces = self._row_pieces(b, row)
            gap = 1 if k and not self.at_top() else 0
            if not self.at_top() and not self._fits_here(pieces, self.next + gap) and self._count(pieces) <= fresh:
                self.open_page()
            elif gap:
                self._blank()
            for part, first, runover in row:
                self._lines(b.pieces[part], first, runover, seq, part, "table")

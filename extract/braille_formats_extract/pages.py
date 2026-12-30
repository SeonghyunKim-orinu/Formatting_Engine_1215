"""원본 쪽 경계 — 한글 문서(HWPX·HWP)가 마지막 저장 때 남긴 줄 배치로 원본 쪽이 바뀌는 문단과 쪽 번호를 찾는다.

변경선은 원본 쪽이 바뀌는 자리에 원본 쪽 번호와 함께 적는다 (2장 2절 2. 3) (1)·(5)). 한글은 문단마다 줄 배치
(줄의 세로 위치: 쪽 본문 위에서 잰 거리)를 저장한다. 세로 위치가 앞 줄보다 작아지면 새 단이나 새 쪽이다.
구역 시작·쪽 나누기는 문단 속성으로 안다. 다단 구역은 단 수만큼 단이 바뀌어야 새 쪽이다.

표는 여러 쪽에 걸쳐도 표를 담은 줄 하나만 남는다. 행 높이로 표가 넘긴 쪽 수를 셈하고, 표 다음 문단의 세로 위치로
그 셈을 확인한다. 확인되지 않거나 줄 배치가 없는 문단이 있으면 그 뒤 쪽 번호를 알 수 없으므로 문서 전체에 변경선을
두지 않는다 — 틀린 번호는 없는 것보다 나쁘다. 문서 끝 표는 확인할 문단이 없어, 셈이 빗나갈 여지가 없을 때만 쓰고
(_tail) 아니면 그 쪽만 두지 않고 사유를 남긴다 — 뒤에 번호를 매길 쪽이 없어 앞 번호는 그대로 맞다.

파서는 구역 최상위 문단마다 Para 를 만들어 marks 에 넘기고, 받은 번호를 그 문단 항목 앞에 ("page", item(n)) 으로
낸다. 마지막 구역 목록이 문단 수보다 길면 끝 칸은 마지막 문단과 그 개체 뒤, 곧 문서 끝에 둔다.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from .common import tally

# 표 끝 셈과 다음 문단 세로 위치의 허용 차 — 쪽 본문 높이에 대한 비율.
# 지침 밖 판단: 행 높이 합에는 줄 간격·각주 자리가 빠져 있어 조금 어긋난다. 한 쪽이 어긋나면 본문 높이만큼 차이 난다
TOL = 0.1


@dataclass
class Table:
    """본문 흐름에서 자리를 차지하는 표 (글자처럼 취급한 표는 줄 배치에 이미 들어 있어 빼고 넘긴다)."""
    rows: list                  # [(행 높이, 제목 행, 칸 안에서 넘긴 쪽 수, 마지막 쪽에 놓인 칸 글 높이)]
    whole: bool = False         # 쪽 경계에서 나누지 않음
    repeat: bool = False        # 나뉜 쪽마다 제목 행을 되풀이
    top: int = 0                # 표 위 자리 (세로 오프셋 + 바깥 여백)
    bottom: int = 0             # 표 아래 바깥 여백


@dataclass
class Para:
    """구역 최상위 문단 하나."""
    lines: list                 # 줄 세로 위치 차례
    known: bool = True          # 줄 배치가 있거나 개체만 든 문단 (아니면 이 문단이 놓인 쪽을 모른다)
    new_page: bool = False      # 쪽 나누기 (문단 앞 쪽 나누기 · 문단 모양의 「문단 앞에서 항상 쪽 나눔」)
    cols: int = 0               # 이 문단에서 시작하는 단 정의의 단 수 (0: 앞 정의를 잇는다)
    number: Optional[int] = None  # 이 문단이 놓인 쪽부터 새로 매기는 쪽 번호
    blank: bool = False         # 글도 개체도 없는 문단
    tables: List[Table] = field(default_factory=list)
    next: Optional[int] = None  # 다음 덩이가 놓일 세로 위치 (끝 줄 위치 + 줄 높이 + 줄 간격)
    bottom: Optional[int] = None  # 끝 줄 아래 끝 (끝 줄 위치 + 줄 높이)


@dataclass
class Section:
    height: Optional[int]       # 쪽 본문 높이 (종이 높이 − 위·아래 여백 − 머리말·꼬리말 자리). None: 쪽 모양 없음
    paras: List[Para]
    start: Optional[int] = None  # 구역 첫 쪽 번호 (None: 앞 구역에 잇는다)


def body_height(height: int, margins) -> int:
    """종이 높이와 위·아래·머리말·꼬리말 여백 → 쪽 본문 높이."""
    return height - sum(margins)


def row_heights(n: int, cells) -> list:
    """칸 [(행, 세로 병합 수, 높이)] → 행 높이 n 개. 병합하지 않은 칸 높이가 그 행 높이다. 병합 칸으로만 덮인 행
    (모든 칸이 위 행에서 이어진 행)은 병합 칸 높이에서 아는 행 높이를 뺀 나머지를 나눠 갖는다."""
    h = [0] * n
    for r, s, x in cells:
        if s == 1 and 0 <= r < n:
            h[r] = max(h[r], x)
    for r, s, x in sorted((c for c in cells if c[1] > 1 and 0 <= c[0] < n), key=lambda c: c[1]):
        span = range(r, min(r + s, n))
        rest = x - sum(h[i] for i in span)
        if rest > 0:
            free = [i for i in span if not h[i]] or [span[-1]]
            for i in free:
                h[i] += rest // len(free)
    return h


def _table_run(t: Table, y: int, height: int):
    """표가 쪽 본문 높이 height 의 세로 위치 y 에서 시작할 때 → (표째 다음 단으로 밀림, 표 안에서 넘긴 단 수, 표 끝 세로 위치,
    행 높이 셈으로 나눈 마지막 자리). 첫 행도 들어가지 않으면 표째 밀린다 — 그 쪽 변경선은 표 앞이다. 칸 글이 쪽을
    넘긴 행은 칸 줄 배치에 남은 넘김 수와 마지막 쪽 글 높이를 쓴다 — 칸 높이는 첫 쪽 몫만 적혀 있다.
    마지막 자리는 행 사이에서 나눈 마지막 쪽의 표 시작 세로 위치다. 칸 줄 배치로 나눈 자리는 한글 배치이므로 None."""
    heads = 0
    for row in t.rows:
        if not row[1]:
            break
        heads += 1
    head = sum(row[0] for row in t.rows[:heads]) if t.repeat else 0
    y += t.top
    if t.whole:
        total = sum(row[0] for row in t.rows)
        return (True, 0, total + t.bottom, None) if y + total > height and y > 0 else \
            (False, 0, y + total + t.bottom, None)
    lead, k, base = False, 0, None
    for i, (h, _, cut, tail) in enumerate(t.rows):
        if cut:
            k += cut
            y, base = head + tail, None
            continue
        if y + h > height and y > 0:
            if i:
                k += 1
                y = base = head if i >= heads else 0   # 행째 다음 쪽으로
            else:
                lead, y, base = True, 0, 0
        y += h
    return lead, k, y + t.bottom, base


@dataclass
class _Run:
    """표 셈 — 표 다음 문단이 확인하기를 기다린다."""
    marks: list                 # 변경선 자리 — 문단 자리(표째 밀린 표 앞) 또는 None(표 안에서 바뀐 쪽, 표를 마친 뒤)
    end: int                    # 표 끝 세로 위치
    sure: bool                  # 넘김이 위치로 정해짐 (나누지 않는 덩이만)
    start: bool = False         # 표 시작 자리가 앞 덩이 다음으로 확인됨
    base: Optional[int] = None  # 행 높이 셈으로 나눈 마지막 쪽의 표 시작 세로 위치 (_table_run)
    top: Optional[tuple] = None  # 쪽 첫머리에서 시작한 표 — 그 쪽 변경선 자리


def _tables(p, pend, nxt, prev, at, h, tol):
    """문단의 자리 차지 표 → 표 셈 pend (_Run). 확인할 수 없으면 사유 글.
    한글은 표와 글이 한 문단이면 첫 줄을 표 위나 표 아래에 둔다. 앞 덩이 다음(nxt)에서 표를 놓아 끝이 첫 줄 자리와
    맞으면 표 아래 줄이다 — 표는 첫 줄 앞에 이미 놓였다. 아니면 첫 줄 자리에서 시작한다. 첫 줄이 새 단·새 쪽으로
    되돌아간 문단은 앞 쪽에서 시작해 넘어온 표일 수도 있어, 그 표 셈은 다음 문단으로 확인될 때만 쓴다."""
    back = bool(p.lines) and prev is not None and p.lines[0] < prev
    if p.lines and prev is not None and not back:
        y, above = nxt or 0, True
        for t in p.tables:
            lead, k, y, _ = _table_run(t, y, h)
            above = above and not lead and not k
        if above and abs(y - p.lines[0]) <= tol / 4:
            return pend
    if p.lines:     # 첫 줄이 앞 덩이 바로 다음이면 표는 그 줄에서 시작한다 (줄이 표 아래면 표 높이만큼 아래다)
        run = _Run([], p.lines[0], not back, not back and nxt is not None and abs(p.lines[0] - nxt) <= tol / 4)
    else:           # 줄 배치 없는 문단(개체만 든 문단)은 앞 덩이 바로 다음
        run = pend or _Run([], nxt or 0, True, nxt is not None)
    y = run.end
    for ti, t in enumerate(p.tables):
        lead, k, y, base = _table_run(t, y, h)
        if lead:
            run.marks.append(at if ti == 0 else None)     # 표째 밀린 첫 표는 이 문단 앞이 새 쪽
        run.marks += [None] * k
        if lead or k:
            run.base = base
        run.sure = run.sure and t.whole       # 나누지 않는 덩이는 넘김 여부가 위치로 정해진다
    run.end = y
    if run.marks and any(b < a for a, b in zip(p.lines, p.lines[1:])):
        return "표가 넘긴 쪽 수를 확인할 수 없음 (표와 글이 한 문단)"
    return run


def _tail(run: _Run, h: int, tol: float) -> Optional[str]:
    """문서 끝 표 셈을 쓸 수 있으면 None, 아니면 버리는 사유. 확인할 다음 문단이 없으므로 셈이 빗나갈 여지가 없을 때만
    쓴다 — 표 시작 자리가 앞 덩이 다음으로 확인되고, 표 끝이 쪽 끝·쪽 첫머리에서 떨어져 있어야 한다. 행 높이 합에는
    줄 간격 등이 빠져 있어 끝이 쪽 경계 가까이면 마지막 행이 다음 쪽으로 넘어갔는지 알 수 없다."""
    if any(a is not None for a in run.marks):
        return "표째 밀린 문서 끝 표 (표 문단 줄이 표 위인지 아래인지 알 수 없음)"
    if run.end > h - tol and not run.sure:
        return "문서 끝 표의 끝이 쪽 끝에 가까움"
    if not run.marks:
        return None
    if not run.start:
        return "문서 끝 표의 시작 자리를 확인할 수 없음"
    if run.base is not None and run.end - run.base < tol:
        return "문서 끝 표의 끝이 쪽 첫머리에 가까움"
    return None


class _Unknown(Exception):
    """쪽 번호를 알 수 없음 — 사유 글을 담는다."""


class _Pages:
    """쪽 셈 상태 — 쪽 번호·단, 변경선 자리, 구역 안에서 앞 덩이 자리와 앞 문단 표 셈."""

    def __init__(self, start: int):
        self.num = start - 1
        self.marks = []          # [쪽 번호, 구역, 문단, 빈 쪽, 앞 변경선과 한 줄로 이음]
        self.ncol, self.col = 1, 0
        self.dropped = None
        self.h = self.tol = self.prev = self.nxt = self.pend = self.tall = None   # 구역 상태 — section() 이 구역마다 채운다

    def page(self, at, fill=False, join=False):
        self.num += 1
        self.col = 0
        self.marks.append([self.num, *at, not fill, join])

    def advance(self, at, fill=False, join=False):
        self.col += 1
        if self.col >= self.ncol:
            self.page(at, fill, join)

    def flush(self, at, ends=False):
        """표 셈의 변경선을 둔다. 표 안에서 바뀐 쪽은 표를 마친 뒤 한 줄로 잇는다 (3장 1절 1. 7) (4) ②).
        지침 밖 판단: 둘 이상 바뀌면 (5) ② 꼴 범위 한 줄로 적는다 — 내용 없이 변경선만 잇달아 적지 않는다.
        ends: 표가 쪽 끝까지 찬다 — 쪽 첫머리에서 시작한 표면 그 쪽 변경선에 잇는다 (7) (5)).
        지침 밖 판단: 「전체적으로 걸쳐」는 쪽 첫머리에서 시작해 쪽 끝까지 차는 표로 본다."""
        marks, pend = self.marks, self.pend
        n = len(marks)
        for a in pend.marks:
            self.advance(a or at, fill=True, join=a is None and len(marks) > n and marks[-1][1:3] == list(at))
        if ends and pend.top is not None and len(marks) > n and marks[n - 1][1:3] == list(pend.top) \
                and all(a is None for a in pend.marks):
            for m in marks[n:]:
                m[1:3], m[4] = list(pend.top), True
            marks[n - 1][4] = "across"

    def section(self, si: int, sec: Section, last: bool):
        """구역 하나 — 문단마다 쪽을 세고, 구역 끝에 남은 표 셈을 둔다."""
        if sec.height is None:
            raise _Unknown("쪽 모양 없음")
        self.h, self.tol = sec.height, TOL * sec.height
        self.ncol = 1                # 구역은 단 정의 없이 시작하면 1단
        # 앞 줄 세로 위치, 다음 덩이 자리, 앞 문단 표 셈(_Run), 앞 줄 아래 끝(높은 줄)
        self.prev, self.nxt, self.pend, self.tall = None, 0, None, None
        for pi, p in enumerate(sec.paras):
            self.para(sec, (si, pi), p)
        pend, h, tol = self.pend, self.h, self.tol
        if pend is not None and not last:
            if (pend.marks or pend.end > h - tol) and not pend.sure:
                raise _Unknown("표가 넘긴 쪽 수를 확인할 수 없음 (표로 끝나는 구역)")
            self.flush((si + 1, 0), True)    # 구역 끝 표가 넘긴 단은 이 구역 단 셈으로 — 변경선은 다음 구역 첫 문단 앞
        elif pend is not None:          # 문서 끝 표 — 확인할 다음 문단이 없다
            self.dropped = _tail(pend, h, tol)
            if self.dropped is None and pend.marks:
                self.flush((si, len(sec.paras)), True)

    def para(self, sec: Section, at, p: Para):
        """문단 하나 — 문단 앞 쪽 경계, 문단 안 줄이 넘긴 단, 새 번호, 표 셈."""
        if not p.known:
            raise _Unknown("줄 배치가 없는 문단")
        if p.cols:
            self.ncol, self.col = p.cols, 0
        self.boundary(sec, at, p)
        marks = self.marks
        head = max(len(marks) - 1, 0)       # 문단이 시작하는 쪽
        for a, b in zip(p.lines, p.lines[1:]):
            if b < a:
                self.advance(at)
        if p.number is not None and marks:   # 새 번호는 문단이 시작하는 쪽부터
            self.num = p.number - 1
            for m in marks[head:]:
                self.num += 1
                m[0] = self.num
        if not p.blank:
            for m in marks[head:]:
                m[3] = False
        if p.tables:
            self.tables(sec, at, p)
        if p.lines:
            self.prev, self.nxt = p.lines[-1], p.next
            self.tall = p.bottom if p.bottom is not None and p.bottom - self.prev > self.tol else None

    def boundary(self, sec: Section, at, p: Para):
        """문단 앞 쪽 경계 — 구역 시작·쪽 나누기, 앞 문단 표 셈의 확인, 줄 세로 위치가 되돌아간 새 단·새 쪽."""
        pend, h, tol = self.pend, self.h, self.tol
        if at[1] == 0 or p.new_page:
            if pend is not None and (pend.marks or pend.end > h - tol):   # 쪽 끝에 닿은 표도 넘겼을 수 있다
                if not pend.sure:
                    raise _Unknown("표가 넘긴 쪽 수를 확인할 수 없음 (표 다음이 쪽 나누기)")
                self.flush(at, True)
            if at[1] == 0 and sec.start is not None:
                self.num = sec.start - 1
            self.page(at)
            self.pend, self.prev, self.nxt, self.tall = None, None, 0, None
        elif p.lines and pend is not None:
            v, end = p.lines[0], pend.end
            if abs(v - end) > tol:
                if not (v <= tol and end >= h - tol):   # 표가 쪽 끝까지 차서 다음 문단이 새 쪽 첫머리
                    raise _Unknown("표가 넘긴 쪽 수를 확인할 수 없음 (표 끝 셈과 다음 문단 위치가 다름)")
                self.flush(at, True)
                self.advance(at, fill=True, join=any(a is None for a in pend.marks) and self.marks[-1][1:3] == list(at))
            else:
                self.flush(at)
            self.pend = None
        elif p.lines and self.prev is not None and (p.lines[0] < self.prev or self.tall and p.lines[0] < self.tall - tol):
            # 쪽을 거의 채운 높은 줄(개체) 다음은 그 줄 아래 끝보다 위면 새 쪽이다. 새 단 정의는 쪽 폭 전체에서
            # 시작하므로 그 문단이 되돌아가면 단이 아니라 쪽이 바뀐다
            (self.page if p.cols else self.advance)(at)
        elif pend is not None:
            pend.marks = [a or at for a in pend.marks]  # 줄 배치 없는 개체 문단이 표 셈을 잇는다 — 앞 표 뒤가 이 문단 앞

    def tables(self, sec: Section, at, p: Para):
        """표 문단 — 표 셈을 앞 문단 셈에 잇고, 쪽 첫머리 표면 그 쪽 변경선 자리를 적는다."""
        si, pi = at
        marks, tol = self.marks, self.tol
        # 쪽 첫머리 표: 이 쪽 변경선이 표 문단 자리이거나, 쪽 첫머리부터 표 앞까지가 표 제목·설명 줄뿐인 표 —
        # 예 3-3 은 걸친 쪽에 표만 있고, 예 3-2(부분적으로)는 같은 쪽에 본문이 있다 (3장 1절 1. 7) (4)·(5)).
        # ponytail: 지침 밖 판단 — 제목·설명 줄은 개체 없는 한 줄 문단 셋까지(빈 문단은 세지 않음)로 본다. 글자처럼
        # 놓은 큰 개체가 든 줄(아래 끝이 tol 넘게 내려감)은 제목이 아니다. 두 줄 넘는 표 제목은 놓친다.
        # 그 쪽 변경선이 앞 표 범위에 이은 쪽(marks[-1][4])이면 변경선을 잇달아 적게 되므로 옮기지 않는다
        pg = marks[-1][1:3] if self.pend is None and marks and marks[-1][1] == si else None
        lead = sec.paras[pg[1]:pi] if pg else None
        top = pg is not None and (not lead or marks[-1][4] is False and sum(not q.blank for q in lead) <= 3 and all(
            len(q.lines) == 1 and not q.tables and (q.bottom is None or q.bottom - q.lines[0] <= tol) for q in lead))
        pend = _tables(p, self.pend, self.nxt, self.prev, at, self.h, tol)
        if isinstance(pend, str):
            raise _Unknown(pend)
        self.pend = pend
        first = lead[0] if lead else p
        if top and pend is not None and pend.start and first.lines and first.lines[0] <= tol / 4:
            pend.top = tuple(pg)    # 그 쪽 변경선 자리


def _out(sections: List[Section], marks: list) -> list:
    """변경선 자리 → 문단마다 쪽 번호 목록. 표 안에서 한 줄로 잇는 쪽과 이어진 빈 쪽은 범위 하나로 묶는다."""
    out = [[[] for _ in sec.paras] for sec in sections]
    if marks and marks[-1][1:3] == [len(sections) - 1, len(sections[-1].paras)]:
        out[-1].append([])
    i = 0
    while i < len(marks):
        n, si, pi, blank, _ = marks[i]
        j = i
        while j + 1 < len(marks) and marks[j + 1][4] is True:      # 한 줄로 잇는 표 안 쪽
            j += 1
        if j > i:
            out[si][pi].append((n, marks[j][0], True) if marks[i][4] == "across" else (n, marks[j][0]))
            i = j + 1
            continue
        while j + 1 < len(marks) and marks[j][3] and marks[j + 1][3]:
            j += 1
        if j - i + 1 >= 2 and marks[j][3]:          # 이어진 빈 쪽 i..j
            out[si][pi].append((n, marks[j][0]))
            i = j + 1
            continue
        out[si][pi].append(n)
        i += 1
    return out


def plan(sections: List[Section], start: int = 1):
    """구역 목록 → (문단마다 그 문단 항목 앞에 둘 쪽 번호 목록 [[[n, ...] 문단마다] 구역마다], 사유).
    쪽을 알 수 없으면 (None, 사유). 쪽은 알지만 문서 끝 표가 넘긴 쪽을 버렸으면 (목록, 사유).
    번호는 n, 범위 (첫 쪽, 끝 쪽), 또는 (첫 쪽, 끝 쪽, True) 다.
    - 범위: 첫 쪽부터 끝 쪽까지 이 자리에서 시작하고 뒤 내용은 끝 쪽이다. 빈 쪽이 둘 이상 이어지면 (2장 2절 2. 3) (7)),
      표 안에서 쪽이 둘 이상 바뀌면 (3장 1절 1. 7) (4) ②, 번호 꼴은 (5) ②) 하나로 적는다.
    - (첫 쪽, 끝 쪽, True): 쪽 첫머리에서 시작해 쪽 끝까지 차는 표 — 표 앞 변경선에 걸친 쪽 번호를 함께 적는다
      (3장 1절 1. 7) (5)). 뒤 내용이 첫 쪽부터 끝 쪽까지 걸친다.
    표 중간에서 바뀐 쪽은 표 다음 문단 앞, 곧 표를 마친 뒤에 둔다 (3장 1절 1. 7) (4) ②). 표째 다음 쪽으로 밀린 표는
    표 앞이 새 쪽이다. 문단 중간에서 바뀐 쪽은 그 문단 앞에 둔다 — 문단을 나누지 않는다.
    문서 끝 표가 넘긴 쪽은 마지막 구역 목록 끝에 한 칸을 더해 둔다 (마지막 문단 뒤). 버리면 그 사유를 돌려준다."""
    pages = _Pages(start)
    try:
        for si, sec in enumerate(sections):
            pages.section(si, sec, si + 1 == len(sections))
    except _Unknown as e:
        return None, str(e)
    return _out(sections, pages.marks), pages.dropped


def item(n):
    """plan 번호 → 추출 항목 ("page", 값) 의 값. 쪽 전체에 걸친 표의 범위는 {"n": (첫 쪽, 끝 쪽), "across": True}."""
    return {"n": n[:2], "across": True} if isinstance(n, tuple) and len(n) == 3 else n


def marks(sections: List[Section], notes, source: str, shown: bool, first: int = 1):
    """번호 정책을 거친 plan — 쪽 번호를 찍는 문서(shown)면 시작 번호(first·구역 시작)와 새 번호를 따르고, 아니면
    1부터 차례로 (2장 2절 2. 3) (5)). 결과·사유는 notes 에 적는다. 쪽을 알 수 없으면 None."""
    if not shown:
        first = 1
        for sec in sections:
            sec.start = None
            for p in sec.paras:
                p.number = None
    got, why = plan(sections, first)
    if got is None:
        tally(notes, f"원본 쪽 경계 없음 — {why}")
    else:
        tally(notes, f"원본 쪽 경계 — 한글 줄 배치({source})·쪽 나누기", sum(len(m) for ms in got for m in ms))
        if why:
            tally(notes, f"원본 쪽 경계 — 문서 끝 표가 넘긴 쪽을 두지 않음: {why}")
    return got


__all__ = ["Para", "Section", "Table", "body_height", "item", "marks", "plan", "row_heights"]

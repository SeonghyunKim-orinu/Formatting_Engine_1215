"""쪽 채우기 (층 3, 할 일 1-8·3-1·3-3~3-6). 2차 기획서 4.5의 순서를 따릅니다.

1. 쪽을 열면 번호부터 정한다(원본 쪽 번호·이어지는 쪽 글자, 점자 쪽 번호).
2. 줄마다 쓸 칸 수를 계산한다(1줄: 원본 쪽 번호 자리, 25줄: 점자 쪽 번호 자리).
3. 블록 앞 빈 줄을 처리한다(설정의 빈 줄 우선순위, 쪽 끝 빈 줄 이월 R01-158).
4. 줄 만들기에 한 줄씩 요청한다.
5. page 블록을 만나면 쪽 바뀜 표시를 넣는다(R01-095~110).
6. 원본 쪽이 끝나기 전에 그 쪽의 각주를 놓는다(R16-012~015).
7. 25줄이 차면 다음 쪽을 연다.  8. 원고 끝에서 권 끝 문구를 놓는다(R01-042~049).

쪽 번호 문자열은 여기서 정하고(numbers), 1줄·25줄에 붙이는 일은 frame이 합니다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Callable

from . import ir, numbers
from .alerts import Alerts
from .brf import BLANK, to_unicode
from .config import Config
from .lines import Line, Split, make_line
from .ueb import Translation

INDICATOR = "⠤"                                   # 쪽 바뀜 표시 칸 (점 3-6)
FOOTNOTE_SEPARATOR = to_unicode('"333333')       # 각주 구분선 7칸 (R16-013)
TERMINATION = to_unicode('"' + "3" * 12)          # 종결선: 점 5 + 점 2-5 열두 칸 (§1.5)
_END_OF_VOLUME = (to_unicode("@.<,5d ( ,volume "), to_unicode("@.>"))   # R01-042
_THE_END = to_unicode("@.<,! ,5d@.>")                                     # R01-043


# ---------------------------------------------------------------------------
# 입력 블록
# ---------------------------------------------------------------------------
@dataclass
class Block:
    """쪽 채우기에 넘기는 블록 하나. kind는 설정의 블록 서식 종류."""

    kind: str
    braille: str
    index: int = -1                 # IR body 번호 (알림 위치)
    cont: bool = False              # 앞 원본 쪽에서 이어지는 단락: 첫 줄도 이월 칸
    footnote_paras: tuple[str, ...] = ()   # 각주의 둘째 단락부터 (5-3)
    list_start: bool = False        # 목록의 첫 항목: 앞 목록과 사이에 빈 줄 (R08-011)


@dataclass
class PageMark:
    """원본 쪽의 시작 (IR page)."""

    first: str | None
    last: str | None = None
    kind: str = "normal"
    index: int = -1


@dataclass
class BlankLine:
    """빈 줄로 나타낸 문맥 전환 (R01-084)."""

    index: int = -1


Item = Block | PageMark | BlankLine


def build_blocks(doc: ir.Document, tr: Translation, cfg: Config, alerts: Alerts) -> list[Item]:
    """IR과 점역 결과로 쪽 채우기 블록 목록을 만든다 (format_ir ②)."""
    items: list[Item] = []
    paras = [n for n in doc.body if isinstance(n, ir.Para)]
    all_blocked = bool(paras) and all(p.style == "blocked" for p in paras)
    if all_blocked:
        alerts.add("BLOCK_TO_INDENTED", "문서 전체", ("R01-082",), "원고 전체가 블록 단락이라 들여쓴 단락(3-1)으로 바꿈")
    for i, node in enumerate(doc.body):
        t = tr.nodes.get(i)
        if isinstance(node, ir.Page):
            items.append(PageMark(node.n, node.last, node.kind, i))
        elif isinstance(node, ir.Para):
            style = "indented" if all_blocked else node.style
            items.append(Block("para_" + style, t.units[0], i, cont=node.cont))
        elif isinstance(node, ir.Heading):
            items.append(Block(cfg.heading_kind(node.level), t.units[0], i))
        elif isinstance(node, ir.List):
            if any(it.level > 1 for it in node.items):
                alerts.add("NESTED_LIST", f"블록 {i}", ("R08-009",), "2단계 이상 목록을 1단계로 냄")
            items.extend(Block("list_item", u, i, list_start=k == 0) for k, u in enumerate(t.units))
        elif isinstance(node, ir.Footnote):
            items.append(Block("footnote", t.units[0], i, footnote_paras=tuple(t.units[1:])))
        elif isinstance(node, ir.Break):
            if node.kind == "termination":
                items.append(Block("termination", TERMINATION, i))
            elif node.symbol:
                items.append(Block("context_break", t.units[0], i))
            else:
                items.append(BlankLine(i))
        elif isinstance(node, ir.Table):
            alerts.add("TABLE_SKIPPED", f"블록 {i}", (), "표는 1차 범위 밖이라 배치하지 않음")
        elif isinstance(node, ir.Image):
            alerts.add("IMAGE_SKIPPED", f"블록 {i}", (), "원고의 그림을 배치하지 않음 (C-9)")
    return items


def end_statement(cfg: Config) -> str:
    """권 끝 문구 점자 (R01-042~049). 무엇을 낼지는 설정 — E-3은 정하지 않음."""
    if cfg.end_statement == "the_end":
        return _THE_END
    return _END_OF_VOLUME[0] + numbers.number(cfg.volume_number) + _END_OF_VOLUME[1]


# ---------------------------------------------------------------------------
# 출력
# ---------------------------------------------------------------------------
@dataclass
class Placement:
    """본문 줄 하나의 기록(점자 보존 검사용). seq는 블록 목록 안 번호, part는 각주 단락 번호."""

    page: int
    line: int
    seq: int
    part: int
    content: str
    joiner: str
    split: Split | None


@dataclass
class Page:
    """채운 점자 쪽 하나. lines는 쪽 번호를 붙이기 전의 줄, tags는 줄 종류."""

    number: int
    print_label: str
    lines: list[str]
    tags: list[str]
    first_body: bool = False


@dataclass
class FillResult:
    pages: list[Page]
    placements: list[Placement]
    blocks: list[Item]
    alerts: Alerts


def _balance(text: str, cap: int) -> list[str]:
    """가운데 제목을 고른 길이의 줄들로 나눈다 (R04-023, Example 4-8).

    줄 수는 줄 만들기(가장 많이 채우기)와 같게 두고, 그 줄 수 안에서 가장 긴 줄이 가장 짧도록
    빈칸 자리를 고른다. 같으면 앞줄이 긴 쪽. 한 줄에 들어가거나 칸 수보다 긴 낱말이 있으면 빈 목록
    (그때는 make_line 그대로). 「논리적인 자리」(R04-023 후단)는 엔진이 알 수 없어 길이만 본다.
    """
    words = text.split(BLANK)
    if len(text) <= cap or any(len(w) > cap for w in words) or "" in words:
        return []
    k, rest = 0, text
    while rest:
        rest = make_line(rest, 1, cap).rest
        k += 1
    n = len(words)
    lens = [len(w) for w in words]

    def span(i: int, j: int) -> int:                  # words[i:j]를 한 줄로
        return sum(lens[i:j]) + (j - i - 1)

    @lru_cache(maxsize=None)
    def best(i: int, m: int) -> tuple[int, tuple[int, ...]]:
        """words[i:]를 m줄로: (가장 긴 줄, 끊는 자리들)."""
        if m == 1:
            w = span(i, n)
            return (w, ()) if w <= cap else (cap + 1, ())
        out = (cap + 1, ())
        for j in range(n - m + 1, i, -1):              # 앞줄이 긴 쪽부터
            w = span(i, j)
            if w > cap:
                continue
            sub, cuts = best(j, m - 1)
            cand = (max(w, sub), (j, *cuts))
            if cand[0] < out[0]:
                out = cand
        return out

    worst, cuts = best(0, k)
    if worst > cap:
        return []
    bounds = (0, *cuts, n)
    return [BLANK.join(words[a:b]) for a, b in zip(bounds, bounds[1:])]


class _Filler:
    def __init__(self, cfg: Config, title: str | None, running_head: str | None, alerts: Alerts,
                 divide: Callable | None):
        self.cfg = cfg
        self.N = cfg.lines_per_page
        self.C = cfg.cells_per_line
        self.MB = cfg.min_blank_before_number
        self.title = title
        self.rh = running_head
        self.alerts = alerts
        self.divide = divide
        self.pages: list[Page] = []
        self.placements: list[Placement] = []
        self.page: Page | None = None
        self.next = 0                 # 다음에 쓸 줄 (0부터)
        self.body_lines = 0           # 이 쪽에 놓인 본문 줄 수 (빈 줄 제외)
        self.mark: PageMark | None = None
        self.cont = 0
        self.prev_kind: str | None = None
        self.prev_end_line = -1       # 앞 블록이 끝난 줄
        self.prev_page = -1
        self.footnotes: list[tuple[int, Block]] = []
        self.items: list[Item] = []      # 제목 뒤를 미리 보기 위한 블록 목록 (fill이 넣음)

    # ---- 쪽 열기와 칸 수 -------------------------------------------------
    def _label(self) -> str:
        m = self.mark
        if m is None or m.kind == "unnumbered" or not m.first:
            return ""
        if m.kind == "combined" and self.cont > 0:
            return numbers.print_label(m.last or m.first, None, self.cont)   # R01-116 실제 쪽만
        if m.kind in ("combined", "facing"):
            return numbers.print_label(m.first, m.last, self.cont)            # R01-120·121
        return numbers.print_label(m.first, None, self.cont)

    def open_page(self, new_print: bool = False) -> None:
        if self.page is not None and not new_print and self.mark is not None:
            self.cont += 1                                     # 이어지는 쪽 R01-111
        if new_print:
            self.cont = 0
        first_body = not self.pages
        self.page = Page(len(self.pages) + 1, self._label(), [""] * self.N, [""] * self.N, first_body)
        self.pages.append(self.page)
        self.next = 0
        self.body_lines = 0
        if first_body and self.title:
            self._centered(self.title, "title")                # R01-064~069 서명 줄
            self._blank()                                      # R01-069 뒤 빈 줄
            self.prev_kind = None
        elif self.rh and not first_body:
            self.page.tags[0] = "running_head"                 # R01-070: 본문 1쪽 빼고 1줄
            self.next = 1

    def relabel(self) -> None:
        """본문이 아직 없는 쪽에서 새 원본 쪽이 시작되면 1줄 번호만 바꾼다(R01-092)."""
        self.cont = 0
        self.page.print_label = self._label()

    def width(self, li: int) -> int:
        """그 줄에 쓸 수 있는 칸 수 (R01-094·137·143)."""
        w = self.C
        if li == 0 and self.page.tags[0] != "running_head" and self.page.print_label:
            w -= len(self.page.print_label) + self.MB
        if li == self.N - 1:
            w -= len(numbers.braille_label(self.page.number)) + self.MB
        return w

    def room(self) -> int:
        return self.N - self.next

    def top_line(self) -> int:
        return 1 if self.rh and not self.page.first_body else 0

    def at_top(self) -> bool:
        return self.page is None or self.body_lines == 0 and self.next <= self.top_line() + (
            2 if self.page.first_body and self.title else 0)

    # ---- 줄 놓기 ----------------------------------------------------------
    def _put(self, text: str, tag: str) -> int:
        if self.page is None or self.next >= self.N:
            self.open_page()
        li = self.next
        self.page.lines[li] = text
        self.page.tags[li] = tag
        self.next += 1
        if tag not in ("blank",):
            self.body_lines += 1
        return li

    def _blank(self) -> None:
        self._put("", "blank")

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

    # ---- 빈 줄 ------------------------------------------------------------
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

    # ---- 블록 ------------------------------------------------------------
    def block(self, b: Block, seq: int, nxt: Item | None) -> None:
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

    def blank_line(self) -> None:
        """빈 줄로 나타낸 문맥 전환 (R01-084)."""
        if self.page is not None and not self.at_top() and self.next < self.N:
            self._blank()

    # ---- 원본 쪽 바뀜 -------------------------------------------------------
    def page_mark(self, m: PageMark, nxt: Item | None) -> None:
        self.flush_footnotes(nxt_is_page=True)
        if self.page is None:
            self.mark = m
            self.cont = 0
            return
        if self.at_top() and self.next < self.N:
            self.mark = m
            self.relabel()
            return
        prev_after = self.prev_kind is not None and self.cfg.block(self.prev_kind).blank_after
        if self.prev_kind == "footnote" and isinstance(nxt, Block):     # RC-087
            nf, fn = self.cfg.block(nxt.kind), self.cfg.block("footnote")
            start = nf.runover if nxt.cont else nf.first
            if nf.align != "center" and start in (fn.runover, fn.next_para_runover or fn.runover):
                prev_after = True            # 표시 뒤 본문이 주의 이월 칸과 같은 칸에서 시작하면 표시 앞 빈 줄
        nxt_kind = nxt.kind if isinstance(nxt, Block) else None
        next_before = nxt_kind is not None and self.cfg.block(nxt_kind).blank_before and (
            not self.prev_kind or self._wants_blank(self.prev_kind, nxt_kind, nxt.list_start))  # R08-012·014
        blank_before = prev_after and not next_before         # R01-098~100: 둘 다면 뒤에만
        need = (1 if blank_before else 0) + 1 + (1 if next_before else 0) + 1
        if nxt_kind and nxt_kind.startswith("heading"):
            need += 1 + (1 if self.cfg.block(nxt_kind).blank_after else 0)
        if m.kind == "unnumbered":
            self._unnumbered(m, blank_before, need)
            return
        if self.room() < need:                               # R01-102: 자리가 없으면 다음 쪽
            placed = False
            if blank_before and self.next <= self.N - 2:     # 23줄 이전에 끝남: 빈 줄은 이 쪽에
                self._blank()
                placed = True
            carried = prev_after and not placed and not next_before   # R01-158 쪽 끝 빈 줄 이월
            self.mark = m
            self.open_page(new_print=True)
            if carried:
                self._blank()
            self.prev_kind = None
            return
        if blank_before:
            self._blank()
        self.mark = m
        label = numbers.print_label(m.first, m.last if m.kind in ("combined", "facing") else None)
        self._put(INDICATOR * (self.C - len(label)) + label, "indicator")   # R01-095·096
        self.cont = 0                                        # 다음 점자 쪽은 이 원본 쪽의 a
        if next_before:
            self._blank()
        self.prev_kind = None

    def _unnumbered(self, m: PageMark, blank_before: bool, need: int) -> None:
        """번호 없는 원본 쪽: 줄 전체 ⠤ (R01-106~110). 25줄이면 다음 쪽으로."""
        if blank_before and self.room() >= need:
            self._blank()
        if self.next >= self.N - 1:
            self.mark = m
            self.open_page(new_print=True)
            if self.rh and not self.page.first_body:
                pass                                         # R01-110: running head 다음 2줄
            self._put(INDICATOR * self.C, "indicator")
        else:
            self.mark = m
            self._put(INDICATOR * self.C, "indicator")
        self.cont = 0
        self.prev_kind = None

    # ---- 각주 --------------------------------------------------------------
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

    # ---- 권 끝 문구 ---------------------------------------------------------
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


def _combinable(a: PageMark, b: PageMark) -> bool:
    """본문 없는 원본 쪽 a를 다음 쪽 b와 결합 번호로 합칠 수 있는가 (R01-119, R01-115)."""
    if a.kind == "unnumbered" or b.kind == "unnumbered" or not a.first or not b.first:
        return False
    return ir.numbering_system(a.first) == ir.numbering_system(b.last or b.first) != "mixed"


def merge_empty_pages(items: list[Item]) -> list[Item]:
    """본문 없이 이어지는 원본 쪽 표시를 결합 번호 하나로 합친다 (R01-119).

    빈 쪽이나 설명 없는 그림만 있는 쪽(그림은 블록이 되지 않음)은 다음에 글이 나오는 쪽과 결합 번호로 쓴다.
    번호 체계가 다르거나 번호 없는 쪽이면 합치지 않는다(R01-115).
    """
    out: list[Item] = []
    for it in items:
        prev = out[-1] if out else None
        if isinstance(it, PageMark) and isinstance(prev, PageMark) and _combinable(prev, it):
            out[-1] = PageMark(prev.first, it.last or it.first, "combined", prev.index)
            continue
        out.append(it)
    return out


def fill(items: list[Item], cfg: Config, title: str | None = None, running_head: str | None = None,
         alerts: Alerts | None = None, divide: Callable | None = None,
         end_statement_braille: str | None = None) -> FillResult:
    """블록 목록을 점자 쪽들로 채운다. end_statement_braille이 있으면 끝에 권 끝 문구를 놓는다."""
    alerts = alerts if alerts is not None else Alerts()
    items = merge_empty_pages(items)
    f = _Filler(cfg, title, running_head, alerts, divide)
    f.items = items
    for seq, it in enumerate(items):
        nxt = next((x for x in items[seq + 1:] if not (isinstance(x, Block) and x.kind == "footnote")), None)
        if isinstance(it, PageMark):
            f.page_mark(it, nxt)
        elif isinstance(it, BlankLine):
            f.blank_line()
        else:
            if f.page is None:
                f.open_page()
            f.block(it, seq, nxt)
    if end_statement_braille:
        f.end(end_statement_braille)
    else:
        f.flush_footnotes(nxt_is_page=False)
    if not f.pages:
        f.open_page()
    return FillResult(f.pages, f.placements, items, alerts)

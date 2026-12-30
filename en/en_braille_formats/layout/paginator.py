"""쪽 채우기 (층 4, 할 일 1-8·3-1·3-3~3-6). 2차 기획서 4.5의 순서를 따릅니다.

1. 쪽을 열면 번호부터 정한다(원본 쪽 번호·이어지는 쪽 글자, 점자 쪽 번호).
2. 줄마다 쓸 칸 수를 계산한다(1줄: 원본 쪽 번호 자리, 25줄: 점자 쪽 번호 자리).
3. 블록 앞 빈 줄을 처리한다(설정의 빈 줄 우선순위, 쪽 끝 빈 줄 이월 R01-158).
4. 줄 만들기에 한 줄씩 요청한다.
5. page 블록을 만나면 쪽 바뀜 표시를 넣는다(R01-095~110).
6. 원본 쪽이 끝나기 전에 그 쪽의 각주를 놓는다(R16-012~015).
7. 25줄이 차면 다음 쪽을 연다.  8. 원고 끝에서 권 끝 문구를 놓는다(R01-042~049).

쪽 번호 문자열은 여기서 정하고(numbers), 1줄·25줄에 붙이는 일은 frame이 합니다.

구역 (규칙 영역별, 본문의 `# ---- 이름` 표시. symbols·items는 layout/blocks.py):

| 구역 | 담은 것 |
|---|---|
| symbols | 엔진이 직접 만드는 점자 (쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구) |
| items | 입력: Block · PageMark · BlankLine, build_blocks |
| records | 출력: Page · Placement · FillResult |
| balance | 긴 가운데 제목 고르게 나누기 (R04-023) |
| state | FillerBase: 상태, 쪽 열기 · 번호 · 칸 수 · 줄 하나 놓기 |
| placing | 가운데 줄 · 보통 블록 줄 (줄 만들기를 부름) |
| blanks | 블록 사이 빈 줄, 빈 줄 문맥 전환 |
| body | 블록 하나 놓기, 제목 붙들기 (R04-016) |
| page_breaks | 쪽 바뀜 표시, 번호 없는 쪽, 빈 원본 쪽 합치기 |
| footnotes | 각주 |
| tables | 표: 칸 표·목록형 (11장, 12-24) |
| boxes | 상자선: 쪽 너비로 긋기, 위 상자선 붙들기, 아래 상자선 앞 글 줄 (7장, 12-29) |
| ending | 권 끝 문구, 줄 거둬 다시 놓기 (R01-048) |
| filler | 믹스인을 합친 _Filler와 fill() |

바깥에서는 이 모듈 이름으로 씁니다(예: paginator.fill, paginator.Block — Block 등 블록 이름도 여기서 보임).

(12-24 이전: 옛 layout/paginator/ 패키지 13개 파일을 한 모듈로 합침 — ko 의 layout/paginator.py 자리.
블록 목록은 layout/blocks.py.)"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Callable

from . import numbers
from .. import ir
from ..alerts import Alerts
from ..brf import BLANK, NEM_CLOSE, NEM_OPEN, to_unicode
from ..config import Config
from .lines import ADDRESS_MARKS, CONTINUATION, Line, Split, make_line, rejoin
from .blocks import BlankLine, Block, BOX_BOTTOMS, BOX_LINES, BOX_TOPS, FOOTNOTE_SEPARATOR, INDICATOR, Item, PageMark, TERMINATION, TN_CLOSE, TN_OPEN, TableBlock, build_blocks, end_statement


# ---- records — 쪽 채우기의 출력 — 채운 쪽, 줄마다의 기록(점자 보존 검사용), 결과 묶음.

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
    col: int = -1                   # 표 칸: 줄 안 시작 칸(0부터). -1이면 줄 첫 글자부터 (12-24 표)


@dataclass
class Page:
    """채운 점자 쪽 하나. lines는 쪽 번호를 붙이기 전의 줄, tags는 줄 종류."""

    number: int
    print_label: str
    lines: list[str]
    tags: list[str]
    first_body: bool = False
    label_only: bool = False     # 1줄에 원본 쪽 번호만 두고 본문은 2줄부터 (좁은 지면, 12-29 W52)


@dataclass
class FillResult:
    """쪽 채우기 결과: 채운 쪽들, 줄 기록(점자 보존·줄 끝 검사용), 블록 목록, 알림."""
    pages: list[Page]
    placements: list[Placement]
    blocks: list[Item]
    alerts: Alerts


# ---- state — 쪽 채우기의 상태와 바탕 동작 — 쪽 열기 · 번호 · 줄마다 쓸 칸 수 · 줄 하나 놓기 (2차 기획서 4.5 ①②⑦).
#
# Filler는 이 클래스와 기능별 믹스인(placing · blanks · body · page_breaks · footnotes · ending)을 합친 것입니다.
# 믹스인은 모두 FillerBase를 이어받아 같은 상태(self.page, self.next …)를 씁니다.

class FillerBase:
    """쪽 채우기의 상태(지금 쪽, 다음 줄, 원본 쪽 표시, 앞 블록 종류 등)와 공통 동작. 규칙 영역별 믹스인이 이것을 잇는다."""
    def __init__(self, cfg: Config, title: str | None, running_head: str | None, alerts: Alerts,
                 divide: Callable | None):
        """설정·서명·running head·알림·나누기 함수를 받아 빈 상태로 시작한다."""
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
        self.mark_has_text = False    # 지금 원본 쪽에 글(블록·각주 줄)이 놓였는가 — 본문 없는 원본 쪽 번호를 지키는 데 씀 (12-22 P1)
        self.cont = 0
        self.prev_glue = False        # 앞 블록이 다음 블록과 빈 줄 없이 붙는가 (Block.glue — 상자에 딸린 제목·전사자 주)
        self.prev_kind: str | None = None
        self.end_labels: dict[int, str] = {}   # IR 번호 → 그 블록이 끝난 점자 쪽의 원본 쪽 번호 (이어짐 전사자 주 R07-023)
        self.prev_end_line = -1       # 앞 블록이 끝난 줄
        self.prev_page = -1
        self.footnotes: list[tuple[int, Block]] = []
        self.items: list[Item] = []      # 제목 뒤를 미리 보기 위한 블록 목록 (fill이 넣음)

    def _label(self) -> str:
        """지금 점자 쪽 1줄에 쓸 원본 쪽 번호 문자열(이어지는 쪽 a·b, 결합·마주 보는 쪽 포함). 번호 없는 쪽이면 "" (R01-111·116·120·121)."""
        m = self.mark
        if m is None or m.kind == "unnumbered" or not m.first:
            return ""
        if m.kind == "combined" and self.cont > 0:
            return numbers.print_label(m.last or m.first, None, self.cont)   # R01-116 실제 쪽만
        if m.kind in ("combined", "facing"):
            return numbers.print_label(m.first, m.last, self.cont)            # R01-120·121
        return numbers.print_label(m.first, None, self.cont)

    def open_page(self, new_print: bool = False) -> None:
        """새 점자 쪽을 연다. 같은 원본 쪽이 이어지면 cont += 1(R01-111). 본문 1쪽이면 서명 줄과 빈 줄(R01-064~069), 그 밖에는 running head 자리(R01-070)."""
        if self.page is not None and not new_print and self.mark is not None:
            self.cont += 1                                     # 이어지는 쪽 R01-111
        if new_print:
            self.cont = 0
        first_body = not self.pages
        self.page = Page(len(self.pages) + 1, self._label(), [""] * self.N, [""] * self.N, first_body)
        self.pages.append(self.page)
        self.next = 0
        self.body_lines = 0
        if not (self.rh and not first_body) and self._label_crowds(self.page.print_label):
            self.page.label_only = True                        # 12-29 W52: 1줄은 번호만, 본문은 2줄부터
            self.next = 1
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
        if self.page.tags[0] == "running_head" or self.body_lines or self.next > self.top_line():
            return                                             # 1줄에 이미 무엇이 놓였으면 그대로
        crowds = self._label_crowds(self.page.print_label)    # 12-29 W52: 새 번호로 다시 정한다
        if crowds != self.page.label_only and not (self.page.first_body and self.title):
            self.page.label_only, self.next = crowds, int(crowds)

    def _label_crowds(self, label: str) -> bool:
        """원본 쪽 번호와 앞 빈칸이 1줄을 다 차지하는가 (12-29 W52, R01-094). 좁은 지면(12~16칸)에서 결합 번호처럼
        긴 번호면 그렇다. 그때는 1줄에 번호만 두고 본문을 2줄부터 쓴다 — 예전에는 문서 전체를 ValueError로 멈췄다.
        1줄에 칸이 남지만 놓을 블록의 시작 칸이 그보다 크면 _lines가 그 자리에서 같은 일을 한다(_label_only_line).
        번호 자체가 한 줄보다 길 때만 blocks._check_label_room이 멈춘다."""
        return bool(label) and self.C - len(label) - self.MB < 1

    def _label_only_line(self) -> None:
        """1줄을 원본 쪽 번호만의 줄로 비우고 본문은 2줄부터 (12-29 W52)."""
        self.page.label_only = True
        self._put("", "blank")

    def label_too_long(self) -> str:
        """원본 쪽 번호가 1줄 본문 자리를 다 차지할 때의 오류 문구 (12-17 P3, R01-094)."""
        label = self.page.print_label
        return (f"원본 쪽 번호가 너무 깁니다: 점자 {len(label)}칸 + 앞 빈칸 {self.MB}칸이라 쪽 {self.page.number}의 "
                f"1줄({self.C}칸)에 본문을 쓸 자리가 없음 (R01-094) — 원고의 쪽 번호를 확인해야 함")

    @property
    def prev_kind(self) -> str | None:
        """앞에 놓인 블록 종류 (빈 줄 정하기). 바꾸면 붙음(prev_glue)은 풀린다 — 붙이는 블록만 다시 켠다."""
        return self._prev_kind

    @prev_kind.setter
    def prev_kind(self, kind: str | None) -> None:
        self._prev_kind = kind
        self.prev_glue = False

    def width(self, li: int) -> int:
        """그 줄에 쓸 수 있는 칸 수 (R01-094·137·143)."""
        w = self.C
        if li == 0 and self.page.tags[0] != "running_head" and self.page.print_label and not self.page.label_only:
            w -= len(self.page.print_label) + self.MB
            if w < 1:
                raise ValueError(self.label_too_long())
        if li == self.N - 1:
            w -= len(numbers.braille_label(self.page.number)) + self.MB
        return w

    def room(self) -> int:
        """이 쪽에 남은 줄 수."""
        return self.N - self.next

    def top_line(self) -> int:
        """본문이 시작하는 줄 (running head가 있으면 1, 없으면 0; 0부터 셈)."""
        return 1 if (self.rh and not self.page.first_body) or self.page.label_only else 0

    def at_top(self) -> bool:
        """아직 본문이 놓이지 않은 쪽 첫머리인가 (서명 줄·running head 뒤 포함)."""
        return self.page is None or self.body_lines == 0 and self.next <= self.top_line() + (
            2 if self.page.first_body and self.title else 0)

    def _put(self, text: str, tag: str) -> int:
        """다음 줄에 글과 줄 종류(tag)를 쓴다. 쪽이 차 있으면 새 쪽을 연다. 쓴 줄 번호를 돌려준다."""
        if self.page is None or self.next >= self.N:
            self.open_page()
        li = self.next
        self.page.lines[li] = text
        self.page.tags[li] = tag
        self.next += 1
        if tag not in ("blank",):
            self.body_lines += 1
        if tag not in ("blank", "indicator", "running_head", "title"):
            self.mark_has_text = True
        return li

    def _blank(self) -> None:
        """빈 줄 하나를 쓴다."""
        self._put("", "blank")

    # ---- 다른 믹스인이 채우는 동작 (12-17 모듈 점검) -----------------------------------------------------
    # 믹스인끼리 self로 서로 부르므로, 누가 무엇을 맡는지 여기에 약속으로 적어 둔다. _Filler의 상속 순서에서
    # FillerBase가 맨 뒤라 실제 구현(오른쪽 파일)이 쓰이고, 아래는 빠졌을 때 바로 알리는 자리다.

    def _centered(self, text: str, tag: str, seq: int = -1) -> None:
        """가운데 정렬 줄들을 놓는다 — placing.py (Placing). 서명 줄·가운데 제목·권 끝 문구가 쓴다."""
        raise NotImplementedError("Placing._centered")

    def _lines(self, braille: str, first_col: int, runover: int, seq: int, part: int, tag: str) -> None:
        """왼쪽 정렬 블록을 줄마다 놓는다 — placing.py (Placing). 본문·각주·권 끝 다시 놓기가 쓴다."""
        raise NotImplementedError("Placing._lines")

    def _wants_blank(self, prev: str, kind: str, list_start: bool) -> bool:
        """두 블록 사이에 빈 줄이 필요한가 — blanks.py (Blanks). 쪽 바뀜 표시 앞뒤 빈 줄에도 쓴다."""
        raise NotImplementedError("Blanks._wants_blank")

    def _blank_before(self, kind: str, list_start: bool = False) -> None:
        """블록 앞 빈 줄을 놓는다 — blanks.py (Blanks)."""
        raise NotImplementedError("Blanks._blank_before")

    def flush_footnotes(self, nxt_is_page: bool) -> None:
        """모아 둔 각주를 원본 쪽 끝에 놓는다 — footnotes.py (Footnotes). 쪽 바뀜·권 끝 전에 부른다."""
        raise NotImplementedError("Footnotes.flush_footnotes")

    def _replay(self, moved: list) -> None:
        """거둔 줄들을 새 쪽 첫머리에 다시 놓는다 — Ending. 권 끝 문구와 아래 상자선이 쓴다."""
        raise NotImplementedError("Ending._replay")

    def _box_line(self, b: Block, seq: int) -> None:
        """상자선 한 줄 — Boxes (7장)."""
        raise NotImplementedError("Boxes._box_line")

    def _box_carry_lines(self, last: int) -> list[int]:
        """아래 상자선과 함께 다음 쪽으로 넘길 줄 번호들 — Boxes (R07-021). 권 끝 문구도 쓴다."""
        raise NotImplementedError("Boxes._box_carry_lines")

    def _open_page_with_tops(self) -> None:
        """새 쪽을 열되 쪽 끝에 뒤 글 없이 남는 위 상자선을 함께 옮긴다 — Boxes (R07-019). 제목 붙들기가 쓴다."""
        raise NotImplementedError("Boxes._open_page_with_tops")


# ---- balance — 긴 가운데 제목을 고른 길이의 줄로 나누기 (R04-023, Example 4-8).

def _balance(text: str, cap: int) -> list[str]:
    """가운데 제목을 고른 길이의 줄들로 나눈다 (R04-023, Example 4-8).

    줄 수는 줄 만들기(가장 많이 채우기)와 같게 두고, 그 줄 수 안에서 가장 긴 줄이 가장 짧도록
    빈칸 자리를 고른다. 같으면 앞줄이 긴 쪽. 한 줄에 들어가거나 칸 수보다 긴 낱말이 있으면 빈 목록
    (그때는 make_line 그대로). 「논리적인 자리」(R04-023 후단)는 엔진이 알 수 없어 길이만 본다.
    Nemeth 수식이나 컴퓨터 주소가 든 제목도 빈 목록: 수식·주소 줄 바꾸기 규칙이 제목 줄 고르기보다 앞선다
    (Nemeth 4.8.1 「4.8.2가 이 선택보다 앞선다」, GTM 17.2, 12-17 N3).
    """
    words = text.split(BLANK)
    if len(text) <= cap or any(len(w) > cap for w in words) or "" in words:
        return []
    if NEM_OPEN in text or NEM_CLOSE in text or any(m in text for m in ADDRESS_MARKS):
        return []
    k, rest = 0, text
    while rest:
        rest = make_line(rest, 1, cap).rest
        k += 1
    n = len(words)
    lens = [len(w) for w in words]

    def span(i: int, j: int) -> int:                  # words[i:j]를 한 줄로
        """words[i:j]를 한 줄로 이었을 때의 칸 수(낱말 사이 빈칸 포함)."""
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


# ---- blanks — 블록 사이 빈 줄과 빈 줄 문맥 전환 (설정 우선순위, 쪽 끝 이월 R01-158, 새 목록 R08-011, R01-084).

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
        if self.prev_kind is None or self.prev_glue or not self._wants_blank(self.prev_kind, kind, list_start):
            return                       # prev_glue: 상자에 딸린 제목·전사자 주 뒤 (R07-009, R04-019)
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


# ---- body — 본문 블록 하나 놓기와 제목 붙들기 — 제목 뒤 같은 쪽에 본문 한 줄 이상 (R04-016·017·052).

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
        if fmt.line:
            self._box_line(b, seq)               # 상자선 (7장, 12-29)
            self.prev_glue = False
            return
        if b.kind == "cont_note_after":          # 끊긴 본문 끝의 원본 쪽 번호와 이어지는 쪽 글자 (R07-023, §3.3.3)
            label = self.end_labels.get(b.ref, "")
            b.braille = TN_OPEN + b.braille + (BLANK + label if label else "") + "⠲" + TN_CLOSE
        self._blank_before(b.kind, b.list_start)
        if b.kind.startswith("heading") or b.kind == "box_note":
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
        self.prev_glue = b.glue
        if b.index >= 0:
            self.end_labels[b.index] = self._label()   # 이 블록이 끝난 점자 쪽의 원본 쪽 번호 (R07-023)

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
        need, prev, opened, glue = 0, None, False, False
        for j, it in enumerate(self.items[seq:], seq):
            if isinstance(it, BlankLine):
                need += 1
                continue
            if isinstance(it, PageMark):
                need += 2                                     # 쪽 바뀜 표시 + 그 앞뒤 빈 줄 하나
                prev = None
                continue
            if it.kind == "footnote":
                continue
            if prev is not None and not glue and self.cfg.blank_between(prev, it.kind):
                need += 1
            glue = it.glue
            if it.kind in BOX_BOTTOMS and opened:            # 본문 없이 닫히는 상자(제목뿐): 아래 상자선까지 한 쪽에
                if self.next + need >= self.N and self._fits_fresh_page(need + 1, 0, 1):   # (R07-019·021)
                    self._open_page_with_tops()
                return
            if (it.kind in BOX_TOPS and not opened and j > seq and j in self._outer_tops()
                    and (prev or "").startswith("heading")):      # 제목 바로 뒤 상자만 (상자 끝 제목 뒤의 다음 상자는 아님)
                # 제목 뒤 상자: 상자는 가능하면 한 쪽에(R07-012) — 이 쪽에 안 들어가고 새 쪽에 제목과 함께 들어가면 제목째 (12-29)
                total, fresh = self._box_lines(j), self.N - (1 if self.rh else 0) - 1
                if total is not None and self.next + need + total > self.N - 1 and need + total <= fresh:
                    self._open_page_with_tops()
                    return
            if it.kind in BOX_LINES:                          # 위 상자선 뒤에도 같은 쪽에 글 한 줄 (R07-019·020),
                need += 1                                     # 상자 끝 제목은 상자 뒤 본문과 같은 쪽에 (R04-016)
                prev = it.kind
                opened = opened or it.kind in BOX_TOPS
                continue
            if it.kind.startswith("heading") or it.kind == "box_note":
                need += self._heading_lines(it)
                prev = it.kind
                continue
            if isinstance(it, TableBlock):
                # 제목 뒤 표(단 자료, R04-028·037): 표는 한 쪽에 들어가면 쪽을 넘기므로(R11-018) 제목이 홀로 남지 않게
                # 제목째 새 쪽으로. 새 쪽에서도 제목과 함께 안 들어가면 옮기지 않고 표가 제목 바로 뒤에서 이어진다 (12-29)
                total, top = self._table_total(it), (1 if self.rh else 0)
                if self._table_fits_whole(it, self.next + need) or self._after_heading_chain():
                    return                           # 앞 제목(쪽 첫머리 사슬)과 갈라 놓지 않는다 — 표가 이어짐 (12-29)
                if top + need + total <= self.N or (not self._table_start_fits(it, self.next + need)
                                                    and self._table_start_fits(it, top + need)):
                    self._open_page_with_tops()      # 표 전체, 또는 쪽을 넘기는 긴 표의 첫 행이 여기 안 들어감
                return
            fmt = self.cfg.block(it.kind)
            first = fmt.runover if it.cont else fmt.first
            word = it.braille.lstrip(BLANK).split(BLANK, 1)[0]
            land = self.next + need                          # 본문 첫 줄이 올 줄 (0부터)
            fits = land < self.N and (len(word) > self.C - (first - 1)
                                      or self.width(land) - (first - 1) >= len(word))
            if fits and it.kind == "list_item" and it.list_start:
                fits = self._first_item_fits(it, land, need, first, fmt.runover)
            if not fits and self._fits_fresh_page(need, len(word), first):
                self._open_page_with_tops()          # 쪽 끝의 위 상자선도 함께 (R07-019)
            return

    def _after_heading_chain(self) -> bool:
        """바로 앞에 이 쪽에 놓인 것이 제목인가 — 제목 사슬 가운데. 사슬 첫 제목이 쪽 첫머리여서 옮기지 않았거나
        (at_top), 사슬째 옮길지 이미 첫 제목에서 정했으므로 여기서 뒤 제목만 옮기면 앞 제목이 홀로 남는다 (12-29)."""
        if self.page is None or self.body_lines == 0:
            return False
        for tag in reversed(self.page.tags[:self.next]):  # 쪽 바뀜 표시·빈 줄·상자선 너머로도 (12-29 마무리)
            if tag in ("", "blank", "indicator", "running_head") or tag in BOX_LINES:
                continue
            return tag.startswith("heading")
        return False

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


# ---- boxes — 상자선 — 쪽 너비로 긋기, 위 상자선 붙들기, 아래 상자선 앞 글 줄 (7장 R07-003~021·040~046, 12-29).

class Boxes(FillerBase):
    """상자선 놓기. 빈 줄은 설정(blocks.box_* 와 [blank_lines] none_after·none_before·by_indicator)이 정한다."""
    _NOT_TEXT = frozenset({"", "blank", "indicator", "separator", "running_head", "title", "end_statement", "table",
                           "footnote", *BOX_LINES})

    def _box_line(self, b: Block, seq: int) -> None:
        """상자선 한 줄 (R07-003·014·015). 위 상자선은 뒤 글 한 줄과 같은 점자 쪽에(R07-019·020 — 제목 붙들기와 같은 셈),
        아래 상자선은 앞 글 한 줄과 같은 점자 쪽에(R07-021). running head 뒤는 3줄부터(R07-005, R01-072)."""
        if b.kind in BOX_TOPS and seq in self._outer_tops() and self._box_to_next_page(seq):
            self.open_page()                     # 상자는 가능하면 한 점자 쪽에 (R07-012, 표 R11-018과 같은 셈, 12-29)
        else:
            self._blank_before(b.kind)
        if b.kind in BOX_TOPS:
            self._keep_heading_with_text(seq)
        elif self.page is not None and self.next >= self.N:
            self._carry_text_for_bottom()
        if self.page is None or self.next >= self.N:
            self.open_page()
        if self.cfg.block(b.kind).blank_before and self.page.tags[0] == "running_head" and self.next == 1:
            self._blank()                        # running head 바로 뒤 빈 줄 (R07-005: 위 상자선은 3줄에)
        self._draw_box_line(b, seq)
        self.prev_kind = b.kind

    def _outer_tops(self) -> frozenset[int]:
        """맨 바깥 상자의 위 상자선 블록 번호들 (상자 안 상자는 바깥 상자가 함께 옮긴다)."""
        if getattr(self, "_outer", None) is None:
            depth, out = 0, set()
            for k, it in enumerate(self.items):
                if isinstance(it, Block) and it.kind in BOX_TOPS:
                    if depth == 0:
                        out.add(k)
                    depth += 1
                elif isinstance(it, Block) and it.kind in BOX_BOTTOMS:
                    depth = max(0, depth - 1)
            self._outer = frozenset(out)
        return self._outer

    def _box_to_next_page(self, seq: int) -> bool:
        """맨 바깥 상자가 이 쪽 남은 줄에는 안 들어가고 새 쪽에는 들어가는가 (R07-012 「가능하면 한 쪽 안에」)."""
        if self.page is None or self.at_top() or self._after_heading_chain():
            return False                         # 바로 앞 제목과 갈라 놓지 않음 — 옮길 수 있으면 제목 붙들기가 제목째 옮겼다
        total = self._box_lines(seq)
        fresh = self.N - (1 if self.rh else 0) - 1           # 마지막 줄은 쪽 번호로 짧아 빼고 셈 (표와 같음)
        # 어림은 마지막 줄(점자 쪽 번호로 짧음)을 보통 줄로 세므로 그 줄은 빼고 본다
        return total is not None and total + 1 > self.room() - 1 and total <= fresh

    def _box_lines(self, seq: int) -> int | None:
        """seq의 위 상자선부터 짝 아래 상자선까지 차지할 줄 수 어림 (빈 줄·쪽 바뀜 표시·표 포함). 짝이 없으면 None."""
        depth, n, prev = 0, 0, None
        for it in self.items[seq:]:
            if isinstance(it, BlankLine):
                n += 1
                continue
            if isinstance(it, PageMark):
                n, prev = n + 2, None
                continue
            if it.kind == "footnote":
                continue
            if prev is not None and not it.glue and self.cfg.blank_between(prev, it.kind):
                n += 1
            if isinstance(it, TableBlock):
                n += self._table_total(it)
            elif it.kind in BOX_LINES:
                depth += 1 if it.kind in BOX_TOPS else -1
                n += 1
                if depth == 0:
                    return n
            else:
                n += self._heading_lines(it)
            prev = it.kind
        return None

    def _draw_box_line(self, b: Block, seq: int) -> None:
        """다음 줄에 상자선을 긋는다: 왼쪽 여백부터 그 줄에 쓸 수 있는 칸 끝까지 — 1·25줄은 쪽 번호 앞 빈칸 MB칸을 남김
        (R07-015·016). 블록 점자를 그은 줄로 바꿔 두어 점자 보존·왕복 검증이 쪽의 줄과 견준다."""
        if self.page is None or self.next >= self.N:
            self.open_page()
        sym = to_unicode(self.cfg.block(b.kind).line or "")
        w = self.width(self.next)
        if b.lead and len(b.lead) + 2 <= w:      # 상자 색: 전사자 주 + 빈칸 한 칸 + 상자선 (R07-037·038, Sample 7-2)
            b.braille = b.lead + BLANK + sym * (w - len(b.lead) - 1)
        else:
            b.braille = sym * w
        li = self._put(b.braille, b.kind)
        self.placements.append(Placement(self.page.number, li, seq, 0, b.braille, "", None))

    def _open_page_with_tops(self) -> None:
        """새 쪽을 연다. 이 쪽 끝 줄들이 위 상자선뿐이면(뒤에 글이 아직 없음) 그 줄들을 거둬 새 쪽 첫머리에 다시 긋는다
        (R07-019 — 상자 첫 제목을 붙들려고 쪽을 넘길 때 위 상자선만 쪽 끝에 남지 않게). 쪽 전체가 그 줄들이면 그대로."""
        if self.page is None:
            self.open_page()
            return
        top, ks, i = self.top_line(), [], self.next - 1
        while i >= top and self.page.tags[i] in BOX_TOPS:
            ks.insert(0, i)
            i -= 1
        while ks and i >= top and (self.page.tags[i].startswith("heading") or self.page.tags[i] == "box_note"):
            ks.insert(0, i)                      # 빈 줄 없이 붙은 딸린 제목·상자 앞 전사자 주도 함께 (R07-009)
            i -= 1
        if not ks or i < top:
            self.open_page()
            return
        chain = self._heading_chain_above(i + 1) if ks else []
        if chain and min(chain) > top:           # 위 상자선 앞(빈 줄 너머)의 제목 사슬도 함께 — 홀로 남지 않게 (R04-016, 12-29)
            ks = sorted(chain) + ks
        self._replay([self._take_back(k) for k in ks])

    def _carry_text_for_bottom(self) -> None:
        """쪽이 찼는데 아래 상자선이 오면 앞 쪽 마지막 글 줄(바로 위 제목·위 상자선 사슬, 바로 뒤 안쪽 아래 상자선 포함)을
        다음 쪽으로 함께 넘긴다 (R07-021 — 권 끝 문구의 R01-048과 같은 방식). 글 줄이 아니거나(표 등) 사슬이 쪽 첫머리까지
        닿으면 그대로."""
        ks = self._box_carry_lines(self.N - 1)
        if ks:
            self._replay([self._take_back(k) for k in ks])

    def _box_carry_lines(self, last: int) -> list[int]:
        """last줄까지에서 다음 쪽으로 함께 넘길 줄 번호들: 쪽 끝 아래 상자선들 위의 글 줄 하나와 그 위 제목·위 상자선 사슬
        (R07-019~021, R04-016). 글 줄이 아니거나 기록이 없거나 사슬이 쪽 첫머리까지 닿으면 []."""
        tags, top = self.page.tags, self.top_line()
        text = last
        while text >= top and tags[text] in BOX_LINES and not tags[text] in BOX_TOPS:
            text -= 1                            # 쪽 끝의 안쪽 아래 상자선들은 글 줄과 함께 (R07-042)
        if text < top or tags[text] in self._NOT_TEXT or not any(
                p.page == self.page.number and p.line == text for p in self.placements):
            return []                            # 기록 없는 줄은 되돌릴 수 없어 그대로 둠
        i, chain = text - 1, []
        while i >= top and (tags[i].startswith("heading") or tags[i] in BOX_TOPS
                            or (tags[i] == "blank" and i - 1 >= top and tags[i - 1].startswith("heading"))):
            chain.append(i)
            i -= 1
        if i < top:
            chain = []                           # 다 옮기면 빈 쪽 — 글 줄 하나만
        return sorted(chain) + list(range(text, last + 1))


# ---- ending — 권 끝 문구 놓기 — 끝난 줄에 따라 세 갈래, 자리가 없으면 본문 줄을 다음 쪽으로 (R01-042~049, R04-016).

class Ending(FillerBase):
    """권 끝 문구 놓기와, 그 때문에 줄을 다음 쪽으로 넘길 때 덩어리째 다시 놓기 (R01-042~049)."""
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
        # 25줄이 아래 상자선이면 그 위 글 줄과 함께 넘김 — 상자선만 새 쪽 첫머리에 가지 않게 (R07-021)
        ks = self._box_carry_lines(last) if self.page.tags[last] in BOX_LINES else []
        moved = [self._take_back(k) for k in (ks or sorted(self._heading_chain_above(last)) + [last])]
        self._replay(moved)
        self._blank()
        self._centered(statement, "end_statement")

    def _replay(self, moved: list) -> None:
        """거둔 줄들(_take_back 결과, 빈 줄은 None)을 새 쪽을 열어 차례대로 다시 놓는다 (R01-048, R07-021)."""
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

    def _heading_chain_above(self, last: int) -> list[int]:
        """쪽 끝 last줄 바로 위의 제목 사슬 줄 번호 — 제목과 그 사이 빈 줄 (R04-016, 12-28 W53).

        제목 사이에 빈 줄이 있는 사슬(가운데 제목 · 빈 줄 · cell-5 · cell-7)도 통째로 거둔다. 전에는 빈 줄 하나에서
        멈춰 위쪽 제목만 쪽 끝에 남았다. 맨 위 제목 위의 빈 줄은 남긴다. 사슬이 쪽 첫머리까지 닿으면(위에 본문이 없음)
        다 옮기면 빈 쪽이 되므로 바로 붙은 제목만 거둔다(전과 같음).
        """
        tags, top = self.page.tags, self.top_line()
        i, heads = last - 1, []
        while i >= top and (tags[i] == "blank" or tags[i].startswith("heading")):
            heads.append(i)
            i -= 1
        while heads and tags[heads[-1]] == "blank":
            heads.pop()
        if i < top:                                            # 위에 본문이 없음: 전과 같이 바로 붙은 제목만
            i, heads = last - 1, []
            if i > 0 and tags[i] == "blank" and tags[i - 1].startswith("heading"):
                heads.append(i)
                i -= 1
            while i > 0 and tags[i].startswith("heading"):
                heads.append(i)
                i -= 1
        return heads if any(tags[h].startswith("heading") for h in heads) else []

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
        ps = [p for p, _, _ in group]
        text = rejoin([p.content for p in ps], [p.joiner for p in ps], [p.split for p in ps])
        if text is None:
            raise ValueError(f"쪽 {self.page.number}: 다시 놓을 줄의 나눈 꼴 기록이 맞지 않음")
        first, start, tag = group[0]
        last = group[-1][0]
        if tag in BOX_LINES:                                 # 상자선은 새 자리의 줄 너비로 다시 긋는다
            self._draw_box_line(self.items[first.seq], first.seq)
            return
        before = len(self.placements)
        if tag.startswith("heading") and self.cfg.block(tag).align == "center":
            self._centered(text, tag, first.seq)
        else:
            runover = self.cfg.block(tag).runover if tag.startswith("heading") else start
            self._lines(text, start, runover, first.seq, first.part, tag)
        if len(self.placements) > before:                    # 덩어리 끝의 잇는 기록은 원래대로
            q = self.placements[-1]
            q.joiner, q.split = last.joiner, last.split


# ---- footnotes — 각주 — 원본 쪽 끝에 7칸 구분선과 함께 놓기 (R16-012~015·021, RC-081).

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


# ---- page_breaks — 원본 쪽 바뀜 — 쪽 바뀜 표시와 앞뒤 빈 줄, 번호 없는 쪽, 빈 원본 쪽 합치기 (R01-095~110·119, RC-082~088).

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
        self._ask_lost_page(m)                               # Q9: 아래 두 갈래에서 앞 번호가 사라지면 알림 (12-29)
        if self.page is None:
            self.mark, self.mark_has_text = m, False
            self.cont = 0
            return
        if self.at_top() and self.next < self.N:
            self.mark, self.mark_has_text = m, False
            self.relabel()
            return
        prev_after = self.prev_kind is not None and self.cfg.block(self.prev_kind).blank_after
        by_box = self.prev_kind in self.cfg.blank_by_indicator      # 상자선과 쪽 바뀜 표시 사이 빈 줄 (R07-006)
        if self.prev_kind == "footnote" and isinstance(nxt, Block):     # RC-087
            nf, fn = self.cfg.block(nxt.kind), self.cfg.block("footnote")
            start = nf.runover if nxt.cont else nf.first
            if nf.align != "center" and start in (fn.runover, fn.next_para_runover or fn.runover):
                prev_after = True            # 표시 뒤 본문이 주의 이월 칸과 같은 칸에서 시작하면 표시 앞 빈 줄
        nxt_kind = nxt.kind if isinstance(nxt, Block) else None
        # 이어지는 단락의 뒷부분은 새 서식의 시작이 아니므로 표시 뒤 빈 줄을 요구하지 않음 (R01-097·099, §1.11.3 a·c, 12-21 다시 놓아 보기)
        next_before = nxt_kind is not None and not nxt.cont and self.cfg.block(nxt_kind).blank_before and (
            not self.prev_kind or self._wants_blank(self.prev_kind, nxt_kind, nxt.list_start))  # R08-012·014
        next_before = next_before or nxt_kind in self.cfg.blank_by_indicator                    # R07-006
        blank_before = (prev_after and not next_before) or by_box   # R01-098~100: 둘 다면 뒤에만 (상자선 뒤는 늘, R07-006)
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

    def _ask_lost_page(self, m: PageMark) -> None:
        """본문 없는 번호 있는 원본 쪽 바로 뒤에 번호 없는 쪽이 문서·점자 쪽 첫머리에 오면 앞 번호가 점자에 나오지 않는다
        (전수 검사 B·②′). 표시 방법은 점역 전문가 질문 Q9 답을 기다리므로 점자는 그대로 두고, 그 자리를 사람이 보게
        PAGE_COUNT_MISMATCH(asks)로 알린다 (12-29 사용자 결정 — 12-22 「알림도 그대로」를 바꿈)."""
        prev = self.mark
        if m.kind != "unnumbered" or prev is None or self.mark_has_text or prev.kind == "unnumbered" or not prev.first:
            return
        if not (self.page is None or (self.at_top() and self.next < self.N)):
            return                                           # 쪽 가운데는 쪽 바뀜 표시가 나오므로 사라지지 않음
        label = prev.first + (f"-{prev.last}" if prev.kind in ("combined", "facing") and prev.last else "")
        self.alerts.add("PAGE_COUNT_MISMATCH", f"원본 쪽 {label}", ("R01-119", "R01-106"),
                        "본문 없는 원본 쪽 뒤에 번호 없는 쪽이 와서 그 번호와 쪽 바뀜 표시가 점자에 나오지 않음"
                        " — 표시 방법 확인 필요(점역 전문가 질문 Q9)")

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


# ---- placing — 줄 놓기 — 가운데 정렬 줄과 보통 블록 줄 (줄 만들기를 부르는 곳, R01-067·071·088, R04-022·023).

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
            if cap < 1 <= self.C - 2 * self.MB:
                # 좁은 지면에서 쪽 번호 자리(1줄 원본 쪽 번호·마지막 줄 점자 쪽 번호)에 가운데 글 칸이 없음 → 다음 줄 (12-29 W52)
                if li == 0 and self.page.print_label and self.page.tags[0] != "running_head":
                    self._label_only_line()
                else:
                    self._blank()
                continue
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
                self._label_only_line()                       # 12-29 W52: 시작 칸이 번호 자리에 걸림 → 2줄부터
                continue
            if li == self.N - 1 and li > 0 and start > self.width(li):
                # 좁은 지면에서 점자 쪽 번호가 있는 마지막 줄에 시작 칸이 모자람: 그 줄은 비우고 다음 쪽으로 (12-29 W52)
                skipped += 1
                self._put("", "blank")
                continue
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


# ---- tables (쪽에 놓기) — 표 — 칸 표와 목록형 (11장, 12-24 /expand-scope 표 1단계, 사용자 결정).
#
# 병합 없는 단순 표만 놓는다. 줄 너비에 칸 표가 들어가면 칸 표(§11.2·11.4·11.5·11.6), 아니면 목록형(§11.16, R11-148·176).
# 상자 선 없이 앞뒤 빈 줄(R11-009·011), 전사자 주는 설정의 고정 문장을 ⠈⠨⠣ … ⠈⠨⠜로 감싸 7-5(R11-083·186·190).
#
# - layout_table: IR 표 + 칸 점자 → TableBlock (서식을 고르고 줄에 놓을 조각을 만든다, run ②)
# - Tables: 쪽 채우기 믹스인 — TableBlock을 쪽에 놓는다
#
# 조각(pieces)은 쪽에 놓는 점역 결과 덩어리다(점자 보존 검사의 원래 점자). 칸 표는 칸 하나가 조각 하나, 목록형은
# 「열 제목: 항목」 줄 하나가 조각 하나다(열 제목과 쌍점은 번역기가 「제목:」을 점역한 것). 안내점·구분선·전사자 주
# 표시는 엔진이 만드는 점자다.

class Tables(FillerBase):
    """표 놓기 (R11-009·018·019·049·050·061·188·189)."""

    def table(self, b: TableBlock, seq: int) -> None:
        """표 하나를 놓는다: 앞 빈 줄, 전사자 주(7-5)와 빈 줄, 칸 표나 목록형. 한 쪽에 들어가면 쪽을 넘기지 않는다(R11-018)."""
        t = self.cfg.table
        total = self._table_total(b)
        fresh = self.N - (1 if self.rh else 0) - 1               # 새 쪽에 쓸 줄 (마지막 줄은 쪽 번호로 짧아 빼고 셈)
        after_heading = (self.prev_kind or "").startswith("heading")
        if not self.at_top() and total + 1 > self.room() and total <= fresh and not after_heading:
            self.open_page()                                       # 표는 가능하면 한 점자 쪽에 (R11-018)
            # 바로 앞 제목 뒤에서는 넘기지 않는다 — 넘길 수 있으면 제목 붙들기가 제목째 옮겼다 (R04-016, 12-29)
        elif (b.note is not None and not self.at_top() and not after_heading
              and not self._table_start_fits(b, self.next + 1) and self._table_start_fits(b, 1 if self.rh else 0)):
            self.open_page()                 # 쪽을 넘기는 긴 표: 전사자 주만 쪽 끝에 남기지 않고 첫 행과 함께 (R11-018, 12-29)
        else:
            self._blank_before("table")      # 제목 뒤 단 자료도 빈 줄 하나 (R04-028·037, RC-020·025, Example 4-10)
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

    def _table_total(self, b: TableBlock) -> int:
        """표가 차지할 줄 수 어림 (전사자 주와 그 뒤 빈 줄 포함, 앞 빈 줄 제외)."""
        t = self.cfg.table
        pieces = [(b.pieces[b.note], t.note_first, t.note_runover)] if b.note is not None else []
        if b.fmt == "column":
            return self._count(pieces) + (1 if pieces else 0) + len(b.head) + sum(len(r) for r in b.rows)
        return self._count(pieces) + sum(self._count(self._row_pieces(b, r)) + 1 for r in b.listed)

    def _table_fits_whole(self, b: TableBlock, at: int) -> bool:
        """표 전체가 이 쪽 at 줄부터 들어가는가 — 마지막 줄(점자 쪽 번호 자리)의 칸 수까지 본다 (12-29).
        목록형은 행마다 줄 수를 어림하므로 마지막 줄은 쓰지 않는다고 본다."""
        if at + self._table_total(b) > self.N:
            return False
        t = self.cfg.table
        if b.note is not None:
            at += self._count([(b.pieces[b.note], t.note_first, t.note_runover)]) + 1
        if b.fmt == "column":
            return self._fits(b.head + [segs for row in b.rows for segs in row], at)
        return at + sum(self._count(self._row_pieces(b, r)) + 1 for r in b.listed) - 1 <= self.N - 1

    def _table_start_fits(self, b: TableBlock, at: int) -> bool:
        """긴 표의 첫머리(전사자 주, 칸 표는 열 제목 + 첫 행, 목록형은 첫 행)가 이 쪽 at 줄부터 들어가는가.
        표 놓기가 이것이 안 들어가면 쪽을 넘기므로(R11-019·188) 제목 붙들기가 같은 기준으로 본다 (12-29)."""
        t = self.cfg.table
        if b.note is not None:
            at += self._count([(b.pieces[b.note], t.note_first, t.note_runover)]) + 1
        if b.fmt == "column":
            return self._fits(b.head + (b.rows[0] if b.rows else []), at)
        return not b.listed or self._fits_here(self._row_pieces(b, b.listed[0]), at)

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
            if row == [[]]:                      # 빈 행(§11.5.4): 쪽 끝 · 마지막 줄에서는 두지 않음 (12-29)
                if self.next < self.N - 1:
                    self._put_segs([], seq, record=False)
                continue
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


# ---- filler — 쪽 채우기 입구 — 기능별 믹스인을 합친 Filler와 fill().

class _Filler(Body, Tables, Boxes, PageBreaks, Footnotes, Ending, Blanks, Placing, FillerBase):
    """쪽 채우는 일꾼. 상태는 FillerBase, 동작은 기능별 믹스인에 있습니다."""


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


# ---- __init__ — 쪽 채우기 (층 4, 할 일 1-8·3-1·3-3~3-6). 2차 기획서 4.5의 순서를 따릅니다.
#
# 1. 쪽을 열면 번호부터 정한다(원본 쪽 번호·이어지는 쪽 글자, 점자 쪽 번호).
# 2. 줄마다 쓸 칸 수를 계산한다(1줄: 원본 쪽 번호 자리, 25줄: 점자 쪽 번호 자리).
# 3. 블록 앞 빈 줄을 처리한다(설정의 빈 줄 우선순위, 쪽 끝 빈 줄 이월 R01-158).
# 4. 줄 만들기에 한 줄씩 요청한다.
# 5. page 블록을 만나면 쪽 바뀜 표시를 넣는다(R01-095~110).
# 6. 원본 쪽이 끝나기 전에 그 쪽의 각주를 놓는다(R16-012~015).
# 7. 25줄이 차면 다음 쪽을 연다.  8. 원고 끝에서 권 끝 문구를 놓는다(R01-042~049).
#
# 쪽 번호 문자열은 여기서 정하고(numbers), 1줄·25줄에 붙이는 일은 frame이 합니다.
#
# 구역 (규칙 영역별, 본문의 `# ---- 이름` 표시. symbols·items는 layout/blocks.py):
#
# | 구역 | 담은 것 |
# |---|---|
# | symbols | 엔진이 직접 만드는 점자 (쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구) |
# | items | 입력: Block · PageMark · BlankLine, build_blocks |
# | records | 출력: Page · Placement · FillResult |
# | balance | 긴 가운데 제목 고르게 나누기 (R04-023) |
# | state | FillerBase: 상태, 쪽 열기 · 번호 · 칸 수 · 줄 하나 놓기 |
# | placing | 가운데 줄 · 보통 블록 줄 (줄 만들기를 부름) |
# | blanks | 블록 사이 빈 줄, 빈 줄 문맥 전환 |
# | body | 블록 하나 놓기, 제목 붙들기 (R04-016) |
# | page_breaks | 쪽 바뀜 표시, 번호 없는 쪽, 빈 원본 쪽 합치기 |
# | footnotes | 각주 |
# | tables | 표: 칸 표·목록형 (11장, 12-24) |
# | boxes | 상자선: 쪽 너비로 긋기, 위 상자선 붙들기, 아래 상자선 앞 글 줄 (7장, 12-29) |
# | ending | 권 끝 문구, 줄 거둬 다시 놓기 (R01-048) |
# | filler | 믹스인을 합친 _Filler와 fill() |
#
# 바깥에서는 이 모듈 이름으로 씁니다(예: paginator.fill, paginator.Block — Block 등 블록 이름도 여기서 보임).

__all__ = [
    "FOOTNOTE_SEPARATOR", "INDICATOR", "TERMINATION",
    "BlankLine", "Block", "FillResult", "Item", "Page", "PageMark", "Placement",
    "build_blocks", "end_statement", "fill", "merge_empty_pages",
]

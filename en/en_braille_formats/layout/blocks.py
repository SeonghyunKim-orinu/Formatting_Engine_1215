"""[층 3] 블록 — 쪽 채우기에 넣을 블록 목록과 서식 기호 (옛 layout/paginator/items·symbols).

블록 종류·빈 줄 항목·원본 쪽 표시(Item)를 만들고(build_blocks), 종결선·쪽 바뀜 표시·각주 구분선 기호를 둔다."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from . import numbers
from .. import ir
from ..alerts import Alerts
from ..brf import BLANK, to_unicode
from ..config import Config
from .braille_text import Translation
from .lines import Line, make_line


# ---- symbols — 엔진이 직접 만드는 점자 — 쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구 (R01-042~049·095, R16-013, §1.5).
#
# 엔진 규칙: 엔진이 만드는 점자는 이것들과 쪽 번호(numbers), 나눈 꼴의 ⠤, 상자선(설정 blocks.box_*.line)뿐입니다.

INDICATOR = "⠤"                                   # 쪽 바뀜 표시 칸 (점 3-6)
FOOTNOTE_SEPARATOR = to_unicode('"333333')       # 각주 구분선 7칸 (R16-013)
TERMINATION = to_unicode('"' + "3" * 12)          # 종결선: 점 5 + 점 2-5 열두 칸 (§1.5)
_END_OF_VOLUME = (to_unicode("@.<,5d ( ,volume "), to_unicode("@.>"))   # R01-042
_THE_END = to_unicode("@.<,! ,5d@.>")                                     # R01-043


def end_statement(cfg: Config) -> str:
    """권 끝 문구 점자 (R01-042~049). 무엇을 낼지는 설정 — E-3은 정하지 않음."""
    if cfg.end_statement == "the_end":
        return _THE_END
    return _END_OF_VOLUME[0] + numbers.number(cfg.volume_number) + _END_OF_VOLUME[1]


# ---- items — 쪽 채우기의 입력 — 블록 · 원본 쪽 표시 · 빈 줄, IR + 점역 결과 → 블록 목록 (run ②).

@dataclass
class Block:
    """쪽 채우기에 넘기는 블록 하나. kind는 설정의 블록 서식 종류."""

    kind: str
    braille: str
    index: int = -1                 # IR body 번호 (알림 위치)
    cont: bool = False              # 앞 원본 쪽에서 이어지는 단락: 첫 줄도 이월 칸
    footnote_paras: tuple[str, ...] = ()   # 각주의 둘째 단락부터 (5-3)
    list_start: bool = False        # 목록의 첫 항목: 앞 목록과 사이에 빈 줄 (R08-011)
    glue: bool = False              # 다음 블록과 사이에 빈 줄을 두지 않음 — 상자에 딸린 제목·전사자 주 (R07-009, R04-019)
    lead: str = ""                  # 여는 상자선 앞머리 — 상자 색 전사자 주 (R07-037·038)
    ref: int = -1                   # 이어짐 전사자 주가 가리키는 앞 단락의 IR 번호 (R07-023, §3.3.3)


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


_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}

# 상자선 블록 종류 (7장, 12-29). 점자(braille)는 설정 blocks.<종류>.line 한 칸 — 쪽 채우기가 줄 너비만큼 긋고
# 그은 줄로 바꿔 둔다(점자 보존·왕복 검증이 쪽에 놓인 줄과 견준다).
BOX_TOPS = ("box_top", "box_outer_top")
BOX_BOTTOMS = ("box_bottom", "box_outer_bottom")
BOX_LINES = BOX_TOPS + BOX_BOTTOMS


def _box_colors(items: list[Item], colors: dict[int, tuple[str, str]]) -> None:
    """상자 색 (R07-036~038): 문서의 상자 색이 서로 다를 때만(색 없는 상자도 하나의 값으로 셈) 색 있는 여는 상자선 앞에
    전사자 주로 색 이름을 둔다. 모든 상자가 같은 색이면 밝히지 않는다. colors: id(위 상자선 블록) → (원문 색, 점자)."""
    tops = [it for it in items if isinstance(it, Block) and it.kind in BOX_TOPS]
    if len({colors.get(id(t), ("",))[0].strip().lower() for t in tops}) < 2:
        return
    for t in tops:
        if id(t) in colors:
            t.lead = TN_OPEN + colors[id(t)][1] + TN_CLOSE


def _continuity(body) -> tuple[dict[int, int], dict[int, int]]:
    """인쇄 한 쪽 넘는 상자가 끊은 단락 (§7.3.6, §3.3.3 — R07-022·023): cont 단락의 앞 조각과의 사이에 상자가 끼면
    (앞 단락 번호 → cont 번호)와 (cont 바로 앞 page 번호 → 앞 단락 번호)."""
    before: dict[int, int] = {}
    after: dict[int, int] = {}
    for i, node in enumerate(body):
        if isinstance(node, ir.Para) and node.cont:
            head = ir.cont_head(body, i)
            if head and head[1]:
                before[head[0]] = i
                after[i - 1] = head[0]
    return before, after


def _page_text(node: ir.Page) -> str | None:
    """이어짐 전사자 주에 쓸 인쇄 쪽 번호 글 (결합·마주 보는 쪽은 22-23). 번호 없는 쪽이면 None."""
    if node.kind == "unnumbered" or not node.n:
        return None
    return f"{node.n}-{node.last}" if node.kind in ("combined", "facing") and node.last else node.n


def _settle_boxes(items: list[Item], cfg: Config) -> None:
    """상자선 짝 맞추기 (R07-003·040). 안에 놓을 블록이 없는 상자(그림·빈 문맥 전환뿐 등)는 상자선을 빼고,
    안에 상자가 남은 바깥 상자는 ⠿ 경계(box_outer_*)로 바꾼다. 기호는 설정의 line."""
    stack: list[list] = []                    # [위 상자선 자리, 안에 블록이 있는가, 안에 상자가 있는가]
    drop: set[int] = set()
    for k, it in enumerate(items):
        if not isinstance(it, Block):
            continue
        if it.kind == "box_top":
            stack.append([k, False, False])
        elif it.kind == "box_bottom":
            top, content, inner = stack.pop()
            if not content:
                drop |= {top, k}
                continue
            if inner:
                items[top].kind, it.kind = "box_outer_top", "box_outer_bottom"
            if stack:
                stack[-1][1] = stack[-1][2] = True
        elif it.kind != "footnote" and stack:
            stack[-1][1] = True
    items[:] = [it for k, it in enumerate(items) if k not in drop]
    for it in items:
        if isinstance(it, Block) and it.kind in BOX_LINES:
            it.braille = to_unicode(cfg.block(it.kind).line or "")


def _page_value(n: str | None) -> tuple[str, int] | None:
    """원본 쪽 번호 → (종류, 값). 아라비아 숫자와 로마 숫자만 비교한다. 그 밖(문자·숫자 조합 등)은 None."""
    if not n:
        return None
    if n.isdigit():
        return "arabic", int(n)
    low = n.lower()
    if all(c in _ROMAN for c in low):
        vals = [_ROMAN[c] for c in low]
        return "roman", sum(-v if k + 1 < len(vals) and v < vals[k + 1] else v for k, v in enumerate(vals))
    return None


def _check_order(prev, node: ir.Page, alerts: Alerts):
    """원본 쪽 번호가 거꾸로 가거나 되풀이되면 묻는다 (12-17 P2, PAGE_COUNT_MISMATCH). 다음 비교용 값을 돌려준다.

    같은 종류(아라비아·로마)끼리만 비교한다 — 앞부분 로마 숫자 뒤 본문 1쪽은 정상. 결합·마주 보는 쪽은 끝 번호로.
    """
    cur = _page_value(node.n)
    if cur is None:
        return prev
    if prev is not None and prev[0] == cur[0] and cur[1] <= prev[1]:
        how = "되풀이됨" if cur[1] == prev[1] else "거꾸로 감"
        alerts.add("PAGE_COUNT_MISMATCH", f"원본 쪽 {node.n}", ("R01-092",),
                   f"원본 쪽 번호가 {how} ({prev[2]} → {node.n}) — 원고 쪽 번호를 사람이 확인해야 함")
    last = _page_value(node.last) if node.kind in ("combined", "facing") and node.last else None
    end = last if last is not None and last[0] == cur[0] else cur
    return (end[0], end[1], node.last if end is last else node.n)


def _check_label_words(node: ir.Page, i: int, alerts: Alerts) -> None:
    """쪽 번호 표기를 인쇄와 다르게 쓰면 알린다 — 전사자 주는 1차 범위 밖이라 사람이 적도록 PAGE_LABEL_CHANGED (12-21 사용자 결정).

    앞 낱말을 대문자 한 글자로(Reference 1 → R1, R01-125 §1.13.1 d), 인쇄 하이픈을 뺌(6-12 → #f#ab, R01-124 §1.13.1 c).
    """
    for n in (node.n, node.last):
        if n and numbers.word_letter(n) != n:
            alerts.add("PAGE_LABEL_CHANGED", f"블록 {i}", ("R01-125",),
                       f"원본 쪽 번호 {n!r} → {numbers.word_letter(n)!r}: 앞 낱말을 대문자 한 글자로 바꿈 — 전사자 주 쪽에 적어야 함")
        if n and numbers.omitted_hyphen(n):
            alerts.add("PAGE_LABEL_CHANGED", f"블록 {i}", ("R01-124",),
                       f"원본 쪽 번호 {n!r}: 인쇄 하이픈을 점자에서 뺌 — 전사자 주에 적어야 함")


def _check_label_room(node: ir.Page, cfg: Config) -> None:
    """원본 쪽 번호가 점자 한 줄에 들어가는지 (12-17 P3, R01-094). 1줄에 본문 자리가 모자라면 쪽 채우기가 1줄에
    번호만 두고 본문을 2줄부터 쓴다(12-29 W52). 이어지는 쪽 글자(a·b)까지 붙여도 한 줄보다 길면 쪽을 만들 수
    없으므로 원인을 말하는 ValueError."""
    if node.kind == "unnumbered" or not node.n:
        return
    label = numbers.print_label(node.n, node.last if node.kind in ("combined", "facing") else None)
    if len(label) + 1 > cfg.cells_per_line:
        raise ValueError(f"원본 쪽 번호가 너무 깁니다: {node.n!r}는 점자 {len(label)}칸이라 이어지는 쪽 글자까지 "
                         f"1줄({cfg.cells_per_line}칸)에 들어가지 않음 (R01-094) — 원고의 쪽 번호를 확인해야 함")


# ---- 점역자 주 (ueb-api transcriber_notes, 12-29) — 「점자 도서 제작 엔진이 맡을 점역자 주」 문서의 배치 기준.
# 변환 엔진은 설명이 필요한 점자를 썼다는 사실만 알리고, 어디에 둘지는 이 엔진이 정한다. 권 구분이 아직 없어 문서 = 한 권.
APPENDIX_G = frozenset({"symbol", "shape", "arrow", "typeform"})   # 부록 G 기호: 횟수와 관계없이 기호 목록 (Formats 2.5.1)
NONTECH_ONLY = frozenset({"arrow", "shape"})                       # 기술 자료가 아닐 때만 설명 (UEB 3.2.1·3.22.1)
MENTION = "⠨⠿"                                                      # 점자 기호를 가리킬 때 앞에 (UEB 3.13.1)


def plan_notes(notes: list[dict], technical: bool) -> tuple[list[dict], dict[int, list[dict]]]:
    """알림 → (기호 목록 special_symbols, 블록마다 본문 주석). (kind, print, braille)가 같은 항목은 하나로 센다.

    - 부록 G 종류: 기호 목록에 넣고, 문서에 한 번만 나오면 그 자리 주석도 (Formats 부록 G · 3.3.1을 둘 다 지킴).
    - 그 밖: 한 번이면 그 자리 주석, 두 번 이상이면 기호 목록.
    - 화살표·도형: 기술 자료(meta.technical)면 설명하지 않음. 그 밖의 conditional은 조건을 엔진이 알 수 없어 목록에만.
    - 표제·running head 안의 것은 주석을 둘 자리가 없어 목록에만.
    """
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for n in notes:
        if technical and n["kind"] in NONTECH_ONLY:
            continue
        groups.setdefault((n["kind"], n["print"], n["braille"]), []).append(n)
    symbols, inline = [], {}
    for (kind, prt, braille), ns in groups.items():
        first = ns[0]
        once = len(ns) == 1 and first["block"] is not None and first["requirement"] == "always"
        if kind in APPENDIX_G or not once:
            symbols.append({"kind": kind, "print": prt, "braille": braille, "clause": first["clause"],
                            "requirement": first["requirement"], "count": len(ns), "first": first["where"]})
        if once:
            inline.setdefault(first["block"], []).append(first)
    return symbols, inline


def note_text(note: dict, cfg: Config, note_tr: Callable[[list[str]], list[str]]) -> str:
    """본문 주석 점자: ⠈⠨⠣ + ⠨⠿ + 쓴 점자 + 빈칸 + 설정 문장(점역) + ⠈⠨⠜."""
    words = note_tr([cfg.tnotes.sentence.format(what=cfg.tnotes.words(note["print"]))])[0]
    return TN_OPEN + MENTION + note["braille"] + BLANK + words + TN_CLOSE


def build_blocks(doc: ir.Document, tr: Translation, cfg: Config, alerts: Alerts,
                 note_tr: Callable[[list[str]], list[str]] | None = None,
                 notes_inline: dict[int, list[str]] | None = None) -> list[Item]:
    """IR과 점역 결과로 쪽 채우기 블록 목록을 만든다 (run ②). note_tr: 표의 전사자 주·열 제목(쌍점) 점역 (12-24 표).
    notes_inline: 블록 번호 → 그 블록 앞에 둘 점역자 주 점자 (transcriber_notes.mode = engine, 12-29)."""
    items: list[Item] = []
    paras = [n for n in doc.body if isinstance(n, ir.Para)]
    all_blocked = bool(paras) and all(p.style == "blocked" for p in paras)
    if all_blocked:
        alerts.add("BLOCK_TO_INDENTED", "문서 전체", ("R01-082",), "원고 전체가 블록 단락이라 들여쓴 단락(3-1)으로 바꿈")
    prev: tuple[str, int, str] | None = None            # (번호 종류, 값, 번호) — 앞 원본 쪽
    heads = cfg.heading_kinds([n.level for n in doc.body if isinstance(n, ir.Heading)]
                              + [n.level for n in doc.body if isinstance(n, ir.BoxText) and n.role == "title"])   # W44
    colors: dict[int, tuple[str, str]] = {}
    cont_before, cont_after = _continuity(doc.body) if note_tr is not None else ({}, {})
    for i, node in enumerate(doc.body):
        t = tr.nodes.get(i)
        for text in (notes_inline or {}).get(i, ()):     # 점역자 주는 그 내용 앞 별도 문단 7-5 (Formats 3.2.2)
            items.append(Block("transcriber_note", text, -1))            # 엔진이 만든 블록
        _add_box_node(items, node, i, t, heads, colors)
        if isinstance(node, ir.Page):
            items.append(PageMark(node.n, node.last, node.kind, i))
            prev = _check_order(prev, node, alerts)
            _check_label_room(node, cfg)
            _check_label_words(node, i, alerts)
        elif isinstance(node, ir.Para):
            style = "indented" if all_blocked else node.style
            items.append(Block("para_" + style, t.units[0], i, cont=node.cont))
        elif isinstance(node, ir.Heading):
            items.append(Block(heads[node.level], t.units[0], i))
        elif isinstance(node, ir.List):
            if any(it.level > 1 for it in node.items):
                alerts.add("NESTED_LIST", f"블록 {i}", ("R08-009",), "2단계 이상 목록을 1단계로 냄")
            items.extend(Block("list_item", u, i, list_start=k == 0) for k, u in enumerate(t.units))
        elif isinstance(node, ir.Footnote):
            items.append(Block("footnote", t.units[0], i, footnote_paras=tuple(t.units[1:])))
        elif isinstance(node, ir.Break):
            if node.kind == "termination":
                # 종결선은 가운데 한 덩이(R01-026) — 가운데 양옆 빈칸을 뺀 줄보다 길면(12~16칸 좁은 지면) 그 길이로 줄인다.
                # 나누면 하이픈이 끼어 종결선으로 읽히지 않는다 (12-29 마무리)
                room = max(2, cfg.cells_per_line - 2 * cfg.min_blank_before_number)
                items.append(Block("termination", TERMINATION[:room], i))
            elif node.symbol:
                items.append(Block("context_break", t.units[0], i))
            else:
                items.append(BlankLine(i))
        elif isinstance(node, ir.Table):
            if not node.rows:                   # 병합 칸·표 속 표·그림 등 — 리더가 rows를 주지 않은 표
                alerts.add("TABLE_SKIPPED", f"블록 {i}", (), "병합 칸·표 속 표·그림이 든 표는 아직 배치하지 않음")
                continue
            tb = layout_table(node, t.units, i, cfg, note_tr, alerts)   # 단순 표 (12-24 /expand-scope 표)
            if tb is not None:
                items.append(tb)
        elif isinstance(node, ir.Image):
            alerts.add("IMAGE_SKIPPED", f"블록 {i}", (), "원고의 그림을 배치하지 않음 (C-9)")
        if i in cont_before:                      # 끊긴 단락 끝, 다음 쪽 바뀜 표시 앞 (R07-022, §3.3.3)
            page = _page_text(doc.body[cont_before[i] - 1])
            if page is not None:
                text = note_tr([f"{cfg.notes[0]} {page}."])[0]
                items.append(Block("cont_note_before", TN_OPEN + text + TN_CLOSE, -1))   # 엔진이 만든 블록 (추적)
        if i in cont_after:                       # cont 단락이 다시 시작하는 쪽 바뀜 표시 바로 뒤 (Example 3-4, R07-023)
            sent = note_tr([cfg.notes[1]])[0]     # 쪽 번호·이어지는 쪽 글자는 쪽 채우기가 붙인다
            items.append(Block("cont_note_after", sent, -1, ref=cont_after[i]))
    _settle_boxes(items, cfg)
    _box_colors(items, colors)
    return items


def _add_box_node(items: list[Item], node, i: int, t, heads: dict[int, str], colors: dict[int, tuple[str, str]]) -> None:
    """상자선·상자에 딸린 글 블록 (7장). 그 밖의 노드는 아무것도 하지 않는다."""
    if isinstance(node, ir.BoxLine):
        b = Block("box_" + node.edge, "", i)
        if node.color and t is not None:
            colors[id(b)] = (node.color, t.units[0])
        items.append(b)
    elif isinstance(node, ir.BoxText):
        if node.role == "title":                  # 딸린 제목: 제목 서식, 위 상자선과 사이 빈 줄 없음 (R07-009, R04-019)
            items.append(Block(heads[node.level], t.units[0], i, glue=True))
        elif node.role == "note":                 # 상자 앞 전사자 주 7-5 (§7.4.1 c·d, §7.6.1)
            items.append(Block("box_note", TN_OPEN + t.units[0] + TN_CLOSE, i, glue=True))
        else:                                     # 캡션·출처: 아래 상자선 바로 아래 (R07-009, §9.5.3)
            items.append(Block("box_caption", t.units[0], i))


# ---- tables (블록 만들기) — 표 — 칸 표와 목록형 (11장, 12-24 /expand-scope 표 1단계, 사용자 결정).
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


def _widths(cols: list[list[str]], heads: list[str], cfg: Config,
            lead: list[tuple[int, int]] | None = None) -> list[int] | None:
    """칸 표의 열 너비. 열 너비는 가장 넓은 항목(R11-007), 줄 너비를 넘으면 2줄 이내에서 좁힌다(R11-067). 안 되면 None.

    좁히는 차례(제안한 기본값): 가장 넓은 열부터 한 칸씩(같으면 오른쪽 열부터), 그 열의 모든 칸·열 제목이 2줄 안에
    낱말을 나누지 않고 들어가는 동안만.
    """
    t = cfg.table
    run = 1 + t.entry_runover
    lead = lead or [(1, run)] * len(cols[0])        # 첫 열(행 제목) 칸마다 (시작 칸, 이월 칸) — 행 하위 제목은 다름 (R11-053)

    def ok(c: int, w: int) -> bool:
        if w < 1:
            return False
        if heads[c] and _wrap(heads[c], w, 1, 1, t.max_lines) is None:
            return False
        if c == 0:
            return all(not x or _wrap(x, w, f, r, t.max_lines) is not None for x, (f, r) in zip(cols[0], lead))
        return all(not x or _wrap(x, w, 1, run, t.max_lines) is not None for x in cols[c])

    w = [max([len(heads[c]), 1] + [len(x) + (lead[k][0] - 1 if c == 0 else 0) for k, x in enumerate(cols[c])])
         for c in range(len(cols))]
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
    if node.header_rows is not None and node.header_rows > 2:
        alerts.add("TABLE_SKIPPED", f"블록 {index}", ("R11-044",), "열 제목이 세 행 이상인 표는 아직 놓지 않음")
        return None
    if not node.header_rows:
        alerts.add("TABLE_REFORMATTED", f"블록 {index}", ("R11-037",),
                   "원고에 열 제목 행 표시가 없어 첫 행을 열 제목으로 봄 — 인쇄본과 대조 필요")
    it = iter(units)
    cells = [[[next(it) for _ in ir.cell_paras(c)] for c in row] for row in node.rows]
    primary: list[tuple[int, int, list[str]]] = []   # 복합 표 상위 열 제목 (열, 아우르는 열 수, 점자 단위)
    if node.header_rows == 2:
        # 두 행 열 제목 (12-29): 상위 열 제목(spans > 1)은 따로 두고, 그 밖의 열은 위아래를 이어 한 제목(2줄 이내, §11.4.1·11.4.3)
        under = set()
        for c, v in enumerate(node.spans[0] if node.spans else ()):
            if v > 1:
                primary.append((c, v, cells[0][c]))
                under.update(range(c, c + v))
        cells = [[b if c in under else a + b for c, (a, b) in enumerate(zip(cells[0], cells[1]))]] + cells[2:]
        node = ir.Table(raw=node.raw, rows=(tuple(b if c in under else "\n".join(x for x in (a, b) if x.strip())
                                                  for c, (a, b) in enumerate(zip(node.rows[0], node.rows[1]))),)
                        + node.rows[2:], header_rows=1)
    heads = [_cell(c) for c in cells[0]]
    body = cells[1:]
    n = len(heads)
    multi = any(len(c) > 1 for row in body for c in row)
    lead = _lead_formats(body, cfg)
    widths = None if multi else _widths([[_cell(row[c]) for row in body] for c in range(n)], heads, cfg,
                                        [(f, r) for f, r, _ in lead])
    if widths is not None:
        block = _column(node, cells, widths, index, cfg, note_tr, primary)
        if block is not None:
            if any(kind == "group" for _, _, kind in lead):
                alerts.add("TABLE_REFORMATTED", f"블록 {index}", ("R11-053",),
                           "첫 칸에만 글이 있는 행을 행 하위 제목을 묶는 주 행 제목(1-5, 아래 행 3-5)으로 봄 — 인쇄본과 대조 필요")
            return block
    if primary:                                      # 복합 표는 목록형으로 바꾸지 않는다 (상위 제목을 옮길 곳이 없음)
        alerts.add("TABLE_SKIPPED", f"블록 {index}", ("R11-044",),
                   "복합 표(상위 열 제목)가 줄 너비에 들어가지 않아 놓지 않음")
        return None
    alerts.add("TABLE_REFORMATTED", f"블록 {index}", ("R11-176", "R11-190"),
               "칸 표가 줄 너비에 들어가지 않아 목록형으로 바꿈 (전사자 주를 넣음) — 서식 선택은 사람이 확인(R11-002)")
    return _listed(node, cells, index, cfg, note_tr)


def _lead_formats(body: list[list[list[str]]], cfg: Config) -> list[tuple[int, int, str]]:
    """본문 행마다 (행 제목 시작 칸, 이월 칸, 종류). 종류: row 보통 · group 행 하위 제목을 묶는 주 행 제목(첫 칸에만 글) ·
    sub 그 아래 행 · blank 빈 행(인쇄의 빈 줄, §11.5.4 · R11-063).
    주 행 제목이 하나라도 있으면 주 행 제목 1-5, 그 아래 행 3-5 (§11.5.1 b · R11-053, Sample 11-3). 없으면 모두 1-3 (12-29)."""
    run = 1 + cfg.table.entry_runover
    only = [bool(row[0]) and not any(row[1:]) for row in body]
    kinds = []
    for k, row in enumerate(body):
        if not any(row):
            kinds.append("blank")
        # 첫 칸에만 글이 있는 행은 빈 항목일 수도 있어(Sample 11-10 · 11-11), 열이 셋 이상이고 바로 뒤가 보통 행일 때만
        # 주 행 제목으로 본다 — 사람이 대조하게 TABLE_REFORMATTED (layout_table)
        elif len(row) >= 3 and only[k] and k + 1 < len(body) and any(body[k + 1]) and not only[k + 1]:
            kinds.append("group")
        else:
            kinds.append("row")
    out, seen = [], False
    for k in kinds:
        if k == "group":
            seen = True
            out.append((1, 5, "group"))
        elif k == "row" and seen:
            out.append((3, 5, "sub"))
        else:
            out.append((1, run, k))
    return out


def _note(texts: list[str], note_tr: NoteTranslate) -> str:
    """설정의 전사자 주 문장들을 점역해 전사자 주 표시로 감싼다."""
    return TN_OPEN + BLANK.join(note_tr(texts)) + TN_CLOSE


def _column(node: ir.Table, cells: list[list[list[str]]], widths: list[int], index: int, cfg: Config,
            note_tr: NoteTranslate, primary: list[tuple[int, int, list[str]]] | None = None) -> TableBlock | None:
    """칸 표 (§11.2·11.4·11.5·11.6). 열 시작 = 앞 열 끝 + 2칸(R11-006), 열 제목은 아래로 맞춰 같은 줄에서 끝나고
    (R11-041) 이월도 열 왼쪽(R11-040), 칸 글 이월은 열보다 2칸 오른쪽(R11-068), 모든 칸은 행 제목이 끝나는 줄에서 시작
    (R11-057·070). 빈 칸은 열 너비 전체 안내점(R11-082)과 전사자 주(R11-083)."""
    t = cfg.table
    starts = [0]
    for w in widths[:-1]:
        starts.append(starts[-1] + w + t.column_gap)
    pieces: list[str] = []
    note = None
    lead = _lead_formats(cells[1:], cfg)
    if any(not c for row, (_, _, kind) in zip(cells[1:], lead) if kind in ("row", "sub") for c in row):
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

    pre = _primary_heads(primary or [], starts, widths, pieces, cfg)
    if pre is None:
        return None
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
    head = pre + head
    def guide(seg, c: int):
        """칸 글 뒤 열 너비를 안내점으로 채우는 조각 — 빈칸 1칸 뒤 점 5 두 개 이상, 모자라면 없음 (R11-074·075)."""
        end = seg[0] + len(seg[1])
        fill = starts[c] + widths[c] - end - 1
        return [(end + 1, GUIDE * fill, "", None, -1)] if fill >= 2 and seg[4] >= 0 else []

    rows = []
    for row, (first, runover, kind) in zip(cells[1:], lead):
        if kind == "blank":
            rows.append([[]])                            # 인쇄의 빈 줄 → 표 안 빈 줄 (§11.5.4, R11-063)
            continue
        head_segs = put(row[0], 0, first, runover, t.max_lines)
        if kind == "group":                              # 주 행 제목: 그 줄에 다른 칸·안내점 없음 (Sample 11-3)
            rows.append([[seg] for seg in head_segs])
            continue
        e0 = len(head_segs) - 1
        lines: list[list] = [[] for _ in range(len(head_segs))]
        for j, seg in enumerate(head_segs):
            lines[j].append(seg)
        if len(row) > 1:
            lines[e0] += guide(head_segs[-1], 0)         # 행 제목(넘김 줄이면 그 끝 줄) 뒤 (R11-055·058)
        for c in range(1, len(row)):
            segs = put(row[c], c, 1, 1 + t.entry_runover, t.max_lines)
            for j, seg in enumerate(segs):
                while len(lines) <= e0 + j:
                    lines.append([])
                lines[e0 + j].append(seg)
            if c < len(row) - 1 and segs:                # 다음 열로 잇는 첫 줄 뒤만 — 마지막 열 · 넘김 줄 뒤에는 없음 (R11-076)
                lines[e0] += guide(segs[0], c)
        rows.append(lines)
    first = pieces[1 if note is not None else 0] if len(pieces) > (1 if note is not None else 0) else ""
    return TableBlock("table", first, index, fmt="column", pieces=tuple(pieces), note=note, head=head, rows=rows)


def _primary_heads(primary: list[tuple[int, int, list[str]]], starts: list[int], widths: list[int],
                   pieces: list[str], cfg: Config) -> list[list] | None:
    """복합 표 상위 열 제목 줄들과 그 구분선 (§11.4.3, R11-044~046). 상위 제목은 아우르는 첫 열 왼쪽에 맞추고(2줄 이내,
    아래로 맞춤), 구분선은 그 왼쪽에서 마지막 하위 열 오른쪽 끝까지 — 상위 제목이 더 넓으면 그 너비. 상위 제목은 다음
    상위 제목 앞 2칸(없으면 줄 끝)까지 쓸 수 있고, 들어가지 않으면 None (12-29)."""
    if not primary:
        return []
    t = cfg.table
    groups = []
    for n, (c, v, units) in enumerate(primary):
        gw = starts[c + v - 1] + widths[c + v - 1] - starts[c]
        end = starts[primary[n + 1][0]] - t.column_gap if n + 1 < len(primary) else cfg.cells_per_line
        k = len(pieces)
        pieces.append(_cell(units))
        lines = _wrap(pieces[k], end - starts[c], 1, 1, t.max_lines)
        if not lines:
            return None
        segs = [(starts[c] + len(ln.text) - len(ln.text.lstrip(BLANK)), ln.text.lstrip(BLANK), ln.joiner, ln, k)
                for ln in lines]
        groups.append((c, max([gw] + [len(s[1]) for s in segs]), segs))
    h = max(len(s) for _, _, s in groups)
    block: list[list] = [[] for _ in range(h)]
    for _, _, segs in groups:
        for j, seg in enumerate(segs):
            block[h - len(segs) + j].append(seg)
    block.append([(starts[c], SEP_START + SEP * (w - 1), "", None, -1) for c, w, _ in groups])   # R11-045·046
    return block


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
        if not any(row):                                 # 빈 행은 목록형에 항목이 없음 (12-29)
            continue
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

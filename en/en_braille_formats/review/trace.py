"""[층 5] 추적 — 결과 쪽의 칸 → 블록 점자 위치 → 원문 낱말·문장 (12-18 확인 대시보드).

서식 동작에는 끼지 않고, 쪽 채우기의 줄 기록(Placement, 점자 보존 검사와 같은 근거)을 읽기만 합니다.

- 블록·단락마다 줄 기록을 차례로 따라가며 블록 점자의 칸을 하나씩 짝짓는다. 나눈 꼴이면 원래 낱말의 칸을
  윗조각·아랫조각에 고르게 나눠 주고(두 조각 모두 같은 낱말), 줄 끝 ⠤·⠐처럼 엔진이 더한 칸은 엔진 요소로 둔다.
- 블록 점자를 빈칸 ⠀으로 나눈 k번째 묶음 = 원문을 빈칸으로 나눈 k번째 낱말. 수가 다르면 억지로 맞추지 않고
  블록 단위로 낮춘다(mode = "block", reason에 사유).
- 문장은 낱말 끝의 . ! ? (뒤 닫는 따옴표·괄호 무시)로 나눈다. 약어(Mr. 등)에서 문장이 갈리는 오차는 허용한다.
- 줄 기록이 없는 점자 칸(쪽 번호, 원본 쪽 번호, 쪽 바뀜 표시, 각주 구분선, 권 끝 문구, 서명 줄, running head)은
  줄 종류(tags)와 자리로 엔진 요소를 가린다.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from ..brf import BLANK, CONTINUATION
from ..layout.numbers import braille_label
from ..layout.paginator import Block, Placement
from .. import ir

HYPHEN = "⠤"
_CLOSERS = "\"')]}’”»"

Cell = tuple[int, int, int]          # (쪽, 줄, 칸) — 모두 1부터

ELEMENT_NAMES = {
    "braille_page": "점자 쪽 번호", "print_page": "원본 쪽 번호", "page_indicator": "쪽 바뀜 표시",
    "footnote_separator": "각주 구분선", "end_statement": "권 끝 문구", "title": "서명 줄(meta.title)",
    "running_head": "running head", "termination": "종결선", "line_hyphen": "줄 끝 ⠤(나눈 꼴)",
    "line_continuation": "줄 이음 ⠐(나눈 주소)", "box_line": "상자선", "other": "엔진 요소",
}
_TAG_KIND = {"indicator": "page_indicator", "separator": "footnote_separator", "end_statement": "end_statement",
             "title": "title", "running_head": "running_head", "box_top": "box_line", "box_bottom": "box_line",
             "box_outer_top": "box_line", "box_outer_bottom": "box_line"}


@dataclass
class Word:
    """원문 낱말 하나와 그 점자 묶음. start·end는 블록 점자 안 위치(블록 단위로 낮추면 -1), cells는 결과 칸."""
    index: int
    text: str
    sentence: int
    braille: str = ""
    start: int = -1
    end: int = -1
    cells: list[Cell] = field(default_factory=list)


@dataclass
class Unit:
    """점역 단위 하나(블록 목록의 블록 seq, 각주 단락 part). node는 IR body 번호, item은 노드 안 단위 번호."""
    id: int
    seq: int
    part: int
    node: int
    item: int
    kind: str
    text: str | None
    braille: str
    mode: str = "word"               # word | block | engine
    reason: str = ""
    words: list[Word] = field(default_factory=list)
    cells: list[Cell] = field(default_factory=list)


@dataclass
class Element:
    """엔진이 만든 점자 한 덩이. word는 줄 끝 ⠤·⠐이 붙은 낱말 (단위 id, 낱말 번호)."""
    id: int
    kind: str
    cells: list[Cell]
    braille: str
    desc: str
    word: tuple[int, int] | None = None


@dataclass
class Trace:
    """추적 결과. cells[쪽][줄][칸](0부터) = None | ("w", 단위, 낱말) | ("u", 단위) | ("e", 요소)."""
    units: list[Unit]
    elements: list[Element]
    cells: list[list[list[tuple | None]]]
    tags: list[list[str]]
    coverage: float


def sentences_of(words: list[str]) -> list[int]:
    """낱말마다 문장 번호(0부터). 끝이 . ! ? 인 낱말 뒤에서 새 문장 — 약어 오차 허용."""
    out, s = [], 0
    for w in words:
        out.append(s)
        if w.rstrip(_CLOSERS)[-1:] in ".!?":
            s += 1
    return out


def _groups(braille: str) -> list[tuple[int, int]]:
    """빈칸으로 나눈 점자 묶음의 (시작, 끝) 위치."""
    out, start = [], None
    for k, ch in enumerate(braille + BLANK):
        if ch != BLANK and start is None:
            start = k
        elif ch == BLANK and start is not None:
            out.append((start, k))
            start = None
    return out


def _unit_text(node, item: int, part: int) -> str | None:
    """점역 단위의 원문 (ueb.translate_blocks가 보낸 글과 같게). 엔진이 만든 블록(종결선)은 None."""
    if isinstance(node, (ir.Para, ir.Heading)):
        return node.text
    if isinstance(node, ir.List):
        return node.items[item].text
    if isinstance(node, ir.Footnote):
        paras = node.paras or [node.text]
        return node.mark + paras[0] if part == 0 else paras[part]   # ueb._footnote_texts와 같은 모양
    if isinstance(node, ir.Break) and node.kind == "context" and node.symbol:
        return node.symbol
    if isinstance(node, ir.BoxText) and node.role != "note":    # 상자 앞 전사자 주는 엔진이 감싼 블록
        return node.text
    return None


def _fallback_reason(text: str, braille: str, n_words: int, n_groups: int) -> str:
    """낱말 수가 다른 까닭의 짐작 (사람이 보는 설명)."""
    why = []
    if ir.has_math(text):
        why.append("수식 구간")
    if "⠠⠠⠠" in braille:
        why.append("대문자 구절 표시")
    if any(not any(c.isalnum() for c in w) for w in text.split()):
        why.append("문장부호만 있는 낱말")
    tail = f" — 짐작: {', '.join(why)}" if why else ""
    return f"낱말 수가 다름 (원문 {n_words}, 점자 묶음 {n_groups}){tail}"


def _walk(src: str, parts: list[Placement], pages: list[list[str]]):
    """줄 기록을 따라 결과 칸 → 블록 점자 위치를 짝짓는다.

    돌려줌: (칸 → 위치 목록 [(칸, 위치)], 엔진 칸 [(종류, 칸들, 원래 낱말 위치)]) — 기록이 맞지 않으면 None.
    """
    queue = [(ch, k) for k, ch in enumerate(src)]
    q = 0
    mapped: list[tuple[Cell, int]] = []
    engine: list[tuple[str, list[Cell], int]] = []

    def take(n: int, want: str | None) -> list[int] | None:
        nonlocal q
        got = queue[q:q + n]
        if len(got) != n or (want is not None and "".join(c for c, _ in got) != want):
            return None
        q += n
        return [k for _, k in got]

    for p in parts:
        try:
            line = pages[p.page - 1][p.line]
        except IndexError:
            return None
        col0 = len(line) - len(line.lstrip(BLANK))
        sp = p.split
        body = p.content[: len(p.content) - len(sp.upper)] if sp else p.content
        pos = take(len(body), body)
        if pos is None:
            return None
        mapped += [((p.page, p.line + 1, col0 + j + 1), k) for j, k in enumerate(pos)]
        if sp:
            orig = take(len(sp.original), sp.original)
            if not orig:
                return None
            up = sp.upper
            added = up[-1:] in (HYPHEN, CONTINUATION) and len(up) + len(sp.lower) > len(sp.original)
            word_cells = len(up) - 1 if added else len(up)
            base = col0 + len(body)
            for j in range(word_cells):
                mapped.append(((p.page, p.line + 1, base + j + 1), orig[min(j * len(orig) // max(word_cells, 1), len(orig) - 1)]))
            if added:
                kind = "line_hyphen" if up[-1] == HYPHEN else "line_continuation"
                engine.append((kind, [(p.page, p.line + 1, base + len(up))], orig[0]))
            low = [(ch, orig[min(j * len(orig) // max(len(sp.lower), 1), len(orig) - 1)])
                   for j, ch in enumerate(sp.lower)]
            queue[q:q] = low                      # 아랫조각이 다음 줄 첫머리 (다시 나뉘어도 같은 방법)
        if take(len(p.joiner), p.joiner) is None:
            return None
    if q != len(queue):
        return None
    return mapped, engine


def build(doc: ir.Document, blocks: list, pages: list[list[str]], tags: list[list[str]],
          placements: list[Placement], print_labels: list[str]) -> Trace:
    """run의 블록 목록·쪽·줄 기록으로 추적 결과를 만든다 (읽기 전용, 결과를 바꾸지 않음)."""
    grid: list[list[list[tuple | None]]] = [[[None] * len(ln) for ln in page] for page in pages]
    units: list[Unit] = []
    elements: list[Element] = []
    grouped: dict[tuple[int, int], list[Placement]] = defaultdict(list)
    for p in placements:
        grouped[(p.seq, p.part)].append(p)

    def element(kind: str, cells: list[Cell], desc: str = "", word=None) -> None:
        if not cells:
            return
        e = Element(len(elements), kind, cells, "".join(pages[a - 1][b - 1][c - 1] for a, b, c in cells),
                    desc or ELEMENT_NAMES[kind], word)
        elements.append(e)
        for a, b, c in cells:
            grid[a - 1][b - 1][c - 1] = ("e", e.id)

    item_count: dict[int, int] = defaultdict(int)
    for seq, b in enumerate(blocks):
        if not isinstance(b, Block):
            continue
        item = item_count[b.index]
        item_count[b.index] += 1
        node = doc.body[b.index] if 0 <= b.index < len(doc.body) else None
        for part, raw in enumerate([b.braille, *b.footnote_paras]):
            src = raw.strip(BLANK)
            text = _unit_text(node, item, part) if node is not None else None
            u = Unit(len(units), seq, part, b.index, item, b.kind, text, src)
            units.append(u)
            parts = sorted(grouped.get((seq, part), []), key=lambda x: (x.page, x.line))
            if text is None:
                u.mode, u.reason = "engine", "엔진이 만든 블록"
                cells = []
                for p in parts:
                    line = pages[p.page - 1][p.line]
                    col0 = len(line) - len(line.lstrip(BLANK))
                    cells += [(p.page, p.line + 1, col0 + j + 1) for j, ch in enumerate(p.content) if ch != BLANK]
                element("termination" if b.kind == "termination" else _TAG_KIND.get(b.kind, "other"), cells)
                continue
            print_words = text.split()
            sents = sentences_of(print_words)
            u.words = [Word(k, w, sents[k]) for k, w in enumerate(print_words)]
            groups = _groups(src)
            walked = _walk(src, parts, pages)
            if len(groups) != len(print_words):
                u.mode, u.reason = "block", _fallback_reason(text, src, len(print_words), len(groups))
            elif walked is None:
                u.mode, u.reason = "block", "줄 기록과 블록 점자가 맞지 않음"
            else:
                for w, (s, e) in zip(u.words, groups):
                    w.braille, w.start, w.end = src[s:e], s, e
            word_of = [None] * len(src)
            if u.mode == "word":
                for w in u.words:
                    for k in range(w.start, w.end):
                        word_of[k] = w.index
            if walked is None:                     # 칸 대응도 못 하면 줄 기록의 칸을 블록으로만
                for p in parts:
                    line = pages[p.page - 1][p.line]
                    col0 = len(line) - len(line.lstrip(BLANK))
                    for j, ch in enumerate(p.content):
                        if ch != BLANK:
                            cell = (p.page, p.line + 1, col0 + j + 1)
                            grid[p.page - 1][p.line][col0 + j] = ("u", u.id)
                            u.cells.append(cell)
                continue
            mapped, engine = walked
            for cell, k in mapped:
                a, ln, c = cell
                if pages[a - 1][ln - 1][c - 1] == BLANK:
                    continue
                u.cells.append(cell)
                wk = word_of[k] if k < len(word_of) else None
                if wk is None:
                    grid[a - 1][ln - 1][c - 1] = ("u", u.id)
                else:
                    grid[a - 1][ln - 1][c - 1] = ("w", u.id, wk)
                    u.words[wk].cells.append(cell)
            for kind, cells, k in engine:
                wk = word_of[k] if k < len(word_of) else None
                element(kind, cells, word=(u.id, wk) if wk is not None else None)

    _frame_elements(pages, tags, print_labels, grid, element)
    words = sum(1 for page in grid for ln in page for r in ln if r and r[0] == "w")
    body = sum(1 for page in grid for ln in page for r in ln if r and r[0] in "wu")
    return Trace(units, elements, grid, tags, words / body if body else 1.0)


def _frame_elements(pages, tags, print_labels, grid, element) -> None:
    """줄 기록이 없는 점자 칸을 엔진 요소로: 1줄 끝 원본 쪽 번호, 마지막 줄 끝 점자 쪽 번호, 나머지는 줄 종류로."""
    for pi, page in enumerate(pages):
        n = pi + 1
        for li, line in enumerate(page):
            free = [c for c, ch in enumerate(line) if ch != BLANK and grid[pi][li][c] is None]
            if not free:
                continue
            tag = tags[pi][li] if pi < len(tags) and li < len(tags[pi]) else ""
            ends: list[tuple[str, str]] = []
            if li == 0 and print_labels[pi]:
                ends.append(("print_page", print_labels[pi]))
            if li == len(page) - 1:
                ends.append(("braille_page", braille_label(n)))
            if tag == "indicator":                 # ⠤ 줄 + 새 원본 쪽 번호가 한 덩이
                label = line.rstrip(BLANK).lstrip(HYPHEN)
                element("page_indicator", [(n, li + 1, c + 1) for c in free],
                        f"쪽 바뀜 표시 (원본 쪽 번호 {label or '없음'})" if label else "쪽 바뀜 표시 (번호 없는 원본 쪽)")
                continue
            for kind, label in ends:
                end = len(line.rstrip(BLANK))
                if label and line[:end].endswith(label):
                    cells = [c for c in range(end - len(label), end) if c in free]
                    if len(cells) == len(label):
                        element(kind, [(n, li + 1, c + 1) for c in cells])
                        free = [c for c in free if c not in cells]
            if free:
                kind = _TAG_KIND.get(tag, "other")
                element(kind, [(n, li + 1, c + 1) for c in free],
                        "" if kind != "other" else f"엔진 요소 (줄 종류 {tag or '없음'})")

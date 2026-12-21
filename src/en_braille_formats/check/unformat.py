"""서식 걷어내기: 점자 줄만 보고 블록(점자·종류)과 원본 쪽 경계를 되찾는다 (층 4, 12-21).

다시 놓아 보기(공식 BRF 예시 → 블록 → 엔진 → 같은 줄인가)와 왕복 검증(RT-1)이 함께 쓴다.
엔진의 줄 만들기·쪽 채우기·기록(trace)을 쓰지 않고 **설정의 시작 칸-이월 칸과 표시 모양만** 본다(층 0만 import).
점자 독자가 종이만 보고 읽는 것과 같은 자리에 서려는 것이다. 정하지 못하는 곳은 고르지 않고 `ambiguous`에 남긴다.

읽는 법
- 빈 줄은 블록 경계. 같은 칸에서 이어지는 줄이라도 앞 줄에 다음 낱말이 들어갈 자리가 남았으면 새 블록(줄 채움 판단).
- 시작 칸으로 종류를 정한다: 3칸 들여쓴 단락, 5칸 cell-5 제목, 7칸 cell-7 제목, 가운데 제목, 1칸은 이월 칸을 보고
  목록 항목(1-3)·블록 단락(1-1). 각주 구분선 뒤는 각주(1-3, 둘째 단락 5-3).
- 쪽 바뀜 표시 줄(⠤…와 번호)은 원본 쪽. 전사자 주(`@.<` … `@.>`)로 시작하는 줄은 엔진이 만들지 않으므로 건너뛴다.
- 줄 끝 ⠤는 나눈 꼴인지 원래 하이픈인지 모르므로 하이픈째 이어 붙이고 모호한 곳으로 남긴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..common.brf import BLANK, to_unicode
from ..common.config import Config

PCI = "⠤"
NOTE_SEP = to_unicode('"333333')          # 각주 구분선 ⠐⠒⠒⠒⠒⠒⠒ (R16-012)
TN_OPEN, TN_CLOSE = to_unicode("@.<"), to_unicode("@.>")
NUM = "⠼"
_DIGITS = {to_unicode(c): str(i) for i, c in enumerate("JABCDEFGHI")}   # ⠚=0, ⠁=1 … ⠊=9
_PAGE_NUM = re.compile(f"^[{''.join(_DIGITS)}]*{NUM}[{''.join(_DIGITS)}]+$")


@dataclass
class Block:
    """되찾은 블록 하나. page 블록이면 braille은 쪽 번호 점자, page는 IR의 쪽 정보."""
    kind: str                     # para_indented | para_blocked | list_item | heading_center | heading_cell5 |
                                  # heading_cell7 | footnote | page | unknown
    braille: str = ""
    first_line: int = 0           # 입력 줄 번호(0부터)
    last_line: int = 0
    blank_before: bool = False
    paras: list[str] = field(default_factory=list)   # 각주 단락
    page: dict | None = None
    cont: bool = False            # 쪽 바뀜 표시 앞 단락이 이어지는 뒷부분 (IR para.cont)


@dataclass
class Unformatted:
    """걷어낸 결과: 블록 목록, 건너뛴 줄(줄 번호, 까닭), 모호한 곳(줄 번호, 까닭)."""
    blocks: list[Block]
    skipped: list[tuple[int, str]]
    ambiguous: list[tuple[int, str]]


def _lead(line: str) -> int:
    return len(line) - len(line.lstrip(BLANK))


def _number_text(cells: str) -> str | None:
    """⠼⠃⠃ → '22'. 이어지는 쪽 글자(⠁⠼…)는 빼고 숫자만. 아니면 None."""
    if not _PAGE_NUM.match(cells):
        return None
    return "".join(_DIGITS[c] for c in cells.split(NUM, 1)[1])


def _page_of(rest: str) -> dict | None:
    """쪽 바뀜 표시 뒤 번호 → IR 쪽 정보. 결합 번호 ⠼⠙⠤⠼⠑는 combined."""
    if not rest:
        return {"n": None, "kind": "unnumbered"}
    parts = rest.split(PCI)
    nums = [_number_text(p) for p in parts]
    if None in nums or len(nums) > 2:
        return None
    if len(nums) == 2:
        return {"n": nums[0], "last": nums[1], "kind": "combined"}
    return {"n": nums[0]}


def _pci(line: str) -> tuple[bool, dict | None]:
    m = re.match(f"^{PCI}{{3,}}(.*)$", line)
    if not m:
        return False, None
    return True, _page_of(m.group(1))


def _full(prev: str, nxt: str, width: int) -> bool:
    """앞 줄이 꽉 찼는가: 다음 줄의 첫 낱말이 앞 줄 끝에 들어갈 수 없었는가."""
    word = nxt.lstrip(BLANK).split(BLANK, 1)[0]
    return len(prev) + 1 + len(word) > width


def unformat(lines: list[str], cfg: Config) -> Unformatted:
    """점자 줄(유니코드, 오른쪽 빈칸은 있어도 됨)에서 블록을 되찾는다."""
    width = cfg.cells_per_line
    start = {k: cfg.block(k).first - 1 for k in ("para_indented", "heading_cell5", "heading_cell7")}
    item_runover = cfg.block("list_item").runover - 1
    note = cfg.block("footnote")
    rows = [ln.rstrip(BLANK + " ") for ln in lines]
    blocks: list[Block] = []
    skipped: list[tuple[int, str]] = []
    amb: list[tuple[int, str]] = []
    cur: list[tuple[int, str]] = []          # 지금 블록의 (줄 번호, 줄)
    cur_note = False
    blank = False
    in_note = False
    in_tn = False

    started_after_blank = False

    def close() -> None:
        nonlocal cur, cur_note
        if cur:
            blocks.append(_make(cur, cur_note, started_after_blank, width, start, item_runover, amb))
        cur, cur_note = [], False

    for i, row in enumerate(rows):
        if in_tn:
            skipped.append((i, "전사자 주"))
            in_tn = TN_CLOSE not in row
            continue
        if not row:
            close()
            blank = True
            continue
        body = row.lstrip(BLANK)
        if body.startswith(TN_OPEN):
            close()
            skipped.append((i, "전사자 주"))
            in_tn = TN_CLOSE not in row
            continue
        is_pci, page = _pci(row)
        if is_pci:
            close()
            if page is None:
                amb.append((i, "쪽 바뀜 표시의 번호를 읽지 못함"))
                page = {"n": None, "kind": "unnumbered"}
            blocks.append(Block("page", row.lstrip(PCI), i, i, blank, page=page))
            in_note, blank = False, False
            continue
        if row == NOTE_SEP:
            close()
            in_note, blank = True, False
            continue
        lead = _lead(row)
        if cur and not blank:
            if in_note and cur_note and lead == note.next_para_first - 1:
                cur.append((i, "\x00" + body))                       # 같은 각주의 둘째 단락 (5-3, R16-021)
                continue
            if _full(cur[-1][1], row, width) and _continues(cur, lead, start, item_runover, in_note):
                cur.append((i, row))
                continue
        close()
        started_after_blank = blank
        blank = False
        cur, cur_note = [(i, row)], in_note
    close()
    _settle_lists(blocks, amb)
    _settle_continued(blocks, amb)
    return Unformatted(blocks, skipped, amb)


def _continues(cur: list[tuple[int, str]], lead: int, start: dict, item_runover: int, in_note: bool) -> bool:
    """이 줄이 지금 블록의 이월 줄인가 (시작 칸과 이월 칸)."""
    first = _lead(cur[0][1])
    if len(cur) > 1:
        return lead == _lead(cur[-1][1]) or (in_note and lead == item_runover)
    if first == start["para_indented"]:
        return lead == 0
    if first in (start["heading_cell5"], start["heading_cell7"]):
        return lead == first
    if first == 0:
        return lead in (0, item_runover)
    return lead == first                    # 가운데 제목·알 수 없는 칸: 같은 칸이면 잇는다(가운데는 아래에서 다시 봄)


def _join(parts: list[tuple[int, str]], amb: list[tuple[int, str]]) -> str:
    out = ""
    for k, (i, text) in enumerate(parts):
        text = text.lstrip(BLANK)
        if k and out.endswith(PCI):
            amb.append((parts[k - 1][0], "줄 끝 ⠤: 나눈 꼴인지 원래 하이픈인지 모름 — 하이픈째 이어 붙임"))
            out += text
        else:
            out += (BLANK if k else "") + text
    return out


def _make(cur, in_note, blank, width, start, item_runover, amb) -> Block:
    first_i, first = cur[0]
    lead = _lead(first)
    last_i = cur[-1][0]
    if in_note:
        paras, part = [], []
        for i, text in cur:
            if text.startswith("\x00"):
                paras.append(_join(part, amb))
                part = [(i, text[1:])]
            else:
                part.append((i, text))
        paras.append(_join(part, amb))
        return Block("footnote", paras[0], first_i, last_i, blank, paras=paras)
    text = _join(cur, amb)
    leads = {_lead(t) for _, t in cur[1:]}
    centered = all(abs(_lead(t) - (width - len(t.lstrip(BLANK))) // 2) <= 1 for _, t in cur) and lead > 0
    if lead == start["para_indented"] and leads <= {0}:
        kind = "para_indented"
    elif lead == 0:
        kind = "list_item" if leads == {item_runover} else "para_blocked"
    elif lead in (start["heading_cell5"], start["heading_cell7"]) and (len(cur) > 1 or not centered):
        kind = "heading_cell5" if lead == start["heading_cell5"] else "heading_cell7"
        if centered:
            amb.append((first_i, "cell 제목인지 가운데 제목인지 모름 — cell 제목으로 봄"))
    elif centered:
        if len(cur) > 1:
            amb.append((first_i, "가운데 줄 여러 개: 한 제목인지 이어진 제목들인지 모름 — 한 제목으로 봄"))
        kind = "heading_center"
    else:
        kind = "unknown"
        amb.append((first_i, f"시작 칸 {lead + 1}: 아는 블록 서식이 아님"))
    return Block(kind, text, first_i, last_i, blank)


def _settle_lists(blocks: list[Block], amb: list[tuple[int, str]]) -> None:
    """1칸에서 시작하는 한 줄 블록이 빈 줄 없이 이어지면 목록 항목들로 본다 (R08: 항목 사이 빈 줄 없음).

    목록으로 본 블록의 둘째 줄부터가 모두 1칸이면, 블록 단락의 이월 줄인지 이월 칸 없는 새 항목인지 종이만으로는
    알 수 없으므로 모호한 곳으로 남긴다(한 항목으로 둠).
    """
    for k, b in enumerate(blocks):
        if b.kind != "para_blocked":
            continue
        prev = blocks[k - 1] if k else None
        nxt = blocks[k + 1] if k + 1 < len(blocks) else None
        if (prev and prev.kind == "list_item" and not b.blank_before) or \
                (nxt and nxt.kind in ("para_blocked", "list_item") and not nxt.blank_before):
            b.kind = "list_item"
            if b.last_line > b.first_line:
                amb.append((b.first_line + 1, "1칸 줄: 블록 단락의 이월 줄인지 목록의 새 항목인지 모름 — 한 항목으로 봄"))


def _settle_continued(blocks: list[Block], amb: list[tuple[int, str]]) -> None:
    """쪽 바뀜 표시 바로 뒤 1칸에서 시작하는 블록은 앞 단락의 뒷부분으로 본다 (원본 쪽 사이에서 나뉜 단락, IR cont).

    들여쓴 단락은 새 단락이면 3칸에서 시작하므로 1칸이면 이어짐이다. 블록 단락은 새 단락과 이어짐이 모두 1칸이라
    빈 줄 없이 붙어 있을 때만 이어짐으로 본다.
    """
    for k, b in enumerate(blocks):
        if k == 0 or blocks[k - 1].kind != "page" or b.blank_before or b.kind not in ("para_blocked", "list_item"):
            continue
        prev = next((p for p in reversed(blocks[:k - 1]) if p.kind not in ("page", "footnote")), None)
        if prev is not None and prev.kind in ("para_indented", "para_blocked"):
            b.kind, b.cont = prev.kind, True
        elif prev is None:
            amb.append((b.first_line, "쪽 바뀜 표시 뒤 1칸 블록: 앞 단락이 구간 밖이라 이어짐인지 모름 — 새 블록으로 봄"))


def to_ir(r: Unformatted) -> tuple[dict, dict[str, str]]:
    """걷어낸 블록 → (IR, 사전 번역기 항목). 글은 블록 번호 열쇠(b3, f5a …)이고 점자는 사전에 담는다.

    알 수 없는 블록은 블록 단락으로 넣는다(다시 놓으면 다를 수 있음 — ambiguous에 이미 있음).
    """
    body: list[dict] = []
    entries: dict[str, str] = {}
    items: list[dict] = []
    chain: tuple[str, str] | None = None     # 원본 쪽을 넘는 단락: 엔진은 이은 글을 한 번에 점역하므로 이은 열쇠도 둠

    def flush() -> None:
        nonlocal items
        if items:
            body.append({"type": "list", "items": items})
            items = []

    for k, b in enumerate(r.blocks):
        key = f"b{k}"
        if b.kind == "list_item":
            if b.blank_before:
                flush()
            items.append({"text": key})
            entries[key] = b.braille
            continue
        flush()
        if b.kind == "page":
            body.append({"type": "page", **{a: v for a, v in b.page.items() if v is not None}})
        elif b.kind == "footnote":
            # 각주 표시는 점자 안에 이미 있으므로 IR mark는 열쇠 앞머리로만 쓴다: 번역기는 mark+첫 단락을 한 덩이로 받음
            keys = [f"{k}{chr(97 + j)}" for j in range(len(b.paras))]
            entries.update(zip(["f" + keys[0], *keys[1:]], b.paras))
            body.append({"type": "footnote", "mark": "f", "text": "\n".join(keys)})
        elif b.kind.startswith("heading_"):
            level = {"heading_center": 1, "heading_cell5": 2, "heading_cell7": 3}[b.kind]
            body.append({"type": "heading", "level": level, "text": key})
            entries[key] = b.braille
        else:
            style = "indented" if b.kind == "para_indented" else "blocked"
            node = {"type": "para", "style": style, "text": key}
            if b.cont and chain is not None:
                node.update(cont=True, join="space")
                chain = (chain[0] + " " + key, chain[1] + BLANK + b.braille)
                entries[chain[0]] = chain[1]
            else:
                chain = (key, b.braille)
            body.append(node)
            entries[key] = b.braille
    flush()
    return {"meta": {}, "body": body}, entries

"""서식 걷어내기: 점자 줄만 보고 블록(점자·종류)과 원본 쪽 경계를 되찾는다 (층 5, 12-21).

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

from ..brf import BLANK, to_unicode
from ..config import Config

PCI = "⠤"
CONTINUATION = "⠐"                          # 줄보다 긴 주소를 나눈 줄 끝 (GTM 2014 17.2)
NOTE_SEP = to_unicode('"333333')          # 각주 구분선 ⠐⠒⠒⠒⠒⠒⠒ (R16-012)
TERMINATION_LINE = to_unicode('"' + "3" * 12)   # 종결선: 점 5 + 점 2-5 열두 칸, 가운데 (§1.5, R01-026)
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
    hyphens: list[int] = field(default_factory=list)  # braille 안에서 줄 끝 ⠤째 이어 붙인 자리(그 ⠤의 위치) — 나눈 꼴이면 빼야 함
    para_hyphens: list[list[int]] = field(default_factory=list)  # 각주 단락마다의 hyphens


@dataclass
class Unformatted:
    """걷어낸 결과: 블록 목록, 건너뛴 줄(줄 번호, 까닭), 모호한 곳(줄 번호, 까닭)."""
    blocks: list[Block]
    skipped: list[tuple[int, str]]
    ambiguous: list[tuple[int, str]]


def _lead(line: str) -> int:
    line = line.removeprefix("\x00")      # 각주 둘째 단락 표시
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
    """앞 줄이 꽉 찼는가: 다음 줄의 첫 낱말이 앞 줄 끝에 들어갈 수 없었는가.

    앞 줄이 ⠤(나눈 꼴·하이픈)나 ⠐(줄 이음, GTM 17.2)로 끝나면 낱말이 다음 줄로 이어진 것이므로 찬 것으로 본다.
    다음 줄이 통째로 ⠤·⠐로 끝나는 한 낱말이면 한 줄보다 긴 낱말을 나눈 것이므로(2-2) 역시 찬 것으로 본다.
    """
    prev = prev.removeprefix("\x00")      # 각주 둘째 단락 표시(줄 길이에 넣지 않음)
    if prev.endswith((PCI, CONTINUATION)):
        return True
    body = nxt.lstrip(BLANK)
    word = body.split(BLANK, 1)[0]
    if word == body and word.endswith((PCI, CONTINUATION)):
        return True                         # 다음 줄 전체가 나뉜 긴 낱말의 윗조각: 한 줄보다 긴 낱말이라 앞 줄에 못 들어감
    return len(prev) + 1 + len(word) > width


def _box_kinds(cfg: Config) -> dict[str, str]:
    """상자선 기호(설정 blocks.box_*.line) → 종류. 바깥 경계 ⠿는 위·아래가 같아 box_outer로 두고 차례로 가른다."""
    out: dict[str, str] = {}
    for kind, name in (("box_top", "box_top"), ("box_bottom", "box_bottom"), ("box_outer_top", "box_outer")):
        fmt = cfg.blocks.get(kind)
        if fmt is not None and fmt.line:
            out[to_unicode(fmt.line)] = name
    return out


def _box_line(body: str, row: str, width: int, box_kinds: dict[str, str]) -> str | None:
    """줄이 상자선이면 그 종류(box_top·box_bottom·box_outer). 1칸에서 그 줄의 칸 끝까지 한 기호이고, 여는 상자선은
    앞에 색 전사자 주 + 빈칸 한 칸이 올 수 있다(R07-037·038, Sample 7-2)."""
    if _lead(row) != 0 or len(body) != width:
        return None
    core = body
    if body.startswith(TN_OPEN):
        end = body.find(TN_CLOSE)
        if end < 0 or body[end + len(TN_CLOSE):end + len(TN_CLOSE) + 1] != BLANK:
            return None
        core = body[end + len(TN_CLOSE) + 1:]
    if len(core) < 3 or len(set(core)) != 1 or core[0] not in box_kinds:
        return None
    kind = box_kinds[core[0]]
    return kind if core == body or kind != "box_bottom" else None


def unformat(lines: list[str], cfg: Config, widths: list[int] | None = None,
             ignore: set[int] | frozenset[int] = frozenset(),
             new_print: set[int] | frozenset[int] = frozenset()) -> Unformatted:
    """점자 줄(유니코드, 오른쪽 빈칸은 있어도 됨)에서 블록을 되찾는다.

    widths: 줄마다 쓸 수 있는 칸 수(쪽 번호가 있던 줄은 짧음). 없으면 모두 cells_per_line.
    ignore: 쪽 틀이라 없는 줄로 볼 줄 번호(running head 줄) — 빈 줄도 아니어서 블록을 끊지 않음.
    new_print: 쪽 바뀜 표시 없이 새 원본 쪽이 시작하는 줄 번호(점자 쪽 첫 줄) — 앞 원본 쪽의 각주 구역이 끝남.
    """
    full_width = cfg.cells_per_line
    side = cfg.min_blank_before_number                     # 가운데 줄 양옆 최소 빈칸 (R04-022·R01-067)

    def width(i: int) -> int:
        return widths[i] if widths is not None else full_width

    start = {k: cfg.block(k).first - 1 for k in ("para_indented", "heading_cell5", "heading_cell7")}
    item_runover = cfg.block("list_item").runover - 1
    note = cfg.block("footnote")
    rows = [ln.rstrip(BLANK + " ") for ln in lines]
    box_kinds = _box_kinds(cfg)
    outer_open = False                     # ⠿ 경계: 열린 바깥 상자가 있으면 아래 경계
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
            blocks.append(_make(cur, cur_note, started_after_blank, full_width, start, item_runover, amb, side, width))
        cur, cur_note = [], False

    for i, row in enumerate(rows):
        if i in new_print and in_note:
            close()                          # 각주는 원본 쪽 끝(다음 원본 쪽 앞)에만 놓임 (R16-012~015)
            in_note = False
        if i in ignore:
            continue
        if in_tn:
            skipped.append((i, "전사자 주"))
            in_tn = TN_CLOSE not in row
            continue
        if not row:
            close()
            blank = True
            continue
        body = row.lstrip(BLANK)
        kind = _box_line(body, row, width(i), box_kinds)
        if kind:
            close()                          # 상자선: 그 줄의 칸 끝까지 한 기호, 색 전사자 주가 앞에 올 수 있음 (R07-003·015·037)
            if kind == "box_outer":
                kind = "box_outer_bottom" if outer_open else "box_outer_top"
                outer_open = not outer_open
            blocks.append(Block(kind, body, i, i, blank))
            blank = False
            continue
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
        if body == TERMINATION_LINE and _lead(row) > 0:
            close()                          # 종결선은 앞뒤 빈 줄 없이도 제목과 이어 읽지 않음 (§1.5)
            blocks.append(Block("termination", body, i, i, blank))
            blank = False
            continue
        if row == NOTE_SEP:
            close()
            in_note, blank = True, False
            continue
        lead = _lead(row)
        if cur and not blank:
            if in_note and cur_note and lead == note.next_para_first - 1:
                cur.append((i, "\x00" + row))                        # 같은 각주의 둘째 단락 (5-3, R16-021)
                continue
            if _full(cur[-1][1], row, width(cur[-1][0])) and _continues(cur, lead, start, item_runover, in_note) \
                    and not (len(cur) == 1 and _lead(cur[0][1]) == 0 and lead == item_runover and not in_note
                             and not _list_runover(rows, i, ignore, width, item_runover, True)):
                cur.append((i, row))
                continue
            if not in_note and len(cur) > 1 and lead == item_runover and {_lead(t) for _, t in cur} == {0} \
                    and _full(cur[-1][1], row, width(cur[-1][0])) and _list_runover(rows, i, ignore, width, item_runover,
                                      bool(blocks) and blocks[-1].kind == "list_item" and not started_after_blank):
                # (목록 항목 바로 뒤면 목록 안이므로 낱말이 나뉜 확실한 때만 들여쓴 단락으로)
                # 1칸 줄 여럿 뒤에 꽉 찬 3칸 줄: 마지막 1칸 줄이 새 목록 항목이고 3칸 줄은 그 이월 줄 (1-3, R08)
                last = cur.pop()
                close()
                started_after_blank = False
                cur, cur_note = [last, (i, row)], False
                amb.append((last[0], "1칸 줄 뒤 3칸 줄: 목록 항목의 이월 줄인지 블록 단락 뒤 들여쓴 단락인지 모름 — 목록으로 봄"))
                continue
            # 가운데 줄이 빈 줄 없이 이어짐: 여러 줄 가운데 제목은 줄 길이를 고르게 나누므로(R04-023) 줄 채움 대신
            # 「합치면 가운데 한 줄(양옆 side칸)에 들어가지 않는가」로 본다. 들어가면 한 줄로 놓였을 것이므로 이어진 다른
            # 제목(R04-009)으로 본다. 그래도 종이로 가를 수 없는 경우가 남음 — _make가 모호한 곳으로 남김
            joined = sum(len(t.lstrip(BLANK)) + 1 for _, t in cur) + len(row.lstrip(BLANK))
            if not in_note and all(_centered(t, full_width, side, width(k)) for k, t in cur) \
                    and _centered(row, full_width, side, width(i)) \
                    and joined > width(cur[0][0]) - 2 * side \
                    and not ({_lead(t) for _, t in cur} == {lead} == {start["heading_cell5"]}):
                # 첫 줄이 쪽 번호 줄이면 그 줄의 칸 수로. 모두 5칸에서 시작하는 줄은 가운데처럼 보여도 cell-5 제목들일 수
                # 있음(같은 중요도 cell-5 제목 사이 빈 줄 없음 R04-030 — 줄 채움으로 가름). cell-7끼리는 빈 줄이 있으므로 해당 없음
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


def _list_runover(rows: list[str], i: int, ignore, width, item_runover: int, hyphen_only: bool) -> bool:
    """i줄(3칸)이 1칸 줄 뒤에서 목록 이월 줄로 읽히는가. 아니면 들여쓴 단락(3-1)의 첫 줄.

    다음 글 줄이 1칸이고 i줄에서 이어지면 들여쓴 단락의 이월 줄로 본다. 이어짐은 hyphen_only면 i줄 끝 ⠤·⠐(낱말이
    나뉨 — 확실)만, 아니면 줄 채움(꽉 참)으로 본다. 앞이 1칸 한 줄뿐이면 목록 항목 + 이월 줄이 흔하므로 확실한 때만
    들여쓴 단락으로, 1칸 줄이 여럿이면 블록 단락 + 들여쓴 단락도 흔하므로 줄 채움으로 가른다. 종이만으로 가를 수 없는
    때가 남는다(모호한 곳으로 남김).
    """
    k = next((k for k in range(i + 1, len(rows)) if k not in ignore), None)
    if k is None or not rows[k] or _lead(rows[k]) != 0:
        return True
    if hyphen_only:
        return not rows[i].endswith((PCI, CONTINUATION))
    return not _full(rows[i], rows[k], width(i))


def _continues(cur: list[tuple[int, str]], lead: int, start: dict, item_runover: int, in_note: bool) -> bool:
    """이 줄이 지금 블록의 이월 줄인가 (시작 칸과 이월 칸)."""
    first = _lead(cur[0][1])
    if len(cur) > 1:
        return lead == _lead(cur[-1][1]) or (in_note and lead == item_runover)
    if first == start["para_indented"]:
        return lead == 0
    if first in (start["heading_cell5"], start["heading_cell7"]):
        return lead == first
    if first == 0:                          # 각주(1-3)의 이월 줄은 3칸뿐: 1칸 줄은 다음 각주
        return lead == item_runover if in_note else lead in (0, item_runover)
    return lead == first                    # 가운데 제목·알 수 없는 칸: 같은 칸이면 잇는다(가운데는 아래에서 다시 봄)


def _join(parts: list[tuple[int, str]], amb: list[tuple[int, str]], hyphens: list[int] | None = None) -> str:
    out = ""
    for k, (i, text) in enumerate(parts):
        text = text.lstrip(BLANK)
        if k and out.endswith(PCI):
            amb.append((parts[k - 1][0], "줄 끝 ⠤: 나눈 꼴인지 원래 하이픈인지 모름 — 하이픈째 이어 붙임"))
            if hyphens is not None:
                hyphens.append(len(out) - 1)
            out += text
        else:
            out += (BLANK if k else "") + text
    return out


def _centered(line: str, width: int, side: int, row_width: int | None = None) -> bool:
    """가운데 정렬 줄인가: 양옆 빈칸이 side칸 이상(R04-022, §4.4.2)이고 왼쪽 빈칸이 (줄 최대 칸 수 − 글 길이) ÷ 2와
    1칸 안으로 같음.

    row_width: 쪽 번호가 있는 줄에서 그 줄에 쓸 수 있는 칸 수. 가운데는 줄 최대 칸 수로 재되, 번호 앞 빈칸 자리를
    넘으면 왼쪽으로 당겨 놓으므로(서명 줄·running head, R01-064·071) 왼쪽 빈칸은 그만큼 작을 수 있고, 오른쪽 여백은
    번호 앞 빈칸이 대신한다.
    """
    lead, n = _lead(line), len(line.lstrip(BLANK))
    room = width if row_width is None else row_width
    want = min(max((width - n) // 2, side), room - n)
    right = side if room == width else 0
    return lead >= max(side, 1) and room - lead - n >= right and abs(lead - want) <= 1


def _make(cur, in_note, blank, width, start, item_runover, amb, side, row_width=None) -> Block:
    """width는 줄 최대 칸 수, side는 가운데 줄 양옆 최소 빈칸(가운데 정렬 판단)."""
    first_i, first = cur[0]
    lead = _lead(first)
    last_i = cur[-1][0]
    if in_note:
        paras, part, hy = [], [], []
        for i, text in cur:
            if text.startswith("\x00"):
                hy.append([])
                paras.append(_join(part, amb, hy[-1]))
                part = [(i, text[1:])]
            else:
                part.append((i, text))
        hy.append([])
        paras.append(_join(part, amb, hy[-1]))
        return Block("footnote", paras[0], first_i, last_i, blank, paras=paras, hyphens=hy[0], para_hyphens=hy)
    hyphens: list[int] = []
    text = _join(cur, amb, hyphens)
    leads = {_lead(t) for _, t in cur[1:]}
    centered = all(_centered(t, width, side, row_width(k) if row_width else None) for k, t in cur)
    if lead == start["para_indented"] and leads <= {0}:
        kind = "para_indented"
    elif lead == 0:
        kind = "list_item" if leads == {item_runover} else "para_blocked"
    elif lead in (start["heading_cell5"], start["heading_cell7"]) and (not centered or (len(cur) > 1 and leads == {lead})):
        # cell 제목의 이월 줄은 같은 칸(5-5·7-7). 줄마다 칸이 다른 가운데 줄들은 가운데 제목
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
    return Block(kind, text, first_i, last_i, blank, hyphens=hyphens)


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
        if b.kind == "list_item" and b.last_line > b.first_line:
            continue                         # 3칸 이월 줄이 있으면 목록 항목(단락의 뒷부분은 이월 줄이 1칸)
        prev = next((p for p in reversed(blocks[:k - 1]) if p.kind not in ("page", "footnote")), None)
        if prev is not None and prev.kind in ("para_indented", "para_blocked"):
            b.kind, b.cont = prev.kind, True
        elif prev is None:
            amb.append((b.first_line, "쪽 바뀜 표시 뒤 1칸 블록: 앞 단락이 구간 밖이라 이어짐인지 모름 — 새 블록으로 봄"))


_NUMBER_CELLS = "[⠁-⠿]*⠼[⠁-⠿]+"         # 쪽 번호 꼴: 앞 글자(이어지는 쪽 a…)·숫자 표시·숫자, 결합 번호의 ⠤ 포함


def _split_number(line: str, min_blank: int) -> tuple[str, str | None]:
    """줄 오른쪽 끝 쪽 번호(앞 빈칸 min_blank칸 이상)를 떼어 (나머지, 번호)로 (R01-094·143)."""
    m = re.match(f"^(.*?){BLANK}{{{min_blank},}}({_NUMBER_CELLS})$", line.rstrip(BLANK))
    if not m:
        return line.rstrip(BLANK), None
    return m.group(1), m.group(2)


def _running_heads(pages: list[list[str]], cfg: Config) -> set[str]:
    """둘째 쪽부터의 1줄 중 running head로 볼 글(번호 뗀 줄). 설정이 켜져도 표제가 없으면 엔진은 1줄에 본문을 놓으므로
    설정만 믿지 않는다: 앞 빈칸이 min_blank칸 이상(R01-071)이고 두 쪽 이상 같거나(쪽이 둘뿐이면 하나) 그런 줄만.
    둘째 쪽부터 1줄이 모두 비었으면 빈 글("")도 running head 자리로 본다."""
    if not cfg.running_head:
        return set()
    mb = cfg.min_blank_before_number
    firsts = [_split_number(p[0], mb)[0] for p in pages[1:] if p]
    # 글만 견줌: 가운데 자리는 쪽 번호 길이에 따라 왼쪽으로 당겨질 수 있음(R01-071)
    cand = [t.strip(BLANK) for t in firsts if t.strip(BLANK) and _lead(t) >= mb]
    need = 1 if len(firsts) == 1 else 2
    heads = {t for t in set(cand) if cand.count(t) >= need}
    if heads or (firsts and not any(t.strip(BLANK) for t in firsts)):
        heads.add("")                       # 빈 1줄: 쪽 번호와 함께 한 줄에 넘쳐 running head를 뺀 자리(RUNNING_HEAD_TOO_LONG)
    return heads


def unformat_pages(pages: list[list[str]], cfg: Config) -> tuple[Unformatted, list[dict]]:
    """완성된 점자 쪽들(유니코드)에서 쪽 틀을 걷고 블록을 되찾는다 (왕복 검증 RT-1, 12-21).

    - 1줄 오른쪽 끝 원본 쪽 번호와 마지막 줄 오른쪽 끝 점자 쪽 번호를 떼고, 그 줄에 쓸 수 있던 칸 수로 줄 채움을 판단한다.
    - running head(설정이 켜졌고 둘째 쪽부터 1줄에 같은 가운데 글이 되풀이될 때)는 그 1줄을 통째로 뗀다(R01-070).
    - 본문 1쪽의 첫 블록이 가운데 정렬이면 서명 줄(title, R01-064)로 본다.
    돌려줌: (걷어낸 결과, 쪽마다 {"print": 원본 쪽 번호 점자, "braille": 점자 쪽 번호 점자}).
    """
    last = cfg.lines_per_page - 1
    rows: list[str] = []
    widths: list[int] = []
    ignore: set[int] = set()
    frames: list[dict] = []
    heads = _running_heads(pages, cfg)
    for pi, page in enumerate(pages):
        frame: dict = {"print": None, "braille": None}
        for li, line in enumerate(page):
            w = cfg.cells_per_line
            if li in (0, last):
                line, num = _split_number(line, cfg.min_blank_before_number)
                if num is not None:
                    frame["print" if li == 0 else "braille"] = num
                    w -= len(num) + cfg.min_blank_before_number
            if li == 0 and pi > 0 and line.strip(BLANK) in heads and (not line.strip(BLANK) or _lead(line) >= cfg.min_blank_before_number):
                ignore.add(len(rows))                        # running head 줄: 번호만 읽고 줄은 없는 것으로 (R01-070)
            rows.append(line)
            widths.append(w)
        frames.append(frame)
    # 쪽 번호 때문에 짧은 1·25줄이 비었고 다음 글 줄의 첫 낱말이 그 줄에 들어가지 않으면, 블록 사이 빈 줄이 아니라
    # 낱말을 나누지 않으려고 비운 자리 (history.md 12-15 「쪽 번호 줄에만 못 들어가는 낱말」, R01-088)
    for pi in range(len(pages)):
        for li in (0, last):
            i = pi * cfg.lines_per_page + li
            if i >= len(rows) or rows[i].strip(BLANK) or i in ignore or widths[i] == cfg.cells_per_line:
                continue
            k = next((k for k in range(i + 1, len(rows)) if k not in ignore and rows[k].strip(BLANK)), None)
            if k is not None and k - i <= 2:
                body = rows[k].lstrip(BLANK)
                word = body.split(BLANK, 1)[0]
                if word == body and word.endswith((PCI, CONTINUATION)):
                    word += BLANK * widths[i]    # 줄 전체가 나뉜 낱말의 윗조각: 실제 낱말은 그 줄보다 긺
                q = next((q for q in range(i - 1, -1, -1) if q not in ignore), None)
                # 앞 글 줄이 그 낱말을 받을 수 있었으면(꽉 차지 않음) 이어지는 글이 아니므로 블록 사이 빈 줄
                # (쪽 끝 빈 줄 이월 R01-158 등)
                joined_text = q is None or not rows[q].strip(BLANK) or _full(rows[q], rows[k], widths[q])
                if _lead(rows[k]) + len(word) > widths[i] and joined_text:
                    ignore.add(i)
    new_print = {pi * cfg.lines_per_page for pi in range(1, len(frames))
                 if frames[pi]["print"] is not None and frames[pi]["print"].startswith(NUM)}
    r = unformat(rows, cfg, widths, ignore, new_print)
    if r.blocks and r.blocks[0].first_line == 0 and r.blocks[0].kind == "heading_center":
        r.blocks[0].kind = "title"
    # 점자 쪽 첫머리에서 시작한 원본 쪽: 쪽 바뀜 표시 없이 1줄 번호만 바뀜(이어지는 쪽 글자 없음) (R01-095·111)
    n_lines = cfg.lines_per_page
    for pi in range(1, len(frames)):
        num = frames[pi]["print"]
        if num is None or not num.startswith(NUM):
            continue
        page = _page_of(num)
        if page is None:
            r.ambiguous.append((pi * n_lines, "쪽 첫머리 원본 쪽 번호를 읽지 못함"))
            continue
        at = next((k for k, b in enumerate(r.blocks) if b.first_line >= pi * n_lines), len(r.blocks))
        prev = r.blocks[at - 1] if at else None
        if prev is not None and prev.kind == "page" and prev.first_line >= (pi - 1) * n_lines + n_lines - 1:
            continue                                         # 바로 앞 쪽 끝 표시와 같은 경계
        r.blocks.insert(at, Block("page", num, pi * n_lines, pi * n_lines, False, page=page))
        empty = 0                                            # 앞 점자 쪽 끝의 빈 줄 수
        for k in range(pi * n_lines - 1, (pi - 1) * n_lines - 1, -1):
            if k in ignore or rows[k].strip(BLANK):
                break
            empty += 1
        if at + 1 < len(r.blocks) and r.blocks[at + 1].first_line == pi * n_lines and empty <= 1:
            # 앞 점자 쪽 끝 빈 줄 하나는 블록 사이 빈 줄이 아니라 쪽 바뀜 표시와 본문 한 줄이 들어가지 않아 비운 자리
            # (R01-102). 둘 이상이면 이어지는 단락(표시 + 한 줄 = 두 줄)은 들어갔을 것이므로 새 블록 앞 빈 줄로 둔다
            r.blocks[at + 1].blank_before = False
    _settle_continued(r.blocks, r.ambiguous)
    r.ambiguous[:] = list(dict.fromkeys(r.ambiguous))      # 이어짐을 두 번 정해 같은 모호함이 겹치지 않게
    return r, frames


def to_ir(r: Unformatted) -> tuple[dict, dict[str, str]]:
    """걷어낸 블록 → (IR, 사전 번역기 항목). 글은 블록 번호 열쇠(b3, f5a …)이고 점자는 사전에 담는다.

    알 수 없는 블록은 블록 단락으로 넣는다(다시 놓으면 다를 수 있음 — ambiguous에 이미 있음).
    """
    body: list[dict] = []
    root = body
    stack: list[list[dict]] = []             # 열린 상자의 바깥 body들 (상자선 → box, 12-29)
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
        if b.kind in ("box_top", "box_outer_top"):
            node = {"type": "box", "children": []}
            body.append(node)
            stack.append(body)
            body = node["children"]
            continue
        if b.kind in ("box_bottom", "box_outer_bottom"):
            if stack:
                inner, body = body, stack.pop()
                if not inner:                # 빈 상자는 남기지 않음 (IR은 children이 있어야 함)
                    body.pop()
            continue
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
    while stack:                             # 닫히지 않은 상자는 끝에서 닫음
        inner, body = body, stack.pop()
        if not inner:
            body.pop()
    return {"meta": {}, "body": root}, entries

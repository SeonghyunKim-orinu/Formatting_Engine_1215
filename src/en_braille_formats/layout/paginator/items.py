"""쪽 채우기의 입력 — 블록 · 원본 쪽 표시 · 빈 줄, IR + 점역 결과 → 블록 목록 (format_ir ②)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ...common.alerts import Alerts
from ...common.config import Config
from ...model import ir
from .. import numbers
from ...translate.ueb import Translation
from .symbols import TERMINATION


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


_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}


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
    """원본 쪽 번호가 1줄 본문 자리를 남기는지 (12-17 P3, R01-094). 어느 원본 쪽이든 점자 쪽 1줄에 올 수 있으므로
    1줄에 쓸 수 있는 칸 수가 설정의 가장 큰 시작·이월 칸보다 작으면 쪽을 만들 수 없다 → 원인을 말하는 ValueError."""
    if node.kind == "unnumbered" or not node.n:
        return
    label = numbers.print_label(node.n, node.last if node.kind in ("combined", "facing") else None)
    need = max(max(b.first, b.runover, b.next_para_first or 1, b.next_para_runover or 1)
               for b in cfg.blocks.values() if b.align != "center")
    room = cfg.cells_per_line - len(label) - cfg.min_blank_before_number
    if room < need:
        raise ValueError(f"원본 쪽 번호가 너무 깁니다: {node.n!r}는 점자 {len(label)}칸 + 앞 빈칸 "
                         f"{cfg.min_blank_before_number}칸이라 1줄에 {max(room, 0)}칸만 남음(시작 칸 {need}까지 필요, "
                         "R01-094) — 원고의 쪽 번호를 확인해야 함")


def build_blocks(doc: ir.Document, tr: Translation, cfg: Config, alerts: Alerts,
                 note_tr: Callable[[list[str]], list[str]] | None = None) -> list[Item]:
    """IR과 점역 결과로 쪽 채우기 블록 목록을 만든다 (format_ir ②). note_tr: 표의 전사자 주·열 제목(쌍점) 점역 (12-24 표)."""
    from .tables import layout_table          # tables가 Block을 이어받으므로 여기서 부른다 (순환 import 피함)
    items: list[Item] = []
    paras = [n for n in doc.body if isinstance(n, ir.Para)]
    all_blocked = bool(paras) and all(p.style == "blocked" for p in paras)
    if all_blocked:
        alerts.add("BLOCK_TO_INDENTED", "문서 전체", ("R01-082",), "원고 전체가 블록 단락이라 들여쓴 단락(3-1)으로 바꿈")
    prev: tuple[str, int, str] | None = None            # (번호 종류, 값, 번호) — 앞 원본 쪽
    for i, node in enumerate(doc.body):
        t = tr.nodes.get(i)
        if isinstance(node, ir.Page):
            items.append(PageMark(node.n, node.last, node.kind, i))
            prev = _check_order(prev, node, alerts)
            _check_label_room(node, cfg)
            _check_label_words(node, i, alerts)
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
            if not node.rows:                   # 병합 칸·표 속 표·그림 등 — 리더가 rows를 주지 않은 표
                alerts.add("TABLE_SKIPPED", f"블록 {i}", (), "병합 칸·표 속 표·그림이 든 표는 아직 배치하지 않음")
                continue
            tb = layout_table(node, t.units, i, cfg, note_tr, alerts)   # 단순 표 (12-24 /expand-scope 표)
            if tb is not None:
                items.append(tb)
        elif isinstance(node, ir.Image):
            alerts.add("IMAGE_SKIPPED", f"블록 {i}", (), "원고의 그림을 배치하지 않음 (C-9)")
    return items

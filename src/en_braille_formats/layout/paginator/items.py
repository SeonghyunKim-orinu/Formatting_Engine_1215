"""쪽 채우기의 입력 — 블록 · 원본 쪽 표시 · 빈 줄, IR + 점역 결과 → 블록 목록 (format_ir ②)."""
from __future__ import annotations

from dataclasses import dataclass

from ...common.alerts import Alerts
from ...common.config import Config
from ...model import ir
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

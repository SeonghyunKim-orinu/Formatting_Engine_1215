"""쪽 채우기의 출력 — 채운 쪽, 줄마다의 기록(점자 보존 검사용), 결과 묶음."""
from __future__ import annotations

from dataclasses import dataclass

from ...common.alerts import Alerts
from ..lines import Split
from .items import Item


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


@dataclass
class FillResult:
    """쪽 채우기 결과: 채운 쪽들, 줄 기록(점자 보존·줄 끝 검사용), 블록 목록, 알림."""
    pages: list[Page]
    placements: list[Placement]
    blocks: list[Item]
    alerts: Alerts

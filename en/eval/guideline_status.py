"""docs/guideline/guideline_status.md 읽기 — 지침 조항 구현 현황표 (ko 와 같은 꼴, 12-24).

행: | id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
시험 없는 활용 규칙의 옛 A/B/C 분류(docs/rule_coverage.md, 12-24에 이 표로 옮김)는 상태·비고로 읽는다:
- B (1차 범위 밖, 엔진이 만들지 않는 블록·설정): 비고가 「1차 범위 밖 —」로 시작
- C (사람 판단·원칙·번역기 몫): 비고가 「엔진 몫 아님 —」로 시작
- A (지금 시험할 수 있음): 그 밖의 완료 아닌 행
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "docs" / "guideline" / "guideline_status.md"
COLUMNS = ("id", "조항", "요지", "상태", "구현 위치", "시험", "비고", "심각도")
STATES = ("완료", "일부", "구현·시험 없음", "미구현", "사람 판단", "범위 밖")
B_NOTE, C_NOTE = "1차 범위 밖 —", "엔진 몫 아님 —"


def rows(path: Path = STATUS) -> list[dict[str, str]]:
    """현황표의 규칙 행 (머리 행·집계 표 빼고)."""
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| R") and line.count("|") >= len(COLUMNS) + 1:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append(dict(zip(COLUMNS, cells)))
    return out


def klass(row: dict[str, str]) -> str | None:
    """완료가 아닌 행의 옛 A/B/C 분류. 완료면 None."""
    if row["상태"] == "완료":
        return None
    if row["비고"].startswith(B_NOTE):
        return "B"
    if row["비고"].startswith(C_NOTE):
        return "C"
    return "A"


def classes(path: Path = STATUS) -> dict[str, str]:
    """{규칙 번호: A/B/C} — 완료가 아닌 행만."""
    return {r["id"]: k for r in rows(path) if (k := klass(r))}

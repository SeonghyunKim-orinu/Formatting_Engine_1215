"""알림 — findings·asks·engine_errors (층 0). 코드는 2차 기획서 2.3 표의 12종 + MATH_UNREAD(12-17 사용자 결정) + PRIVATE_USE_CHAR(12-29 W46)
+ PAGE_LABEL_CHANGED(12-21 사용자 결정)만 씁니다."""
from __future__ import annotations

from dataclasses import dataclass, field

FINDINGS = {
    "FORCED_SPLIT", "CUT_UNSURE", "PARA_ONLY_MAPPING", "PAGE_SPLIT_WORD", "HEADING_AS_PARA",
    "NESTED_LIST", "FOOTNOTE_PLACED", "IMAGE_SKIPPED",
    "PAGE_LABEL_CHANGED",
    "TABLE_REFORMATTED",    # 12-24 사용자 결정: 표를 목록형으로 바꿈(§11.16), 열 제목 행 표시가 없어 첫 행을 열 제목으로 봄   # 12-21: 쪽 번호 표기를 바꿈 — 앞 낱말 → 대문자 한 글자(R01-125), 인쇄 하이픈 뺌(R01-124). 전사자 주에 적을 것
}
ASKS = {"TABLE_SKIPPED", "PAGE_COUNT_MISMATCH", "BLOCK_TO_INDENTED", "RUNNING_HEAD_TOO_LONG",
        "MATH_UNREAD",     # 12-17 M3: 원고 수식을 다 읽지 못함, N2: 원고 글자 \\( \\)가 ueb에서 수식으로 읽힘 — 사람이 확인
        "PRIVATE_USE_CHAR"}   # 12-29 W46: 사용자 정의 영역 글자(기호 글꼴·PDF 글리프) — 뜻을 사람이 확인


@dataclass(frozen=True)
class Alert:
    """알림 하나: 코드, 위치(블록 번호 또는 점자 쪽·줄), 관련 규칙 번호, 설명."""

    code: str
    where: str
    rules: tuple[str, ...] = ()
    message: str = ""

    @property
    def group(self) -> str:
        """이 알림이 findings(규칙대로 했지만 확인할 곳)인지 asks(사람이 정할 질문)인지."""
        return "findings" if self.code in FINDINGS else "asks"

    def __post_init__(self):
        """정해진 코드(2차 기획서 2.3의 12종 + MATH_UNREAD + PAGE_LABEL_CHANGED + TABLE_REFORMATTED + PRIVATE_USE_CHAR) 밖의 코드는 만들 때 막는다."""
        if self.code not in FINDINGS | ASKS:
            raise ValueError(f"정해지지 않은 알림 코드: {self.code} (2차 기획서 2.3)")


@dataclass
class Alerts:
    """알림 모음. findings·asks로 나눠 내보낸다."""

    items: list[Alert] = field(default_factory=list)

    def add(self, code: str, where: str, rules: tuple[str, ...] | list[str] = (), message: str = "") -> None:
        """알림 하나를 더한다 (코드, 위치, 관련 규칙 번호, 설명)."""
        self.items.append(Alert(code, where, tuple(rules), message))

    def extend(self, other: "Alerts") -> None:
        """다른 알림 모음을 뒤에 잇는다."""
        self.items.extend(other.items)

    def findings(self) -> list[Alert]:
        """findings 알림만 순서대로."""
        return [a for a in self.items if a.group == "findings"]

    def asks(self) -> list[Alert]:
        """asks 알림만 순서대로."""
        return [a for a in self.items if a.group == "asks"]

    def codes(self) -> list[str]:
        """모든 알림의 코드 목록 (시험·집계용)."""
        return [a.code for a in self.items]

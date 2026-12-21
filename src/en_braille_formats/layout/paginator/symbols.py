"""엔진이 직접 만드는 점자 — 쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구 (R01-042~049·095, R16-013, §1.5).

엔진 규칙: 엔진이 만드는 점자는 이것들과 쪽 번호(numbers), 나눈 꼴의 ⠤뿐입니다.
"""
from __future__ import annotations

from ...common.brf import to_unicode
from ...common.config import Config
from .. import numbers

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

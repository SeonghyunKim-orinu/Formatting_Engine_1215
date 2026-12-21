"""긴 가운데 제목을 고른 길이의 줄로 나누기 (R04-023, Example 4-8)."""
from __future__ import annotations

from functools import lru_cache

from ...common.brf import BLANK, NEM_CLOSE, NEM_OPEN
from ..lines import ADDRESS_MARKS, make_line


def _balance(text: str, cap: int) -> list[str]:
    """가운데 제목을 고른 길이의 줄들로 나눈다 (R04-023, Example 4-8).

    줄 수는 줄 만들기(가장 많이 채우기)와 같게 두고, 그 줄 수 안에서 가장 긴 줄이 가장 짧도록
    빈칸 자리를 고른다. 같으면 앞줄이 긴 쪽. 한 줄에 들어가거나 칸 수보다 긴 낱말이 있으면 빈 목록
    (그때는 make_line 그대로). 「논리적인 자리」(R04-023 후단)는 엔진이 알 수 없어 길이만 본다.
    Nemeth 수식이나 컴퓨터 주소가 든 제목도 빈 목록: 수식·주소 줄 바꾸기 규칙이 제목 줄 고르기보다 앞선다
    (Nemeth 4.8.1 「4.8.2가 이 선택보다 앞선다」, GTM 17.2, 12-17 N3).
    """
    words = text.split(BLANK)
    if len(text) <= cap or any(len(w) > cap for w in words) or "" in words:
        return []
    if NEM_OPEN in text or NEM_CLOSE in text or any(m in text for m in ADDRESS_MARKS):
        return []
    k, rest = 0, text
    while rest:
        rest = make_line(rest, 1, cap).rest
        k += 1
    n = len(words)
    lens = [len(w) for w in words]

    def span(i: int, j: int) -> int:                  # words[i:j]를 한 줄로
        """words[i:j]를 한 줄로 이었을 때의 칸 수(낱말 사이 빈칸 포함)."""
        return sum(lens[i:j]) + (j - i - 1)

    @lru_cache(maxsize=None)
    def best(i: int, m: int) -> tuple[int, tuple[int, ...]]:
        """words[i:]를 m줄로: (가장 긴 줄, 끊는 자리들)."""
        if m == 1:
            w = span(i, n)
            return (w, ()) if w <= cap else (cap + 1, ())
        out = (cap + 1, ())
        for j in range(n - m + 1, i, -1):              # 앞줄이 긴 쪽부터
            w = span(i, j)
            if w > cap:
                continue
            sub, cuts = best(j, m - 1)
            cand = (max(w, sub), (j, *cuts))
            if cand[0] < out[0]:
                out = cand
        return out

    worst, cuts = best(0, k)
    if worst > cap:
        return []
    bounds = (0, *cuts, n)
    return [BLANK.join(words[a:b]) for a, b in zip(bounds, bounds[1:])]

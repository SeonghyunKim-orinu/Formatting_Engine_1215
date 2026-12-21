"""원본 쪽 번호와 점자 쪽 번호 문자열 (층 1, 할 일 1-3).

쪽 번호는 서식 엔진이 직접 만듭니다(2차 기획서 4.6, 피드백 B-6). 결과는 유니코드 점자입니다.
규칙: R01-111~126(원본 쪽 번호), R01-136~143(점자 쪽 번호).
"""
from __future__ import annotations

import re

from ..common.brf import to_unicode

_NUM = to_unicode("#")            # 숫자 표시 ⠼
_CAP = to_unicode(",")            # 대문자 표시 ⠠
_G1 = to_unicode(";")             # 1급 표시 ⠰
_RANGE = to_unicode("-")          # 결합 번호의 이음표 ⠤
_DIGIT = {d: to_unicode(c) for d, c in zip("1234567890", "abcdefghij")}
_LETTER = {c: to_unicode(c) for c in "abcdefghijklmnopqrstuvwxyz"}
_HYPHENS = "-‐‑–—"                # 인쇄 하이픈·줄표: 쪽 번호에서는 뺌 (R01-124)
_WORD_NUM = re.compile(r"^([A-Za-z]+)\s+(\S.*)$")   # 쪽 번호 앞 낱말: Reference 1 (R01-125)


def cont_letters(cont: int) -> str:
    """이어지는 쪽 순번(1=a … 26=z, 27=aa …)의 글자. 1급 표시 없이 (R01-112·113)."""
    if cont < 0:
        raise ValueError(f"이어지는 쪽 순번은 0 이상이어야 합니다: {cont}")
    if cont == 0:
        return ""
    letter = "abcdefghijklmnopqrstuvwxyz"[(cont - 1) % 26]
    return _LETTER[letter] * ((cont - 1) // 26 + 1)


def omitted_hyphen(label: str) -> bool:
    """쪽 번호 표기에 점자에서 빼는 인쇄 하이픈이 있는가 (R01-124, 알림용)."""
    return any(c in _HYPHENS for c in label)


def word_letter(label: str) -> str:
    """쪽 번호 앞 낱말을 대문자 한 글자로: Reference 1 → R1 (R01-125, §1.13.1 d). 낱말이 없으면 그대로."""
    m = _WORD_NUM.match(label.strip()) if label else None
    return m.group(1)[0].upper() + m.group(2) if m else label


def _label(label: str) -> str:
    """인쇄 쪽 번호 표기 하나를 점자로. 글자·숫자 조합 (R01-122~125).

    인쇄 하이픈은 빼되 그 자리에서 묶음을 끊어 숫자 표시를 다시 붙인다(6-12 → #f#ab).
    """
    if not label or not label.strip():
        raise ValueError("쪽 번호 표기가 비어 있습니다")
    label = word_letter(label)
    parts = "".join("-" if c in _HYPHENS else c for c in label.strip()).split("-")
    if not all(parts):
        raise ValueError(f"쪽 번호 표기가 잘못되었습니다: {label!r}")
    return "".join(_part(p, label) for p in parts)


def _part(s: str, label: str) -> str:
    """쪽 번호 한 조각(빈칸으로 나뉜 부분)을 점자로: 숫자 묶음은 숫자 표시 + 숫자, 글자 묶음은 글자(숫자 뒤 a~j 글자는 1급 표시) (R01-111~126)."""
    out: list[str] = []
    i, prev = 0, ""                    # prev: 직전 묶음 종류 digit | letter
    while i < len(s):
        c = s[i]
        j = i
        if c.isdigit():
            while j < len(s) and s[j].isdigit():
                j += 1
            out.append(_NUM + "".join(_DIGIT[d] for d in s[i:j]))
            prev = "digit"
        elif c.isascii() and c.isalpha():
            while j < len(s) and s[j].isascii() and s[j].isalpha():
                j += 1
            run = s[i:j]
            if run.isupper() and len(run) >= 2:
                out.append(_CAP * 2 + "".join(_LETTER[x.lower()] for x in run))
            else:
                part = []
                for k, x in enumerate(run):
                    if x.isupper():
                        part.append(_CAP + _LETTER[x.lower()])
                    elif k == 0 and prev == "digit" and x in "abcdefghij":
                        part.append(_G1 + _LETTER[x])   # 숫자 뒤 a~j는 1급 표시
                    else:
                        part.append(_LETTER[x])
                out.append("".join(part))
            prev = "letter"
        else:
            raise ValueError(f"쪽 번호에 쓸 수 없는 글자: {c!r} ({label!r})")
        i = j
    return "".join(out)


def print_label(first: str, last: str | None = None, cont: int = 0) -> str:
    """원본 쪽 번호 문자열. last가 있으면 결합 번호(25-29, 44-45), cont는 이어지는 쪽 순번.

    결합 번호의 이어지는 쪽에 실제 쪽만 쓸지(R01-116)는 부르는 쪽(paginator)이 정해 넘깁니다.
    """
    s = _label(first)
    if last is not None:
        a, b = _WORD_NUM.match(first.strip()), _WORD_NUM.match(last.strip())
        if a and b and a.group(1).lower() == b.group(1).lower():
            last = b.group(2)                 # 같은 낱말의 결합 번호는 끝 번호만: Reference 1-6 → R1-6 (Example 1-13)
        s += _RANGE + _label(last)
    return cont_letters(cont) + s


def braille_label(n: int, prefix: str = "") -> str:
    """점자 쪽 번호. 본문은 1부터, 전사자 작성 쪽 t·앞부분 p 접두 (R01-136~143)."""
    if n < 1:
        raise ValueError(f"점자 쪽 번호는 1부터입니다: {n}")
    if prefix not in ("", "t", "p"):
        raise ValueError(f"점자 쪽 번호 접두는 t, p만 됩니다: {prefix!r}")
    return (_LETTER[prefix] if prefix else "") + _NUM + "".join(_DIGIT[d] for d in str(n))


def number(n: int) -> str:
    """숫자 하나를 점자로 (권 번호 등)."""
    if n < 0:
        raise ValueError(f"음수는 쓸 수 없습니다: {n}")
    return _NUM + "".join(_DIGIT[d] for d in str(n))

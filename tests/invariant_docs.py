"""불변식 시험용 무작위 원고 생성기 (12-22 /fix-page-loss P4).

`검증 기록/독립검사_1222/gen.py`를 옮겨 정리한 것. `scripts/fuzz_layout.py`와 일부러 따로 둔다 — 같은 생성기로
엔진을 시험하고 고치면 같은 맹점이 생긴다(12-22 지시). 엔진 모듈은 쓰지 않고 IR(dict)과 가짜 번역기만 만든다.

글자 약속 (판정이 엔진 기록 없이 결과 쪽만 보고 가를 수 있게):
- 본문 낱말은 a~h만 쓴다 → 결과에서 i·v·x만으로 된 낱말은 로마 숫자 쪽 번호, ⠼가 든 낱말은 숫자 쪽 번호.
- running head는 w·y·z만 쓴다 → 결과에서 그 글자만으로 된 낱말은 running head.
- 각주 표시는 `*` → 점자 ⠲(가짜 번역기가 글자 밖 기호를 모두 ⠲로).
"""
from __future__ import annotations

import random

BLANK = "⠀"
_DOTS = [1, 3, 9, 25, 17, 11, 27, 19, 10, 26, 5, 7, 13, 29, 21, 15, 31, 23, 14, 30, 37, 39, 58, 45, 61, 53]
LETTER = {c: chr(0x2800 + v) for c, v in zip("abcdefghijklmnopqrstuvwxyz", _DOTS)}
DIGIT = {str(i): LETTER["jabcdefghi"[i]] for i in range(10)}
ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]
BODY_LETTERS = "abcdefgh"
HEAD_LETTERS = "wyz"


class Tr:
    """글자 → 같은 글자의 점자(grade 1 흉내). 빈칸·줄바꿈 → U+2800, 그 밖의 기호 → ⠲. 조각을 다시 점역해도 같다."""

    def translate(self, texts: list[str]) -> list[str]:
        return ["".join(LETTER.get(ch, BLANK if ch in " \n" else "⠲") for ch in t.lower()) for t in texts]


def _words(rng: random.Random, lo: int, hi: int, letters: str = BODY_LETTERS, maxlen: int = 8) -> str:
    return " ".join("".join(rng.choice(letters) for _ in range(rng.randint(1, maxlen)))
                    for _ in range(rng.randint(lo, hi)))


def doc(rng: random.Random, running_head: bool = False) -> dict:
    """원본 쪽(번호·번호 없음·결합·로마 숫자)·단락·제목·목록·각주·문맥 전환·종결선·표·그림을 섞은 IR."""
    body: list[dict] = []
    n = rng.choice([1, 5, 12, 99, 147])
    roman = rng.random() < .15
    ri = 0

    def page() -> None:
        nonlocal n, ri
        r = rng.random()
        if r < .12:
            body.append({"type": "page", "kind": "unnumbered"})
            return
        if roman and ri < len(ROMAN) - 2 and rng.random() < .5:
            body.append({"type": "page", "n": ROMAN[ri]})
            ri += 1
            return
        n += rng.choice([1, 1, 1, 2, 3])
        if r < .2:
            body.append({"type": "page", "kind": "combined", "n": str(n), "last": str(n + 2)})
            n += 2
        else:
            body.append({"type": "page", "n": str(n)})

    if rng.random() < .8:
        page()
    for _ in range(rng.randint(1, 25)):
        r = rng.random()
        if r < .18:
            page()
        elif r < .48:
            body.append({"type": "para", "style": rng.choice(["indented", "blocked"]),
                         "text": _words(rng, 1, rng.choice([5, 40, 120]))})
        elif r < .62:
            body.append({"type": "heading", "level": rng.randint(1, 3), "text": _words(rng, 1, rng.choice([3, 12, 40]))})
        elif r < .74:
            body.append({"type": "list", "items": [{"text": _words(rng, 1, rng.choice([4, 15]))}
                                                   for _ in range(rng.randint(1, 6))]})
        elif r < .86:
            body.append({"type": "footnote", "mark": "*",
                         "text": "\n".join(_words(rng, 1, rng.choice([5, 30, 90])) for _ in range(rng.choice([1, 1, 2])))})
        elif r < .93:
            body.append({"type": "break", "kind": rng.choice(["context", "termination"])})
        elif r < .96:
            body.append({"type": "table"})
        else:
            body.append({"type": "image"})
    meta: dict = {}
    if running_head:
        meta["running_head"] = _words(rng, 1, 3, HEAD_LETTERS, 5)
    return {"meta": meta, "body": body}


def label_braille(n: str) -> str:
    """원본 쪽 번호 글자 → 점자 (숫자는 ⠼ + a~j, 로마 숫자는 소문자 그대로)."""
    if n.isdigit():
        return "⠼" + "".join(DIGIT[c] for c in n)
    return "".join(LETTER[c] for c in n)

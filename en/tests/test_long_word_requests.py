"""긴 글자열을 나눌 때 번역기에 보내는 양 (12-29 W30).

줄보다 긴 낱말은 나눌 자리를 뒤에서부터 시험하며 윗조각·아랫조각을 번역해 본다. 전에는 줄에 들어갈 리 없는 긴 윗조각과
그 짝 아랫조각까지 모두 보내, 400자 서열 하나에 글자 39만 자(dev ueb-api 7.3초)를 보냈다. 이제
① 글자·숫자뿐인 조각이 「칸 수 × 5」 글자보다 길면 번역하지 않고 버리고(_cannot_fit),
② 탐색 자리 몇 곳을 한 번에 받아 「칸 수 + 8칸」을 넘는 자리부터 긴 쪽을 통째로 건너뛰고(_past_line),
③ 아랫조각은 윗조각이 줄에 들어갈 때만 번역한다.
모두 전에도 버려지던 자리만 건너뛰므로 고르는 자리와 점자는 같다.
"""
import random
import re

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.layout import lines

GROUP = {"with": "⠾", "ation": "⠰⠝", "the": "⠮", "ing": "⠬", "and": "⠯", "for": "⠿", "of": "⠷", "ound": "⠨⠙",
         "ment": "⠰⠞", "ch": "⠡", "st": "⠌"}
WORD = {"knowledge": "⠅", "because": "⠆⠉", "people": "⠏", "afternoon": "⠁⠋⠝"}


def _cell(c):
    if c.isdigit():
        return chr(0x2800 + ord(c) - 47)
    if c.isalpha():
        return ("⠠" if c.isupper() else "") + chr(0x2801 + (ord(c.lower()) - 97) % 60)
    return {"-": "⠤", "/": "⠸⠌", ".": "⠲", ",": "⠂", '"': "⠦"}.get(c, "⠿")


def _part(w):
    if w.lower() in WORD:
        return WORD[w.lower()]
    out, i = "", 0
    while i < len(w):
        g = next((g for g in sorted(GROUP, key=len, reverse=True) if w[i:i + len(g)].lower() == g), None)
        if g:
            out, i = out + GROUP[g], i + len(g)
            continue
        if w[i].isdigit() and (i == 0 or not w[i - 1].isdigit()):
            out += "⠼"
        out, i = out + _cell(w[i]), i + 1
    return out


class Contracting:
    """약자가 있는 흉내 번역기: 낱말 약자는 하이픈·빗금 사이 낱말 전체일 때만, 글자 묶음 약자는 낱말 안에서도."""

    def __init__(self):
        self.calls = self.chars = 0

    def translate(self, texts, **kw):
        self.calls += 1
        self.chars += sum(len(t) for t in texts)
        return ["⠀".join("".join(_part(p) if p not in "-/" else _cell(p) for p in re.split(r"([-/])", w))
                         for w in t.split()) for t in texts]


def _run(text, cells=40):
    tr = Contracting()
    res = api.run({"meta": {"language": "en", "title": None, "running_head": None},
                   "body": [{"type": "page", "n": "1"}, {"type": "para", "text": text}]}, tr,
                  overrides={"page": {"cells_per_line": cells}}, hyphenation=None)
    return res, tr


def _texts(n=24):
    r = random.Random(30)
    sy = "with ation the ing and for of ound ment ch st knowledge because people afternoon".split()
    out = []
    for _ in range(n):
        k = r.choice(["dna", "caps", "digit", "syl", "hyph", "mix"])
        m = r.randint(30, 420)
        w = {"dna": lambda: "".join(r.choice("ACGT") for _ in range(m)),
             "caps": lambda: "".join(r.choice("ABCDEFGHIJ") for _ in range(m)),
             "digit": lambda: "".join(r.choice("0123456789") for _ in range(m)),
             "syl": lambda: "".join(r.choice(sy) for _ in range(m // 5 + 1)),
             "hyph": lambda: "-".join(r.choice(sy) for _ in range(m // 8 + 2)),
             "mix": lambda: "".join(r.choice("abcdefghijklmnopqrstuvwxyz0123") for _ in range(m))}[k]()
        out.append((f"See {w} here.", r.choice([40, 32, 20])))
    return out


def test_w30_skipping_keeps_the_same_braille(monkeypatch):
    """건너뛰기(①②)를 끈 결과와 켠 결과가 같다 — 약자로 길이가 들쭉날쭉한 번역기, 칸 수 40·32·20."""
    on = [_run(t, c)[0].brf for t, c in _texts()]
    monkeypatch.setattr(lines, "MAX_LETTERS_PER_CELL", 10 ** 6)
    monkeypatch.setattr(lines, "MERGE_CELLS", 10 ** 6)
    off = [_run(t, c)[0].brf for t, c in _texts()]
    assert on == off


def test_w30_long_sequence_sends_far_less():
    """400자 DNA 서열 하나: 보내는 글자가 전(39만 자)의 10분의 1 아래."""
    seq = "".join(random.Random(30).choice("ACGT") for _ in range(400))
    res, tr = _run(f"Sequence: {seq}")
    assert not res.engine_errors and res.preserve_ok
    assert tr.chars < 40_000, tr.chars


@pytest.mark.parametrize("piece, cap, want", [("A" * 201, 40, True), ("A" * 200, 40, False),
                                              ("ab-" * 80, 40, False), ("x/" * 120, 40, False)])
def test_w30_cannot_fit_only_for_long_plain_pieces(piece, cap, want):
    assert lines._cannot_fit(piece, cap) is want

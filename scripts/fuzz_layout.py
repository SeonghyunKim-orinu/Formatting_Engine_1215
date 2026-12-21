"""무작위 원고 검사: 모든 결과가 lint·점자 보존 검사·제목 검사를 통과하고 예외가 없는지.

실행: uv run python scripts/fuzz_layout.py 600   (원고 수)
R04-029·038과 「본문이 비어 있습니다」(글이 없는 무작위 원고)는 원고 자체의 문제라 나와도 됨.
R04-016과 점자 보존 실패는 나오지 않아야 함(12-15 「남은 것」 고친 뒤 1,500개에 0건).

12-17 F1: 번역기 결과 모양과 낱말을 원고마다 바꿔 본다 (V1~V4·L1~L5가 다시 깨지지 않게).
- 결과 모양: 빈칸 U+2800 / U+0020 / 여러 빈칸·줄바꿈(\\n·\\r\\n)·탭·앞뒤 빈칸
- 낱말: 'a'만 / 여러 칸 기호(t → ⠨⠞)가 든 낱말 / 대문자(⠠)·하이픈이 든 낱말, 줄보다 긴 낱말(60~90자)
줄 끝 검사(lint.check_line_ends)가 lint에 들어 있으므로 여러 칸 기호가 줄을 걸치면 위반으로 잡힌다.
"""
import random, sys, traceback
from collections import Counter
from en_braille_formats import api
from en_braille_formats.common import config
sys.stdout.reconfigure(encoding="utf-8")

import zlib

CELL = {"a": "⠁", "b": "⠃", "t": "⠨⠞", "-": "⠤"}      # t는 여러 칸 기호 (ount ⠨⠞ 흉내)


class FakeTr:
    """원문 글자마다 정해진 점자 (조각을 다시 점역해도 같은 점자). 대문자는 ⠠ + 글자. mode는 결과의 빈칸 모양."""

    def __init__(self, mode="plain"):
        self.mode = mode

    def word(self, w):
        return "".join(("⠠" + CELL[c.lower()]) if c.isupper() else CELL[c] for c in w)

    def translate(self, texts):
        out = []
        for t in texts:
            ws = [self.word(w) for w in t.split()]
            if self.mode == "plain":
                out.append("⠀".join(ws))
            elif self.mode == "space":
                out.append(" ".join(ws))
            else:                                       # 줄바꿈·탭·여러 빈칸·앞뒤 빈칸 (같은 글은 같은 모양)
                r = random.Random(zlib.crc32(t.encode()))
                seps = [" ", "  ", "\n", "\r\n", "\t", "⠀⠀", " \n "]
                body = ws[0] if ws else ""
                for w in ws[1:]:
                    body += r.choice(seps) + w
                out.append(r.choice(["", " ", "⠀"]) + body + r.choice(["", "  ", "\n"]))
        return out


ALPHABETS = ["a", "a", "abt", "abtT-"]


def words(rng, n, maxlen, alphabet="a"):
    out = []
    for _ in range(n):
        k = rng.randint(1, maxlen)
        letters = [rng.choice(alphabet.replace("-", "")) for _ in range(k)]
        if "-" in alphabet and k >= 5 and rng.random() < .3:             # 하이픈 낱말 (앞뒤·연달아는 피함)
            for pos in sorted(rng.sample(range(2, k - 2), min(2, k - 4)), reverse=True):
                letters.insert(pos, "-")
        out.append("".join(letters))
    return " ".join(out)


def doc(rng):
    alpha = rng.choice(ALPHABETS)
    W = lambda n, m: words(rng, n, m, alpha)
    body, page = [], rng.randint(1, 300)
    body.append({"type": "page", "n": str(page)})
    for _ in range(rng.randint(1, 30)):
        r = rng.random()
        if r < 0.40: body.append({"type": "para", "style": rng.choice(["indented", "blocked"]), "text": W(rng.randint(1, 120), rng.choice([8, 12, 38, 45, 60, 90]))})
        elif r < 0.55: body.append({"type": "heading", "level": rng.randint(1, 3), "text": W(rng.randint(1, 12), 10)})
        elif r < 0.65: body.append({"type": "list", "items": [{"text": W(rng.randint(1, 20), 9)} for _ in range(rng.randint(1, 5))]})
        elif r < 0.72: body.append({"type": "footnote", "mark": "a", "text": W(rng.randint(1, 30), 9) + ("\n" + W(10, 7) if rng.random() < .3 else "")})
        elif r < 0.78: body.append({"type": "break", "kind": rng.choice(["context", "termination"])})
        else:
            page += rng.randint(1, 2)
            k = rng.choice(["normal"] * 6 + ["unnumbered", "combined", "facing"])
            node = {"type": "page", "n": None if k == "unnumbered" else str(page), "kind": k}
            if k in ("combined", "facing"): page += 1; node["last"] = str(page)
            body.append(node)
    return {"meta": {"language": "en", "title": W(rng.randint(1, 15), 9) if rng.random() < .5 else None,
                     "running_head": W(3, 6) if rng.random() < .5 else None}, "body": body}

fails = Counter(); examples = {}
N = int(sys.argv[1]) if __name__ == "__main__" and len(sys.argv) > 1 else (300 if __name__ == "__main__" else 0); cfg_rh = config.load(overrides={"page": {"running_head": True}})
for seed in range(N):
    rng = random.Random(seed); d = doc(rng)
    cfg = cfg_rh if rng.random() < .5 else None
    try:
        from en_braille_formats.model import ir; ir.validate(d)
    except Exception:
        fails["(IR 거부: 퍼즈 생성기 문제)"] += 1; continue
    try:
        res = api.format_ir(d, FakeTr(rng.choice(["plain", "space", "messy"])), cfg, hyphenation=None)
    except Exception as e:
        key = "예외 " + type(e).__name__ + ": " + str(e)[:80]; fails[key] += 1; examples.setdefault(key, (seed, traceback.format_exc()[-600:])); continue
    for v in res.lint + res.preserve_problems + res.engine_errors:
        key = v.split(":", 1)[-1].strip()[:70]; fails[key] += 1; examples.setdefault(key, (seed, v))
print("원고", N, "개")
for k, n in fails.most_common(): print(f"{n:5d}  {k}   예: seed {examples.get(k, ('-',''))[0]}")
for k, (s, t) in list(examples.items())[:3]:
    if k.startswith("예외"): print(t)

"""무작위 원고 검사: 모든 결과가 lint·점자 보존 검사·제목 검사를 통과하고 예외가 없는지.

실행: uv run python scripts/fuzz_layout.py 600   (원고 수)
R04-029·038과 「본문이 비어 있습니다」(글이 없는 무작위 원고)는 원고 자체의 문제라 나와도 됨.
R04-016과 점자 보존 실패는 나오지 않아야 함(12-15 「남은 것」 고친 뒤 1,500개에 0건).
"""
import random, sys, traceback
from collections import Counter
from en_braille_formats import api
from en_braille_formats.common import config
sys.stdout.reconfigure(encoding="utf-8")

class FakeTr:   # 낱말 'aaa' → '⠁⠁⠁' (길이 보존). 같은 글은 같은 점자
    def translate(self, texts):
        return ["⠀".join("⠁" * len(w) for w in t.split()) for t in texts]

def words(rng, n, maxlen):
    return " ".join("a" * rng.randint(1, maxlen) for _ in range(n))

def doc(rng):
    body, page = [], rng.randint(1, 300)
    body.append({"type": "page", "n": str(page)})
    for _ in range(rng.randint(1, 30)):
        r = rng.random()
        if r < 0.40: body.append({"type": "para", "style": rng.choice(["indented", "blocked"]), "text": words(rng, rng.randint(1, 120), rng.choice([8, 12, 38, 45]))})
        elif r < 0.55: body.append({"type": "heading", "level": rng.randint(1, 3), "text": words(rng, rng.randint(1, 12), 10)})
        elif r < 0.65: body.append({"type": "list", "items": [{"text": words(rng, rng.randint(1, 20), 9)} for _ in range(rng.randint(1, 5))]})
        elif r < 0.72: body.append({"type": "footnote", "mark": "a", "text": words(rng, rng.randint(1, 30), 9) + ("\n" + words(rng, 10, 7) if rng.random() < .3 else "")})
        elif r < 0.78: body.append({"type": "break", "kind": rng.choice(["context", "termination"])})
        else:
            page += rng.randint(1, 2)
            k = rng.choice(["normal"] * 6 + ["unnumbered", "combined", "facing"])
            node = {"type": "page", "n": None if k == "unnumbered" else str(page), "kind": k}
            if k in ("combined", "facing"): page += 1; node["last"] = str(page)
            body.append(node)
    return {"meta": {"language": "en", "title": words(rng, rng.randint(1, 15), 9) if rng.random() < .5 else None,
                     "running_head": words(rng, 3, 6) if rng.random() < .5 else None}, "body": body}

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
        res = api.format_ir(d, FakeTr(), cfg, hyphenation=None)
    except Exception as e:
        key = "예외 " + type(e).__name__ + ": " + str(e)[:80]; fails[key] += 1; examples.setdefault(key, (seed, traceback.format_exc()[-600:])); continue
    for v in res.lint + res.preserve_problems + res.engine_errors:
        key = v.split(":", 1)[-1].strip()[:70]; fails[key] += 1; examples.setdefault(key, (seed, v))
print("원고", N, "개")
for k, n in fails.most_common(): print(f"{n:5d}  {k}   예: seed {examples.get(k, ('-',''))[0]}")
for k, (s, t) in list(examples.items())[:3]:
    if k.startswith("예외"): print(t)

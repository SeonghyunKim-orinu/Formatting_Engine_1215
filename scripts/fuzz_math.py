"""수식 섞인 무작위 원고 검사 (로컬 ueb 엔진, 12-17 8차 예외 검증에서 만듦).

실행 (`.env`의 UEB_BRAILLE_PATH 필요, 300개에 5분쯤):
    uv run --group ueb-local python scripts/fuzz_math.py 300
    uv run --group ueb-local python scripts/fuzz_math.py --show 48     (원고 하나의 IR과 점자 쪽 보기)

원고마다 무작위로: 단락 1~6개(수식 \\(…\\) 약 15%, 돈·주소·약어 섞음), 제목(수준 1~3, 수식 포함 가능),
인쇄 쪽 경계(수식 밖은 빈칸·낱말 안, 수식 안은 빈칸만), 줄 너비 20~40칸, math_mode(nemeth / ueb_technical),
문장 나눔(sentence_mapping).

문제로 세는 것 (하나라도 있으면 종료 코드 1):
- 예외, engine_errors, lint 위반, 점자 보존 실패
- 수식 지시자 짝 깨짐(⠸⠩·⠸⠱가 겹치거나 남음) — 8차 W2에서 잡은 것
- 줄 끝이 비교 기호인데 다음 줄이 쪽 바뀜 표시가 아닌 것(Nemeth 26.2 a). 인쇄 쪽이 바로 그 뒤에서 바뀌면
  2024 개정 #3대로 그 자리이므로 문제 아님. 점자 쪽 끝과 겹치면 「확인」으로만 셈
알림 수(CUT_UNSURE·FORCED_SPLIT·PAGE_SPLIT_WORD·MATH_UNREAD)는 참고로 보여 준다. 8차 고친 뒤 300개 기준:
CUT_UNSURE 3(√ 괄호 안 경계), 문제 0.
"""
import collections
import random
import sys
import traceback

from en_braille_formats import api
from en_braille_formats.common.brf import NEM_CLOSE, NEM_OPEN, to_brf
from en_braille_formats.layout.lines import NEMETH_COMPARISON
from en_braille_formats.translate.translators import LocalUebTranslator

sys.stdout.reconfigure(encoding="utf-8")

B = "⠀"
WORDS = ("the of and a to in is was for that with as on by at from his her they this which people would "
         "government children reported according international significant meningitis computer understanding "
         "mother knowledge because should through").split()
MATH = [r"x + y = 2", r"\frac{a}{b} = c", r"\alpha + \beta \leq \gamma", r"a_{i} + b^{2}", r"\sqrt{x + 1}",
        r"a + b + c + d + e + f + g + h + i + j = k", r"\sum_{i=1}^{n} i = \frac{n(n+1)}{2}", r"x",
        r"f(x) = x^2 - 3x + 2", r"\sin x + \cos y = 1", r"p \neq q", r"n \geq 0", r"\int_0^1 x \, dx"]
EXTRA = ["$5", "$10.50", "www.example.com/a/b", "someone@example.org", "e.g.", "U.S.", "non-life-threatening",
         "(see above)"]


def para_text(rng: random.Random, n: int) -> str:
    """낱말 n개 남짓의 단락 글: 수식 구간·돈·주소·약어를 섞는다."""
    toks = []
    for _ in range(n):
        r = rng.random()
        if r < 0.15:
            toks.append(r"\(" + rng.choice(MATH) + r"\)")
        elif r < 0.2:
            toks.append(rng.choice(EXTRA))
        else:
            w = rng.choice(WORDS)
            toks.append(w.capitalize() if rng.random() < 0.1 else w)
    t = " ".join(toks)
    return t[0].upper() + t[1:] + "."


def cut_points(t: str) -> list[tuple[int, str]]:
    """인쇄 쪽이 바뀔 수 있는 자리: 수식 밖 빈칸(space)·낱말 안(none), 수식 안은 빈칸만."""
    pts, inside, i = [], False, 0
    while i < len(t):
        two = t[i:i + 2]
        if two in (r"\(", r"\)"):
            inside = two == r"\("
            i += 2
            continue
        if t[i] == " " and 0 < i < len(t) - 1:
            pts.append((i, "space"))
        elif not inside and t[i].isalpha() and i > 0 and t[i - 1].isalpha():
            pts.append((i, "none"))
        i += 1
    return pts


def make(seed: int) -> tuple[dict, dict, bool]:
    """원고 하나: (IR, 설정 덮어쓰기, sentence_mapping)."""
    rng = random.Random(seed)
    body, page = [{"type": "page", "n": "1"}], 1
    for _ in range(rng.randint(1, 6)):
        if rng.random() < 0.3:
            body.append({"type": "heading", "level": rng.choice([1, 2, 3]),
                         "text": para_text(rng, rng.randint(1, 5)).rstrip(".")})
        t = para_text(rng, rng.randint(3, 60))
        pts = cut_points(t)
        if pts and rng.random() < 0.6:
            k, join = rng.choice(pts)
            front, back = (t[:k], t[k + 1:]) if join == "space" else (t[:k], t[k:])
            page += 1
            body += [{"type": "para", "text": front}, {"type": "page", "n": str(page)},
                     {"type": "para", "text": back, "cont": True, "join": join}]
        else:
            body.append({"type": "para", "text": t})
        if rng.random() < 0.2:
            page += 1
            body.append({"type": "page", "n": str(page)})
    width = rng.choice([40, 40, 32, 24, 20])
    mode = "ueb_technical" if rng.random() < 0.2 else "nemeth"
    return ({"meta": {"language": "en", "title": None, "running_head": None}, "body": body},
            {"page": {"cells_per_line": width}, "translate": {"math_mode": mode}}, rng.random() < 0.2)


def problems(r) -> tuple[list[str], list[str]]:
    """(문제, 확인할 것). 문제는 하나라도 있으면 실패."""
    bad, check = [], []
    if r.engine_errors:
        bad.append("engine_errors")
    for v in r.lint:
        bad.append("lint: " + v.split(":", 1)[-1].strip()[:50])
    if not r.preserve_ok:
        bad.append("점자 보존 실패")
    allb = "".join("".join(p) for p in r.pages)
    depth = 0
    for k in range(len(allb) - 1):
        if allb.startswith(NEM_OPEN, k):
            depth += 1
        elif allb.startswith(NEM_CLOSE, k):
            depth -= 1
        if depth not in (0, 1):
            bad.append("수식 지시자 짝 깨짐")
            break
    for p in r.pages:
        for li, line in enumerate(p):
            s = line.strip(B)
            if not s or s.rsplit(B, 1)[-1] not in NEMETH_COMPARISON:
                continue
            nxt = p[li + 1].strip(B) if li + 1 < len(p) else ""
            if nxt[:5] and set(nxt[:5]) == {"⠤"}:
                continue                                    # 인쇄 쪽이 바로 뒤에서 바뀜 (2024 개정 #3)
            if li + 1 >= len(p) - 1:
                check.append("비교 기호로 끝난 줄이 점자 쪽 끝")
            else:
                bad.append("줄 끝이 비교 기호 (26.2 a)")
    return bad, check


def show(seed: int, tr) -> None:
    """원고 하나의 IR·알림·점자 쪽(BRF)을 보여 준다."""
    data, ov, sm = make(seed)
    r = api.format_ir(data, tr, overrides=ov, sentence_mapping=sm, end_statement=False)
    print("seed", seed, ov, "sentence_mapping" if sm else "", [(a.code, a.where) for a in r.findings + r.asks])
    for n in data["body"]:
        print("   IR", n)
    for p in r.pages:
        for line in p:
            if line.strip(B):
                print("     |" + to_brf(line))
        print("     |=====")
    print("문제·확인:", problems(r))


def main(argv: list[str]) -> int:
    tr = LocalUebTranslator()
    if argv[:1] == ["--show"]:
        for s in argv[1:]:
            show(int(s), tr)
        return 0
    n = int(argv[0]) if argv else 300
    bad, check, alerts = collections.Counter(), collections.Counter(), collections.Counter()
    examples: dict[str, int] = {}
    for seed in range(n):
        data, ov, sm = make(seed)
        try:
            r = api.format_ir(data, tr, overrides=ov, sentence_mapping=sm, end_statement=False)
        except Exception as e:
            key = f"예외 {type(e).__name__}: {str(e)[:80]}"
            bad[key] += 1
            examples.setdefault(key, seed)
            if bad[key] == 1:
                print(traceback.format_exc()[-600:])
            continue
        for a in r.findings + r.asks:
            alerts[a.code] += 1
        b, c = problems(r)
        for k in set(b):
            bad[k] += 1
            examples.setdefault(k, seed)
        for k in set(c):
            check[k] += 1
            examples.setdefault(k, seed)
    print("원고", n, "개")
    print("알림:", dict(alerts.most_common()))
    for title, cnt in (("문제", bad), ("확인", check)):
        print(f"{title}: {sum(cnt.values())}건")
        for k, v in cnt.most_common():
            print(f"{v:5d}  {k}   예: seed {examples[k]}  (--show {examples[k]})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

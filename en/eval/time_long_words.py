"""빈칸 없는 긴 글자열의 처리 시간 재기 (W30, 12-28).

줄보다 긴 낱말은 나눌 자리를 찾으려고 번역기를 여러 번 부른다. 12-24에 호출을 묶어 400자 글자열 4,034 → 26번으로
줄였고, 이 스크립트는 실제 ueb-api로 걸리는 시간과 호출 수를 잰다. 서버 주소·키는 `.env`의 UEB_API_URL · UEB_API_KEY
(저장소에 적지 않음).

    python eval/time_long_words.py            # 실제 ueb-api (.env)
    python eval/time_long_words.py --offline  # 번역기 없이 호출 수만 (흉내 번역기)
    python eval/time_long_words.py --repeat 3 --json out.json

경우마다 한 번 데워 두고(--repeat 번 재서) 가장 짧은 시간·중앙값과, 번역기 호출 수·보낸 글 수·보낸 글자 수를 낸다.
BRF 칸은 결과 점자의 해시(앞 12자리)다 — 엔진을 고치기 전후에 같으면 점자가 바뀌지 않은 것이다 (12-29 W30).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
import time

from en_braille_formats import pipeline as api
from en_braille_formats import translate as tr

META = {"language": "en", "title": None, "running_head": None}


def _cases() -> list[tuple[str, list[str], dict | None]]:
    """(이름, 단락 글들, 설정 덮어쓰기). 글은 시드로 고정."""
    r = random.Random(30)
    dna = "".join(r.choice("ACGT") for _ in range(400))
    hexes = "".join(r.choice("0123456789abcdef") for _ in range(64))
    url = "https://example.org/" + "/".join("".join(r.choice("abcdefghij") for _ in range(9)) for _ in range(20))
    word45 = "".join(r.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(45))
    prose = ("The river ran past the old mill, and the children followed it down to the stone bridge "
             "where the market stood on Saturdays. ") * 4
    return [
        ("보통 단락 (기준)", [prose], None),
        ("64자 해시", [f"Checksum {hexes} verified."], None),
        ("200자 주소", [f"See {url} for details."], None),
        ("45자 낱말 · 20칸 지면", [f"The word {word45} is long."], {"page": {"cells_per_line": 20}}),
        ("400자 DNA 서열", [f"Sequence: {dna}"], None),
        ("400자 DNA 서열 × 5 단락", [f"Sequence {i}: {dna}" for i in range(5)], None),
    ]


class Counting:
    """번역기 호출 수 · 보낸 글 수 · 글자 수를 센다."""

    def __init__(self, inner):
        self.inner, self.calls, self.texts, self.chars = inner, 0, 0, 0

    def translate(self, texts, **kw):
        self.calls += 1
        self.texts += len(texts)
        self.chars += sum(len(t) for t in texts)
        return self.inner.translate(texts, **kw)

    def __getattr__(self, name):
        return getattr(self.inner, name)


class Offline:
    """번역기 없이 호출 수만 셀 때 쓰는 흉내: 글자마다 정해진 점자 (조각을 다시 점역해도 같은 점자)."""

    def translate(self, texts, **kw):
        return ["".join(chr(0x2800 + (ord(c) % 63) + 1) if not c.isspace() else "⠀" for c in t) for t in texts]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--offline", action="store_true", help="번역기 없이 호출 수만 셈")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--json", help="결과를 JSON으로 저장")
    a = ap.parse_args(argv)
    if a.offline:
        make = Offline
    else:
        tr.load_env()
        probe = tr.UebApiTranslator()
        if not probe.url:
            print("UEB_API_URL 이 없습니다 (.env). --offline 으로 호출 수만 잴 수 있습니다.", file=sys.stderr)
            return 2
        make = tr.UebApiTranslator
    rows = []
    print(f"{'경우':<24} {'최단(초)':>8} {'중앙(초)':>8} {'호출':>6} {'글 수':>7} {'글자 수':>9}  {'BRF':<12}  오류")
    for name, texts, over in _cases():
        data = {"meta": META, "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": t} for t in texts]}
        times, last = [], None
        for k in range(a.repeat + 1):                     # 첫 번은 데우기 (재지 않음)
            c = Counting(make())
            t0 = time.perf_counter()
            res = api.run(data, c, overrides=over)
            dt = time.perf_counter() - t0
            if k:
                times.append(dt)
            last = (c, res)
        c, res = last
        row = {"case": name, "min_s": round(min(times), 3), "median_s": round(statistics.median(times), 3),
               "calls": c.calls, "texts": c.texts, "chars": c.chars, "engine_errors": res.engine_errors[:2],
               "brf": hashlib.sha256(res.brf.encode()).hexdigest()[:12]}
        rows.append(row)
        print(f"{name:<24} {row['min_s']:>8} {row['median_s']:>8} {c.calls:>6} {c.texts:>7} {c.chars:>9}  {row['brf']:<12}  "
              f"{'; '.join(res.engine_errors[:1]) or '-'}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"offline": a.offline, "repeat": a.repeat, "rows": rows}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""BRF 감사 — 고친 뒤에도 조판 결과가 같은지 지킨다 (ko eval/audit.py brf 와 같은 절차).

    python eval/audit.py brf --save before      # 해시 적재 (고치기 전)
    python eval/audit.py brf --diff before      # 적재분과 대조 (고친 뒤) — 다르면 종료 코드 1
    python eval/audit.py brf --save x --docx 원고.docx --pdf 인쇄.pdf   # 원고를 더함 (여러 번 가능)

대상: 골든 정답 전부(IR, 골든 설정 그대로), 자료 폴더(EN_BF_DATA_PATH)의 시험 원고(DOCX+PDF, DOCX만), 인자로 준 원고.
점역은 고정된 가짜 번역기(글자마다 같은 점자 한 칸)로 둔다 — 번역기 변화와 분리해 이 엔진의 배치만 본다(ko 의 항등 번역과 같은 뜻).
원고는 pipeline.process 를 그대로 타서 쓴 .brf 를 해시한다(제품 경로). 알림(asks·findings 코드)도 따로 해시해,
BRF는 같고 알림만 바뀐 경우를 가른다. 적재 파일 `.audit_brf_<이름>.json`은 커밋하지 않는다(en/.gitignore).
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    import tomllib
except ImportError:          # Python 3.10
    import tomli as tomllib

from en_braille_formats import pipeline


def fake(text: str) -> str:
    """글자마다 정해진 점자 한 칸, 빈칸은 빈칸 — 번역기 없이 늘 같은 점자."""
    return "".join("⠀" if c.isspace() else chr(0x2801 + ord(c) % 63) for c in text)


def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def codes(out) -> str:
    return h(json.dumps(sorted(f"{a['code']}|{a.get('where', '')}" for a in out["asks"] + out["findings"])))


def goldens() -> dict:
    res = {}
    for g in sorted(glob.glob(str(ROOT / "tests" / "golden" / "*.toml"))):
        t = tomllib.load(open(g, "rb"))
        if "ir" not in t:
            continue
        try:
            out = pipeline.format_ir(json.loads(t["ir"]), fake, overrides=t.get("config"))
            res[f"golden/{Path(g).stem}"] = {"brf": h(out["brf"]), "alerts": codes(out)}
        except Exception as e:
            res[f"golden/{Path(g).stem}"] = {"brf": f"ERR {type(e).__name__}: {str(e)[:60]}", "alerts": ""}
    return res


def manuscript(name: str, docx: str, pdf: str | None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            r = pipeline.process(docx, tmp, translator=fake, pdf=pdf)
            brf = Path(r["brf"]).read_text(encoding="ascii") if r["brf"] else ""
            return {name: {"brf": h(brf), "alerts": codes(r)}}
        except Exception as e:
            return {name: {"brf": f"ERR {type(e).__name__}: {str(e)[:60]}", "alerts": ""}}


def collect(args) -> dict:
    res = goldens()
    data = os.environ.get("EN_BF_DATA_PATH") or str(ROOT.parent.parent / "data")
    m = Path(data) / "sample" / "manuscript" / "serbia_test_manuscript"
    if m.with_suffix(".docx").exists():
        res |= manuscript("manuscript/docx+pdf", str(m.with_suffix(".docx")), str(m.with_suffix(".pdf")))
        res |= manuscript("manuscript/docx", str(m.with_suffix(".docx")), None)
    for i, d in enumerate(args.docx):
        pdf = args.pdf[i] if i < len(args.pdf) else None
        res |= manuscript(f"arg/{Path(d).name}" + ("+pdf" if pdf else ""), d, pdf)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["brf"])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--save", help="해시 적재 이름")
    g.add_argument("--diff", help="적재분과 대조할 이름")
    ap.add_argument("--docx", action="append", default=[], help="더할 원고 DOCX")
    ap.add_argument("--pdf", action="append", default=[], help="--docx와 같은 순서의 인쇄 PDF")
    args = ap.parse_args(argv)
    out = collect(args)
    path = ROOT / f".audit_brf_{args.save or args.diff}.json"
    if args.save:
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        errs = sum(v["brf"].startswith("ERR") for v in out.values())
        print(f"{len(out)}건 적재 (ERR {errs}): {path.name}")
        return 0
    old = json.loads(path.read_text(encoding="utf-8"))
    brf = sorted(k for k in old.keys() | out.keys() if (old.get(k) or {}).get("brf") != (out.get(k) or {}).get("brf"))
    alerts = sorted(k for k in old.keys() & out.keys() if k not in brf and old[k]["alerts"] != out[k]["alerts"])
    print(f"대조 {len(old)}건 · BRF 다른 것 {len(brf)}건 · 알림만 다른 것 {len(alerts)}건")
    for k in brf[:10]:
        print(f"   BRF  {k}: {(old.get(k) or {}).get('brf')} → {(out.get(k) or {}).get('brf')}")
    for k in alerts[:10]:
        print(f"   알림 {k}")
    return 1 if brf or alerts else 0


if __name__ == "__main__":
    sys.exit(main())

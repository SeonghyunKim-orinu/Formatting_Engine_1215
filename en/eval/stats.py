"""문서 숫자 한 번에 내기 — 시험 수, 로컬 엔진 시험, 시험으로 확인된 규칙, 규칙 분류 A/B/C, 골든 대조 수 (/cover-rules 3).

README·ROADMAP·주간 공유의 숫자가 옛 값으로 남지 않게, 숫자는 손으로 쓰지 않고 이 출력을 씁니다.
지금 숫자를 두는 곳은 README 「시험」 한 곳뿐이고, 다른 문서는 그 표를 가리킵니다(12-22 점검 D2).

    python eval/stats.py           # 표를 출력만 (파일은 고치지 않음, 주간 공유에 그대로)
    python eval/stats.py --write   # README의 <!-- stats:start --> ~ <!-- stats:end --> 사이만 바꿈

로컬 엔진 시험(-m ueb_local)은 `pip install -e "en[ueb-local]"` 뒤 돌리고, 엔진(UEB_BRAILLE_PATH)이 없어 모두 건너뛰면
「건너뜀(엔진 없음)」으로 씁니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
START, END = "<!-- stats:start -->", "<!-- stats:end -->"
COUNT = re.compile(r"(\d+) (passed|failed|skipped|xfailed|xpassed|errors?|deselected)")
RULES = re.compile(r"시험으로 확인된 규칙: (\d+) / (\d+) \(검수 전 정답으로만 맞은 규칙 (\d+)개 따로\)")
RULES2 = re.compile(r"2차 범위 규칙\(11장 표\): (\d+) / (\d+)")
RULES3 = re.compile(r"2차 범위 규칙\(7장 상자\): (\d+) / (\d+)")


def _run(cmd: list[str]) -> str:
    """명령을 돌려 출력을 UTF-8로 읽는다. 자식 파이썬도 UTF-8로 쓰게 함(Windows 파이프 기본 cp949면 한글 집계 줄이 깨짐)."""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return out.stdout + out.stderr


def _counts(text: str) -> dict[str, int]:
    last = [ln for ln in text.splitlines() if " in " in ln and COUNT.search(ln)]
    return {k.rstrip("s") if k.startswith("error") else k: int(n) for n, k in COUNT.findall(last[-1])} if last else {}


def collect() -> dict:
    """시험을 돌려 숫자를 모은다."""
    base = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"])
    local = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "ueb_local"])
    m = RULES.search(base)
    m2 = RULES2.search(base)
    m3 = RULES3.search(base)
    import guideline_status   # 같은 eval/ 폴더 — 현황표의 완료 아닌 행을 A/B/C로
    cls = {"A": 0, "B": 0, "C": 0}
    for k in guideline_status.classes().values():
        cls[k] += 1
    golden = [tomllib.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "tests" / "golden").glob("*.toml"))]
    commit = _run(["git", "rev-parse", "--short", "HEAD"]).strip()
    changed = _run(["git", "status", "--porcelain", "--untracked-files=no"]).splitlines()
    dirty = any(not ln.endswith("README.md") for ln in changed if ln.strip())    # README는 이 스크립트가 고치는 파일
    return {
        "base": _counts(base), "local": _counts(local),
        "rules": (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None,
        "rules2": (int(m2.group(1)), int(m2.group(2))) if m2 else None,
        "rules3": (int(m3.group(1)), int(m3.group(2))) if m3 else None,
        "classes": cls,
        "golden": (sum(1 for g in golden if g.get("review", {}).get("verified")), len(golden)),
        "commit": commit + ("+dirty" if dirty else ""), "date": dt.date.today().isoformat(),
    }


def _fmt(c: dict[str, int], *names: tuple[str, str]) -> str:
    return ", ".join(f"{label} {c[k]}" for k, label in names if c.get(k))


def table(s: dict) -> str:
    """README 「시험」 표 (마크다운)."""
    b, loc = s["base"], s["local"]
    base = _fmt(b, ("passed", "통과"), ("failed", "실패"), ("error", "오류"), ("xfailed", "xfail"),
                ("xpassed", "xpass"), ("skipped", "건너뜀")) or "결과 없음"
    if loc.get("passed") or loc.get("failed") or loc.get("xfailed"):
        local = _fmt(loc, ("passed", "통과"), ("failed", "실패"), ("xfailed", "xfail"), ("skipped", "건너뜀"))
    else:
        local = "건너뜀(엔진 없음 — `.env`의 UEB_BRAILLE_PATH)"
    if s["rules"]:
        n, total, only = s["rules"]
        rules = f"{n} / {total}" + (f". 대조 전 정답으로만 맞은 규칙 {only}개는 따로 셈" if only else "")
    else:
        rules = "집계 없음"
    c = s["classes"]
    v, g = s["golden"]
    return "\n".join([
        f"기준: `{s['commit']}`, {s['date']} — `python eval/stats.py --write`로 갱신(손으로 고치지 않음)",
        "",
        "| 시험 | 수 |",
        "|---|---|",
        f"| 기본 `python -m pytest` (네트워크 없음) | {base} |",
        f"| 로컬 엔진 `-m ueb_local` | {local} |",
        f"| 시험으로 확인된 규칙 | {rules} |",
        *([f"| 2차 범위 규칙(11장 표, 1차 분모 밖) | {s['rules2'][0]} / {s['rules2'][1]} |"] if s.get("rules2") else []),
        *([f"| 2차 범위 규칙(7장 상자, 1차 분모 밖) | {s['rules3'][0]} / {s['rules3'][1]} |"] if s.get("rules3") else []),
        f"| 시험 없는 활용 규칙 분류 (`docs/guideline/guideline_status.md`) | A(지금 시험) {c['A']} · B(1차 범위 밖) {c['B']} · C(사람 판단·원칙·번역기 몫) {c['C']} |",
        f"| 골든 정답 작성자 대조 | `verified = true` {v} / {g} |",
    ])


def write(text: str) -> None:
    src = README.read_text(encoding="utf-8")
    if src.count(START) != 1 or src.count(END) != 1:
        sys.exit(f"README에 {START} ~ {END} 표시가 하나씩 있어야 합니다")
    head, rest = src.split(START)
    _, tail = rest.split(END)
    README.write_text(f"{head}{START}\n{text}\n{END}{tail}", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="README의 stats 표시 사이를 바꿈")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")         # Windows 콘솔(cp949)에서 — 같은 글자로 멈추지 않게
    text = table(collect())
    print(text)
    if a.write:
        write(text)
        print(f"\nREADME.md 갱신 ({START} ~ {END})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

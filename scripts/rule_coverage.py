"""규칙 커버리지: 활용 규칙 − 시험으로 확인된 규칙을 구해 docs/rule_coverage.md의 A/B/C 표와 대조한다.

활용 규칙은 규칙 노트(rule/NN_*.md, 저장소 밖)에서 rule/tally.py와 같은 기준으로 읽는다:
「이 장을 엔진 범위에 넣는다」가 체크된 장의 [V]·[x] 규칙. 시험으로 확인된 규칙은 기본 시험을 돌려
통과한 시험의 @pytest.mark.rule 번호(tests/conftest.py, 대조 전 정답으로만 통과한 것은 따로).

    uv run python scripts/rule_coverage.py                 # 시험 없는 규칙과 분류 표 대조
    uv run python scripts/rule_coverage.py --rules ../rule  # 규칙 노트 폴더 (기본: 저장소 옆 rule/)
    uv run python scripts/rule_coverage.py --list           # 시험 없는 규칙만 한 줄에 하나

표에 없는 규칙(새로 시험이 빠졌거나 새로 활용으로 바뀐 것)이나, 표에는 있지만 이제 시험이 있는 규칙이 있으면 알리고 1로 끝난다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "docs" / "rule_coverage.md"

RULE = re.compile(r"^- \[( |x|X|v|V|n|N|\?)\] `(R[0-9A-Z]+-\d{3})` (.*)$")
IN_SCOPE = re.compile(r"^- \[( |x|X|v|V)\] 이 장을 엔진 범위에 넣는다")
ROW = re.compile(r"^\| `(R[0-9A-Z]+-\d{3})` \| ([ABC]) \|")


def active_rules(rule_dir: Path) -> dict[str, str]:
    """활용 규칙 {번호: 규칙 문장} — 엔진 범위 장의 [V]·[x]."""
    out: dict[str, str] = {}
    files = sorted(rule_dir.glob("[0-9][0-9]_*.md")) + sorted(rule_dir.glob("[A-Z]_*.md"))
    for path in files:
        in_scope, rules = False, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := IN_SCOPE.match(line):
                in_scope = m.group(1).lower() in ("x", "v")
            elif m := RULE.match(line):
                rules.append((m.group(1).lower(), m.group(2), m.group(3)))
        if in_scope:
            out.update({rid: text for mark, rid, text in rules if mark in ("x", "v")})
    return out


def tested_rules() -> dict[str, list[str]]:
    """기본 시험을 돌려 {"passed": [...], "xpassed": [...]} (tests/conftest.py가 EBF_RULES_OUT에 씀)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "rules.json"
        env = {**os.environ, "EBF_RULES_OUT": str(out)}
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8")
        if not out.exists():
            sys.exit("시험 집계 파일이 없음 — pytest가 시작하지 못함")
        return json.loads(out.read_text(encoding="utf-8"))


def table() -> dict[str, str]:
    """docs/rule_coverage.md 표의 {번호: 분류 A/B/C}."""
    if not TABLE.exists():
        return {}
    return {m.group(1): m.group(2) for line in TABLE.read_text(encoding="utf-8").splitlines() if (m := ROW.match(line))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rules", type=Path, default=ROOT.parent / "rule", help="규칙 노트 폴더 (rule/)")
    ap.add_argument("--list", action="store_true", help="시험 없는 규칙만 출력")
    a = ap.parse_args()
    if not a.rules.is_dir():
        sys.exit(f"규칙 노트 폴더가 없음: {a.rules} — --rules로 알려 주세요")
    active = active_rules(a.rules)
    tested = tested_rules()
    missing = sorted(set(active) - set(tested["passed"]))
    if a.list:
        for rid in missing:
            print(rid, active[rid], sep="\t")
        return 0
    cls = table()
    print(f"활용 규칙 {len(active)}개, 시험으로 확인 {len(set(active) & set(tested['passed']))}개, 시험 없음 {len(missing)}개")
    only_x = sorted(set(missing) & set(tested["xpassed"]))
    if only_x:
        print(f"  그중 작성자 대조 전 정답으로만 통과: {len(only_x)}개 ({', '.join(only_x)})")
    counts = {k: sum(1 for r in missing if cls.get(r) == k) for k in "ABC"}
    print(f"  분류: A(지금 시험) {counts['A']} · B(1차 범위 밖) {counts['B']} · C(사람 판단·원칙·번역기 몫) {counts['C']}")
    new = [r for r in missing if r not in cls]
    done = sorted(r for r in cls if r not in missing)
    for r in new:
        print(f"  표에 없음: {r} {active[r][:70]}")
    for r in done:
        print(f"  표에 있지만 이제 시험 있음(또는 활용 아님): {r} ({cls[r]})")
    return 1 if new or done else 0


if __name__ == "__main__":
    raise SystemExit(main())

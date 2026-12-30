"""규칙 커버리지: 활용 규칙 − 시험으로 확인된 규칙을 구해 docs/guideline/guideline_status.md(ko 와 같은 현황표)와 대조한다.

활용 규칙은 규칙 노트(docs/guideline/rules/NN_*.md)에서 rules/tally.py와 같은 기준으로 읽는다:
「이 장을 엔진 범위에 넣는다」가 체크된 장의 [V]·[x] 규칙. 시험으로 확인된 규칙은 기본 시험을 돌려
통과한 시험의 @pytest.mark.rule 번호(tests/conftest.py, 대조 전 정답으로만 통과한 것은 따로).

    python eval/rule_coverage.py                 # 시험 없는 규칙과 분류 표 대조
    python eval/rule_coverage.py --rules DIR      # 규칙 노트 폴더 (기본: docs/guideline/rules)
    python eval/rule_coverage.py --list           # 시험 없는 규칙만 한 줄에 하나

현황표에서 완료가 아닌데 시험이 생긴 규칙, 완료인데 시험이 없는 규칙, 현황표에 없는 활용 규칙이 있으면 알리고 1로 끝난다.
고치려면 python corpus/build_rules.py (완료 행·verified_by 를 시험 집계로 다시 만듦).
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
import guideline_status  # noqa: E402  (같은 eval/ 폴더)
RULES = ROOT / "docs" / "guideline" / "rules"   # 규칙 노트 (작업 공간 rule/ 에서 옮김, 12-24)

RULE = re.compile(r"^- \[( |x|X|v|V|n|N|\?)\] `(R[0-9A-Z]+-\d{3})` (.*)$")
IN_SCOPE = re.compile(r"^- \[( |x|X|v|V)\] 이 장을 엔진 범위에 넣는다")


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
    """현황표의 {번호: 상태}."""
    return {r["id"]: r["상태"] for r in guideline_status.rows()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rules", type=Path, default=RULES, help="규칙 노트 폴더 (기본 docs/guideline/rules)")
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
    states, cls = table(), guideline_status.classes()
    print(f"활용 규칙 {len(active)}개, 시험으로 확인 {len(set(active) & set(tested['passed']))}개, 시험 없음 {len(missing)}개")
    only_x = sorted(set(missing) & set(tested["xpassed"]))
    if only_x:
        print(f"  그중 작성자 대조 전 정답으로만 통과: {len(only_x)}개 ({', '.join(only_x)})")
    counts = {k: sum(1 for r in missing if cls.get(r) == k) for k in "ABC"}
    print(f"  분류: A(지금 시험) {counts['A']} · B(1차 범위 밖) {counts['B']} · C(사람 판단·원칙·번역기 몫) {counts['C']}")
    absent = sorted(set(active) - set(states))
    now_tested = sorted(r for r, s in states.items() if s != "완료" and r not in missing and r in active)
    lost = sorted(r for r, s in states.items() if s == "완료" and r in missing)
    for r in absent:
        print(f"  현황표에 없음: {r} {active[r][:70]}")
    for r in now_tested:
        print(f"  완료가 아닌데 이제 시험 있음: {r} ({states[r]})")
    for r in lost:
        print(f"  완료인데 통과한 시험 없음: {r}")
    return 1 if absent or now_tested or lost else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""골든 통과 목록(tests/golden/passing.txt) 갱신.

골든 시험을 돌려 XPASS(작성자 대조 전 정답인데 통과)인 시험을 목록에 더한다. 목록에 오른 시험은 그다음부터
xfail이 아니라 반드시 통과해야 하는 시험이 된다(회귀 방지). 목록에서 빼는 일은 자동으로 하지 않는다 —
정답이나 엔진을 일부러 바꿔 깨지는 것이면 사람이 줄을 지우고 커밋 메시지에 까닭을 적는다.

    uv run python scripts/golden_passing.py          # 더할 것만 보여 줌
    uv run python scripts/golden_passing.py --write  # passing.txt에 더함
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSING = ROOT / "tests" / "golden" / "passing.txt"
HEADER = """\
# 골든 통과 목록 — 작성자 대조 전(verified = false)이라도 여기 있는 시험은 반드시 통과해야 합니다.
# 한 번 통과한 골든이 엔진 변경으로 깨지면 시험이 실패합니다(회귀 방지, 2026-12-16 decisions.md).
# 더하기: uv run python scripts/golden_passing.py --write (XPASS인 것을 더함)
# 빼기: 정답·엔진을 일부러 바꿔 다르게 된 것만, 사람이 줄을 지우고 커밋 메시지에 까닭을 적습니다.
"""


def xpassed() -> list[str]:
    """골든 시험 중 XPASS인 시험 이름 (예: test_golden_layout[example_1_3])."""
    out = subprocess.run([sys.executable, "-m", "pytest", "tests/test_golden.py", "-q", "-rX", "-p", "no:cacheprovider"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    names = re.findall(r"^XPASS tests/test_golden\.py::(\S+)", out.stdout, re.M)
    return sorted(n for n in names if not n.startswith("test_golden_layout_known_differences"))


def read() -> list[str]:
    if not PASSING.exists():
        return []
    return [ln.strip() for ln in PASSING.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def main(argv: list[str]) -> int:
    have = read()
    new = [n for n in xpassed() if n not in have]
    print(f"목록 {len(have)}개, 새로 통과 {len(new)}개")
    for n in new:
        print("  +", n)
    if new and "--write" in argv:
        PASSING.write_text(HEADER + "".join(f"{n}\n" for n in sorted(set(have) | set(new))), encoding="utf-8")
        print(f"{PASSING.relative_to(ROOT)}에 더함")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

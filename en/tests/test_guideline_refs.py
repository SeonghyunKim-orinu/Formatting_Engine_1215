"""서식 문서 참조 검사 — 규칙을 정할 때 기댄 근거(docs/guideline/)와 코드·시험이 서로 맞는지 본다.

ko 의 test_guideline_status_refs 와 같은 자리. 근거 문서는 셋이다:
- docs/guideline/guideline_2016_text.md : BANA Braille Formats 2016 통합본(개정 반영) — 원문 대조본. git 에 없음(저작물) — 없으면 그 시험은 건너뜀. 「통합본:줄」 참조가 가리킨다
- docs/guideline/rules/NN_*.md          : 장별 규칙 노트 — 규칙 번호(R01-090 등)와 활용 판단([V]·[N])
- docs/guideline/rules/판단_현황.md      : rules/tally.py 가 규칙 노트에서 만든 집계
- docs/guideline/guideline_status.md   : 조항별 구현 현황표 (ko 와 같은 꼴), corpus/rules.jsonl : 규칙 목록 — corpus/build_rules.py 가 만든다

규칙 노트를 고치면 tally.py 를 다시 돌리고, 활용 규칙 수가 바뀌면 tests/conftest.py 의 RULE_TOTAL 도 함께 고친다.
"""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guideline"
TEXT = GUIDE / "guideline_2016_text.md"
RULES = GUIDE / "rules"

RULE_LINE = re.compile(r"^- \[([ xXvVnN?])\] `?(R[0-9A-Z]+-\d{3})`?", re.M)
IN_SCOPE = re.compile(r"^- \[( |x|X|v|V)\] 이 장을 엔진 범위에 넣는다", re.M)
RULE_ID = re.compile(r"\bR(?:\d\d|[A-Z])-\d{3}\b")


def _notes():
    return sorted(RULES.glob("[0-9][0-9]_*.md")) + sorted(RULES.glob("[A-Z]_*.md"))


def _all_rules() -> set[str]:
    return {r for p in _notes() for _, r in RULE_LINE.findall(p.read_text(encoding="utf-8"))}


def _active_rules() -> set[str]:
    """엔진 범위 장의 [V]·[x] 규칙 (eval/rule_coverage.py·rules/tally.py 와 같은 기준)."""
    out = set()
    for p in _notes():
        s = p.read_text(encoding="utf-8")
        m = IN_SCOPE.search(s)
        if m and m.group(1).lower() in ("x", "v"):
            out |= {r for mark, r in RULE_LINE.findall(s) if mark.lower() in ("x", "v")}
    return out


def _scope2_rules() -> set[str]:
    """2차 범위 규칙: 엔진 범위 밖 장이지만 2차용으로 [V]·[x] 판단한 규칙 중 conftest.SCOPE2_PREFIX(11장 표 12-24, 7장 상자 12-29 사용자 결정)."""
    import conftest
    out = set()
    for p in _notes():
        out |= {r for mark, r in RULE_LINE.findall(p.read_text(encoding="utf-8"))
                if mark.lower() in ("x", "v") and r.startswith(conftest.SCOPE2_PREFIX)}
    return out


def _ids_in(paths) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for p in paths:
        for r in RULE_ID.findall(p.read_text(encoding="utf-8")):
            found.setdefault(r, set()).add(str(p.relative_to(ROOT)))
    return found


needs_text = pytest.mark.skipif(not TEXT.exists(), reason="통합본(guideline_2016_text.md)은 git 에 없음 — 작업 공간에서 복사하면 돈다")


def test_guideline_files_are_in_repo():
    assert len(_notes()) == 24, "docs/guideline/rules 에 규칙 노트 24개(22장 + 부록 B·C)"


def test_rule_total_matches_notes():
    import conftest
    assert len(_active_rules()) == conftest.RULE_TOTAL
    assert len(_scope2_rules()) == conftest.SCOPE2_TOTAL, "2차 범위(11장 표·7장 상자) 분모"
    for prefix, (name, total) in conftest.SCOPE2.items():
        assert len({r for r in _scope2_rules() if r.startswith(prefix)}) == total, f"2차 범위({name}) 분모"


def test_tally_is_up_to_date(tmp_path):
    """판단_현황.md 가 지금 규칙 노트로 다시 만든 것과 같다 (줄 끝 차이는 무시)."""
    spec = importlib.util.spec_from_file_location("tally", RULES / "tally.py")
    tally = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tally)
    tally.OUT = tmp_path / "판단_현황.md"
    tally.main()
    want = (RULES / "판단_현황.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert tally.OUT.read_text(encoding="utf-8") == want, "rules/tally.py 를 다시 돌리세요"


@pytest.mark.parametrize("where, globs, need_active", [
    ("시험 표시(@pytest.mark.rule)", ["tests/test_*.py"], True),
    ("골든 정답", ["tests/golden/*.toml"], True),
    ("엔진 코드·설정", ["en_braille_formats/**/*.py", "en_braille_formats/data/*.toml"], False),
    ("평가·도구", ["eval/*.py", "tools/*.py"], False),
    ("문서", ["docs/*.md", "README.md"], False),
])
def test_rule_ids_exist_in_notes(where, globs, need_active):
    """코드·시험·문서가 가리키는 규칙 번호는 규칙 노트에 있다. 시험·골든이 확인한다는 규칙은 활용 규칙이나 2차 범위 규칙(11장 표·7장 상자)이어야 한다."""
    paths = [p for g in globs for p in ROOT.glob(g) if p.name != Path(__file__).name]
    found = _ids_in(paths)
    known = (_active_rules() | _scope2_rules()) if need_active else _all_rules()
    bad = {r: sorted(f) for r, f in found.items() if r not in known}
    assert not bad, f"{where}: 규칙 노트에 {'활용·2차 범위 규칙으로 ' if need_active else ''}없는 번호 {bad}"


def _corpus():
    import sys
    sys.path.insert(0, str(ROOT / "corpus"))
    import build_rules
    return build_rules


@needs_text
def test_rules_jsonl_and_status_are_up_to_date():
    """corpus/rules.jsonl 과 guideline_status.md 가 지금 규칙 노트·통합본·코드·골든으로 다시 만든 것과 같다.

    통과한 시험(verified_by)은 rules.jsonl 에 적힌 것을 그대로 쓴다 — 시험 집계와 맞는지는 eval/rule_coverage.py 가 본다."""
    import json
    br = _corpus()
    lines = (ROOT / "corpus" / "rules.jsonl").read_text(encoding="utf-8").splitlines()
    tested = {"by_rule": {(r := json.loads(x))["id"]: r["verified_by"] for x in lines}}
    recs = br.records(tested)
    want = [json.dumps(r, ensure_ascii=False) for r in recs]
    assert lines == want, "python corpus/build_rules.py 로 다시 만드세요"
    assert (GUIDE / "guideline_status.md").read_text(encoding="utf-8") == br.status_md(recs)


def test_guideline_status_refs():
    """ko 의 test_guideline_status_refs 와 같은 검사: 활용 규칙이 모두 있고, 적힌 구현·시험이 실재하며, 합계가 행 수와 맞는다."""
    import collections
    import sys
    sys.path.insert(0, str(ROOT / "eval"))
    import guideline_status as gs
    text = (GUIDE / "guideline_status.md").read_text(encoding="utf-8")
    rows = gs.rows()
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), [i for i, n in collections.Counter(ids).items() if n > 1]
    assert set(ids) == _active_rules()
    for r in rows:
        assert r["상태"] in gs.STATES, r
        assert (r["상태"] == "완료") == (r["시험"] != "없음"), r["id"]
        for path, names in re.findall(r"`([^`:]+\.py):([\w.·]+)`", r["구현 위치"]):
            src = (ROOT / path).read_text(encoding="utf-8")
            for n in names.split("·"):
                last = n.split(".")[-1]
                assert re.search(rf"(def|class)\s+{last}\b|^\s*{last}\s*[:=]", src, re.M), (r["id"], path, n)
        for path, fn in re.findall(r"`(tests/\w+\.py)::(\w+)`", r["시험"]):
            assert f"def {fn}(" in (ROOT / path).read_text(encoding="utf-8"), (r["id"], path, fn)
    order = re.search(r"^\| 묶음 \| (.+) \| 계 \|$", text, re.M).group(1).split(" | ")
    total = re.search(r"^\| \*\*합계\*\* \| (.+) \|$", text, re.M).group(1).split(" | ")
    count = collections.Counter(r["상태"] for r in rows)
    assert [int(n) for n in total] == [count[k] for k in order] + [len(rows)], total
    sev = collections.Counter(r["심각도"] for r in rows)
    assert set(sev) <= {"높음", "중간", "낮음", "—"}, sev
    assert all(r["심각도"] == "—" for r in rows if r["상태"] in ("완료", "범위 밖"))
    line = re.search(r"^심각도: (.+)$", text, re.M).group(1)
    assert {k: int(n) for k, n in re.findall(r"(\S+) (\d+)", line)} == dict(sev), line


@needs_text
def test_rule_note_links_resolve_to_text():
    """규칙 노트의 절 링크(guideline_2016_text.md#s4-1)는 통합본에 있는 자리다."""
    ids = set(re.findall(r'id="([^"]+)"', TEXT.read_text(encoding="utf-8")))
    links = [(p.name, a) for p in RULES.glob("*.md")
             for a in re.findall(r"\(<?\.\./guideline_2016_text\.md#([^)>\s]+)>?\)", p.read_text(encoding="utf-8"))]
    assert len(links) > 200
    assert not [x for x in links if x[1] not in ids]
    stale = [p.name for p in RULES.glob("*.md") if "Compile Version.md" in p.read_text(encoding="utf-8")]
    assert not stale, f"작업 공간 경로로 남은 링크: {stale}"


def _sources():
    pats = ["tests/*.py", "en_braille_formats/**/*.py", "eval/*.py", "tools/*.py", "docs/*.md"]
    return [p for g in pats for p in ROOT.glob(g) if p.name != Path(__file__).name]


@needs_text
def test_text_line_refs_are_in_range_and_match_section():
    """「통합본:줄」은 통합본 줄 수 안이고, 앞에 § 번호를 적었으면 그 줄 근처(위 60줄)에 그 절이 있다."""
    lines = TEXT.read_text(encoding="utf-8").splitlines()
    out_of_range, wrong = [], []
    n_refs = 0
    for p in _sources():
        s = p.read_text(encoding="utf-8")
        for m in re.finditer(r"통합본:(\d+)", s):
            n_refs += 1
            if not 1 <= int(m.group(1)) <= len(lines):
                out_of_range.append((p.name, m.group(0)))
        for m in re.finditer(r"§\s?(\d+(?:\.\d+)*)[^\n§]{0,40}?통합본:(\d+)", s):
            sec, n = m.group(1), int(m.group(2))
            if sec not in "\n".join(lines[max(0, n - 60):n + 5]):
                wrong.append((p.name, sec, n))
    assert n_refs > 0
    assert not out_of_range and not wrong, (out_of_range, wrong)

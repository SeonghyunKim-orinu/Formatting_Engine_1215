"""규칙 노트 → corpus/rules.jsonl + docs/guideline/guideline_status.md (ko 의 규칙 관리 방식과 같은 꼴, 12-24).

    python corpus/build_rules.py              # 기본 시험을 돌려 시험 칸을 채우고 두 파일을 다시 씀
    python corpus/build_rules.py --rules-out r.json   # 이미 있는 집계(EBF_RULES_OUT)로
    python corpus/build_rules.py --check      # 다시 만든 것이 지금 파일과 같은지만 (다르면 1)

입력
- 규칙 노트 docs/guideline/rules/NN_*.md : 번호·규칙 문장·지킴 정도·처리 난이도·조항(§)·활용 판단 — 사람이 고치는 곳(SSOT)
- 통합본 docs/guideline/guideline_2016_text.md : § 문단의 줄 번호(provenance.text_line). 원문은 싣지 않는다(source_text 는 null, 12-24)
- 시험 집계 (tests/conftest.py 의 EBF_RULES_OUT by_rule) : 그 규칙을 확인하고 통과한 시험(verified_by)
- 엔진 코드의 규칙 번호 주석 : 구현 위치(impl_ref) — 주석이 든 함수·클래스
- 골든 정답 tests/golden/*.toml 의 rules : 지침 예시(examples)
- 지금 현황표의 완료 아닌 행 : 상태·비고는 사람이 적은 것이라 그대로 이어 쓴다 (12-24 처음 만들 때 옛 docs/rule_coverage.md 의 A/B/C 표에서 옮김)

ko 와 다른 점: ko 의 impl_ref·verified_by 는 태그로 짐작한 값이지만, 여기서는 코드 주석과 통과한 시험에서 뽑는다.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
import guideline_status as gs  # noqa: E402

NOTES = ROOT / "docs" / "guideline" / "rules"
TEXT = ROOT / "docs" / "guideline" / "guideline_2016_text.md"
OUT = ROOT / "corpus" / "rules.jsonl"
DOC = "bana_braille_formats_2016"

RULE = re.compile(r"^- \[([ xXvVnN?])\] `?(R[0-9A-Z]+-\d{3})`? ((?:〔[^〕]*〕)*)\s*(.*?)\s*$")
IN_SCOPE = re.compile(r"^- \[( |x|X|v|V)\] 이 장을 엔진 범위에 넣는다")
SECTION = re.compile(r"^##+ (\d+(?:\.\d+)*) (.*?)(?: · \[§[^\]]*\]\(.*\))?\s*$")
CITE = re.compile(r"§\s?(\d+)\.(\d+)(?:\.(\S+))?((?: [a-z])?)")
IDS = re.compile(r"\bR(\d\d|[A-Z])-(\d{3})((?:[~·]\d{3})*)")


def notes() -> list[Path]:
    return sorted(NOTES.glob("[0-9][0-9]_*.md")) + sorted(NOTES.glob("[A-Z]_*.md"))


def read_notes() -> list[dict]:
    """규칙 노트의 규칙 한 줄마다 레코드 (rules.jsonl 의 뼈대)."""
    out = []
    for path in notes():
        lines = path.read_text(encoding="utf-8").splitlines()
        chapter_title = lines[0].lstrip("# ").strip()
        in_scope, sec = False, {"num": "", "title": ""}
        for n, line in enumerate(lines, 1):
            if m := IN_SCOPE.match(line):
                in_scope = m.group(1).lower() in ("x", "v")
            elif m := SECTION.match(line):
                sec = {"num": m.group(1), "title": m.group(2).strip()}
            elif line.startswith("## "):
                sec = {"num": "", "title": line[3:].split(" · ")[0].strip()}
            elif m := RULE.match(line):
                mark, rid, tags, body = m.groups()
                text, _, cite = body.rpartition(" — ")
                if not text:
                    text, cite = body, ""
                out.append({"mark": mark.lower(), "id": rid, "tags": re.findall(r"〔([^〕]*)〕", tags), "rule": text,
                            "cite": cite, "section": sec, "chapter_title": chapter_title, "in_scope": in_scope,
                            "note": path.relative_to(ROOT).as_posix(), "note_line": n})
    return out


def paragraphs() -> dict[str, tuple[int, str]]:
    """통합본 문단 앵커 → (줄 번호, 문단 글). `<a id="s1-1-11"></a>**1.1.11** …` 꼴."""
    out = {}
    for n, line in enumerate(TEXT.read_text(encoding="utf-8").splitlines(), 1):
        if m := re.match(r'<a id="(s[\d-]+)"></a>\*\*[\d.]+\*\*\s*(.*)', line):
            out[m.group(1)] = (n, m.group(2).strip())
    return out


def citation(cite: str) -> dict:
    m = CITE.search(cite)
    if not m:
        return {"text": cite or None, "chapter": None, "section": None, "item": None}
    item = ((m.group(3) or "") + m.group(4)).strip() or None
    return {"text": cite, "chapter": int(m.group(1)), "section": int(m.group(2)), "item": item}


def anchor(cite: str) -> str | None:
    m = CITE.search(cite)
    if not m:
        return None
    parts = [m.group(1), m.group(2)] + ([re.match(r"\d+", m.group(3)).group(0)] if m.group(3) and re.match(r"\d+", m.group(3)) else [])
    return "s" + "-".join(parts)


def expand(m: re.Match) -> list[str]:
    """R01-042~049·051 → [R01-042 … R01-049, R01-051]."""
    head, first, rest = m.group(1), int(m.group(2)), m.group(3)
    ids, last = [first], first
    for op, num in re.findall(r"([~·])(\d{3})", rest):
        num = int(num)
        ids += list(range(last + 1, num + 1)) if op == "~" else [num]
        last = num
    return [f"R{head}-{i:03d}" for i in ids]


def code_refs() -> dict[str, list[str]]:
    """엔진 코드에서 규칙 번호가 적힌 자리 → `파일:함수·클래스` (모듈 바닥이면 파일만)."""
    refs: dict[str, set[str]] = {}
    pkg = ROOT / "en_braille_formats"
    for path in sorted(pkg.rglob("*.py")) + sorted((pkg / "data").glob("*.toml")):
        rel = path.relative_to(ROOT).as_posix()
        src = path.read_text(encoding="utf-8")
        scopes = []
        if path.suffix == ".py":
            for node in ast.walk(ast.parse(src)):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    scopes.append((node.lineno, node.end_lineno, node.name))
        for n, line in enumerate(src.splitlines(), 1):
            for m in IDS.finditer(line):
                inner = [s for s in scopes if s[0] <= n <= s[1]]
                where = f"{rel}:{min(inner, key=lambda s: s[1] - s[0])[2]}" if inner else rel
                for rid in expand(m):
                    refs.setdefault(rid, set()).add(where)
    return {k: sorted(v) for k, v in refs.items()}


def golden_examples() -> dict[str, list[str]]:
    out: dict[str, set[str]] = {}
    for path in sorted((ROOT / "tests" / "golden").glob("*.toml")):
        for rid in tomllib.loads(path.read_text(encoding="utf-8")).get("rules", []):
            out.setdefault(rid, set()).add(path.stem)
    return {k: sorted(v) for k, v in out.items()}


def run_tests() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "rules.json"
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT,
                       env={**os.environ, "EBF_RULES_OUT": str(out)}, capture_output=True, text=True, encoding="utf-8")
        if not out.exists():
            sys.exit("시험 집계 파일이 없음 — pytest가 시작하지 못함")
        return json.loads(out.read_text(encoding="utf-8"))


def records(tested: dict) -> list[dict]:
    paras, impl, ex = paragraphs(), code_refs(), golden_examples()
    by_rule = tested.get("by_rule", {})
    out = []
    for r in read_notes():
        a = anchor(r["cite"])
        line, text = paras.get(a, (None, None)) if a else (None, None)
        active = r["in_scope"] and r["mark"] in ("x", "v")
        level = next((t for t in r["tags"] if t in ("필수", "선택", "판단")), None)
        auto = next((t for t in r["tags"] if t in ("자동", "반자동", "수동")), None)
        sec = r["section"]
        out.append({
            "id": r["id"], "doc": DOC,
            "section": {"num": sec["num"], "title": sec["title"],
                        "path": " > ".join(sec["num"].split(".")[:i + 1] and ".".join(sec["num"].split(".")[:i + 1])
                                           for i in range(len(sec["num"].split(".")))) if sec["num"] else "",
                        "parent_title": r["chapter_title"]},
            "citation": citation(r["cite"]),
            "source_page": None,
            "rule": r["rule"],
            "source_text": None,   # 원문은 싣지 않는다(BANA 저작물) — provenance.text_line 으로 통합본에서 찾는다
            "values": {}, "symbols": [],
            "examples": ex.get(r["id"], []),
            "tags": r["tags"],
            "parent_rule": None,
            "automatable": {"자동": True, "수동": False}.get(auto),
            "impl_ref": impl.get(r["id"], []),
            "verified_by": by_rule.get(r["id"], []) if active else [],
            "provenance": {"note": r["note"], "note_line": r["note_line"], "text_line": line, "text_matched": text is not None},
            "level": level, "decision": "활용" if active else "포기", "active": active,
        })
    return out


def _cell(items: list[str], fmt: str, cap: int = 3) -> str:
    if not items:
        return "없음"
    shown = ", ".join(fmt.format(i) for i in items[:cap])
    return shown + (f" 외 {len(items) - cap}" if len(items) > cap else "")


def status_md(recs: list[dict]) -> str:
    prev = {r["id"]: r for r in gs.rows()}
    groups: dict[str, list[list[str]]] = {}
    for r in recs:
        if not r["active"]:
            continue
        rid = r["id"]
        if r["verified_by"]:
            state, note = "완료", ("골든 " + ", ".join(r["examples"]) if r["examples"] else "")
        elif rid in prev and prev[rid]["상태"] != "완료":
            state, note = prev[rid]["상태"], prev[rid]["비고"]
        else:
            state, note = ("구현·시험 없음" if r["impl_ref"] else "미구현"), "시험 없음 — 새로 분류할 것"
        impl = [i for i in r["impl_ref"] if ".py:" in i] or r["impl_ref"]
        brief = r["rule"] if len(r["rule"]) <= 70 else r["rule"][:69] + "…"
        row = [rid, r["citation"]["text"] or "—", brief.replace("|", "/"), state,
               _cell(impl, "`{}`"), _cell(r["verified_by"], "`{}`"), note.replace("|", "/"), "—"]
        groups.setdefault(r["section"]["parent_title"], []).append(row)
    order = gs.STATES
    lines = ["# 지침 조항 구현 현황", "",
             "BANA *Braille Formats 2016*(통합본 `guideline_2016_text.md`) 활용 규칙마다 엔진이 무엇을 하는지, 무엇으로 확인하는지 적는다.",
             "ko 의 `docs/guideline/guideline_status.md` 와 같은 꼴이다(12-24). 뼈대는 `corpus/rules.jsonl` 의 활용 규칙이다.", "",
             "`python corpus/build_rules.py` 가 규칙 노트·시험 집계·코드 주석으로 다시 만든다. **완료 행은 통과한 시험에서**, 구현 위치는 엔진 코드의 규칙 번호 주석에서 뽑는다.",
             "완료가 아닌 행의 상태·비고는 사람이 적은 것이라 다시 만들어도 그대로 남는다.", "",
             "## 상태", "", "| 상태 | 뜻 |", "|---|---|",
             "| 완료 | 이 규칙을 단언하는 시험(`@pytest.mark.rule`)이 통과한다. 골든은 지침 예시와 줄 단위로 맞춘다 |",
             "| 일부 | 일부만 구현했거나 알려진 빈틈이 있다 |",
             "| 구현·시험 없음 | 코드에 규칙 번호가 있으나 이 규칙을 겨눈 시험이 없다 |",
             "| 미구현 | 엔진 범위인데 하는 일이 없다 |",
             "| 사람 판단 | 전사자·원고를 읽는 사람이 정한다 |",
             "| 범위 밖 | 엔진 몫이 아니다(1차 범위 밖 블록·설정, 번역기 몫, 엔진에서 생기지 않는 배치) |", "",
             f"비고가 「{gs.B_NOTE}」로 시작하면 옛 분류 B(만들게 되면 시험할 것), 「{gs.C_NOTE}」로 시작하면 C(엔진 시험으로 확인할 수 없음)다. `eval/rule_coverage.py`·`eval/stats.py` 가 이것으로 센다.",
             "심각도는 ko 와 같은 칸이지만 아직 매기지 않았다(모두 —).", "",
             "## 고치는 법", "",
             "- 규칙 판단(활용·포기)은 규칙 노트에서 고치고 `python docs/guideline/rules/tally.py`, 그다음 `python corpus/build_rules.py`.",
             "- 시험을 더하면 `python corpus/build_rules.py` — 완료 행이 늘고 `corpus/rules.jsonl` 의 verified_by 가 바뀐다.",
             "- 완료 아닌 행의 상태·비고는 이 파일에서 직접 고친다. `tests/test_guideline_refs.py` 가 행·구현 위치·시험이 실재하는지, 합계가 맞는지 확인한다.", "",
             "## 집계", ""]
    sev = sum(len(v) for v in groups.values())
    lines += [f"심각도: — {sev}", "", "| 묶음 | " + " | ".join(order) + " | 계 |", "|---" * (len(order) + 2) + "|"]
    tot = [0] * len(order)
    for g, rows in groups.items():
        c = [sum(1 for r in rows if r[3] == s) for s in order]
        tot = [a + b for a, b in zip(tot, c)]
        lines.append(f"| {g} | " + " | ".join(map(str, c)) + f" | {len(rows)} |")
    lines += [f"| **합계** | " + " | ".join(map(str, tot)) + f" | {sum(tot)} |", ""]
    for g, rows in groups.items():
        lines += [f"## {g}", "", "| " + " | ".join(gs.COLUMNS) + " |", "|---" * len(gs.COLUMNS) + "|"]
        lines += ["| " + " | ".join(r) + " |" for r in rows]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rules-out", type=Path, help="EBF_RULES_OUT 로 남긴 집계 JSON (없으면 기본 시험을 돌림)")
    ap.add_argument("--check", action="store_true", help="다시 만든 것이 지금 파일과 같은지만 확인")
    a = ap.parse_args()
    if not TEXT.exists():
        sys.exit(f"통합본이 없음: {TEXT.relative_to(ROOT)} — git 에 올리지 않는 파일이라 작업 공간의 원문 폴더에서 복사해 두세요")
    tested = json.loads(a.rules_out.read_text(encoding="utf-8")) if a.rules_out else run_tests()
    recs = records(tested)
    jsonl = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs)
    md = status_md(recs)
    if a.check:
        same = OUT.read_text(encoding="utf-8") == jsonl and gs.STATUS.read_text(encoding="utf-8") == md
        print("같음" if same else "다름 — python corpus/build_rules.py 로 다시 만드세요")
        return 0 if same else 1
    OUT.write_text(jsonl, encoding="utf-8")
    gs.STATUS.write_text(md, encoding="utf-8")
    act = [r for r in recs if r["active"]]
    print(f"rules.jsonl {len(recs)}개 (활용 {len(act)}, 시험으로 확인 {sum(1 for r in act if r['verified_by'])}, "
          f"통합본 문단 맞춤 {sum(1 for r in recs if r['provenance']['text_matched'])}) · guideline_status.md {len(act)}행")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

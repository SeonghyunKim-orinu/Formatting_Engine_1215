"""rule/ 의 장별 규칙 파일에서 체크박스를 읽어 '활용/포기/미검토' 현황을 만든다.

판단 규칙
  - 규칙 줄에 [V] 또는 [x]  → 활용
  - 규칙 줄에 [N]            → 포기(대시보드의 No)
  - 규칙 줄에 [?]            → 보류(더 알아봐야 함, 포기로 세지 않음)
  - 장의 '이 장을 검토했다'에 [x]/[V] 이고 규칙 줄이 [ ] → 포기 (검토 전이면 미검토)
  - 장을 아직 검토하지 않았으면 → 미검토
  - '이 장을 엔진 범위에 넣는다'가 [ ] 인 검토 완료 장은 규칙 체크와 관계없이 전부 포기

실행:  python rule/tally.py
결과:  rule/판단_현황.md (덮어씀)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "판단_현황.md"

RULE = re.compile(r"^- \[( |x|X|v|V|n|N|\?)\] `(R[0-9A-Z]+-\d{3})` (.*)$")
REVIEWED = re.compile(r"^- \[( |x|X|v|V)\] 이 장을 검토했다")
IN_SCOPE = re.compile(r"^- \[( |x|X|v|V)\] 이 장을 엔진 범위에 넣는다")
TAG = re.compile(r"〔([^〕]+)〕")
STRENGTH = ("필수", "선택", "판단")
ENGINE = ("자동", "반자동", "수동")


def checked(mark: str) -> bool:
    return mark.lower() in ("x", "v")


def parse(path: Path) -> dict:
    title, reviewed, in_scope, rules = path.stem, False, False, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# ") and title == path.stem:
            title = line[2:].strip()
        elif m := REVIEWED.match(line):
            reviewed = checked(m.group(1))
        elif m := IN_SCOPE.match(line):
            in_scope = checked(m.group(1))
        elif m := RULE.match(line):
            tags = TAG.findall(m.group(3))
            text = TAG.sub("", m.group(3)).strip()
            rules.append({
                "id": m.group(2),
                "on": checked(m.group(1)),
                "hold": m.group(1) == "?",
                "no": m.group(1) in ("n", "N"),
                "strength": next((t for t in tags if t in STRENGTH), "?"),
                "engine": next((t for t in tags if t in ENGINE), "?"),
                "text": text,
            })
    for r in rules:
        if r["hold"]:
            r["state"] = "보류"
        elif r["no"] or (reviewed and not in_scope):
            r["state"] = "포기"
        elif r["on"]:
            r["state"] = "활용"
        elif reviewed:
            r["state"] = "포기"
        else:
            r["state"] = "미검토"
    return {"file": path.name, "title": title, "reviewed": reviewed,
            "in_scope": in_scope, "rules": rules}


def main() -> int:
    files = sorted(p for p in HERE.glob("*.md")
                   if re.match(r"^(\d{2}|[A-Z])_", p.name))
    chapters = [parse(p) for p in files]
    if not chapters:
        print("장 파일이 없습니다.", file=sys.stderr)
        return 1

    def count(rs, state):
        return sum(r["state"] == state for r in rs)

    all_rules = [r for c in chapters for r in c["rules"]]
    lines = [
        "# 판단 현황",
        "",
        "`python rule/tally.py`가 장 파일의 체크박스를 읽어 만든 파일입니다. 직접 고치지 말고 장 파일을 고친 뒤 다시 실행하세요.",
        "",
        f"- 전체 규칙 {len(all_rules)}개 · 활용 {count(all_rules, '활용')} · "
        f"포기 {count(all_rules, '포기')} · 보류 {count(all_rules, '보류')} · 미검토 {count(all_rules, '미검토')}",
        "",
        "## 장별",
        "",
    ]
    for c in chapters:
        rs = c["rules"]
        if not c["reviewed"]:
            status = "미검토"
        elif not c["in_scope"]:
            status = "범위 밖(전체 포기)"
        else:
            status = "범위 안"
        lines.append(
            f"- [{c['title']}]({c['file']}) — {status} · 규칙 {len(rs)} · "
            f"활용 {count(rs, '활용')} · 포기 {count(rs, '포기')} · 보류 {count(rs, '보류')} · 미검토 {count(rs, '미검토')}"
        )

    for state, head in (("보류", "## 보류한 규칙 (더 알아볼 것)"), ("활용", "## 활용하는 규칙"), ("포기", "## 포기하는 규칙")):
        lines += ["", head, ""]
        any_rule = False
        for c in chapters:
            picked = [r for r in c["rules"] if r["state"] == state]
            if not picked:
                continue
            any_rule = True
            lines += [f"### {c['title']}", ""]
            lines += [f"- `{r['id']}` 〔{r['strength']}〕〔{r['engine']}〕 {r['text']}"
                      for r in picked]
            lines.append("")
        if not any_rule:
            lines.append("- 아직 없음")

    req_dropped = [r for r in all_rules if r["state"] == "포기" and r["strength"] == "필수"]
    lines += ["", "## 주의: 포기한 필수 규칙", ""]
    lines += ([f"- `{r['id']}` {r['text']}" for r in req_dropped]
              or ["- 없음"])

    OUT.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"{OUT.name}: 규칙 {len(all_rules)}개, 활용 {count(all_rules, '활용')}, "
          f"포기 {count(all_rules, '포기')}, 보류 {count(all_rules, '보류')}, 미검토 {count(all_rules, '미검토')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

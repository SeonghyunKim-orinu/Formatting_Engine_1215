"""시험 집계: 「시험으로 확인된 규칙 수 / 221」 (ROADMAP 주간 공유 지표)와 2차 범위 규칙(11장 표, 7장 상자) 장마다 따로. 221 은 docs/guideline/rules 의 활용 규칙 수 (test_guideline_refs 가 맞춰 본다).

@pytest.mark.rule 표시가 붙은 시험 중 통과한 것의 서로 다른 규칙 번호를 센다.
작성자 대조 전 정답으로 통과한 것(XPASS, 그리고 통과 목록의 unverified 골든)은 따로 센다.
"""
import json
import os

RULE_TOTAL = 221
# 11장(표)·7장(상자)은 1차 분모 221 밖 — 2차 범위 규칙으로 장마다 따로 센다. 분모 = 그 장의 [V] 수
# (11장 223: 12-24 사용자 결정, 7장 45: 12-29 사용자 결정 — history.md)
SCOPE2 = {"R11-": ("11장 표", 223), "R07-": ("7장 상자", 45)}
SCOPE2_PREFIX = tuple(SCOPE2)
SCOPE2_TOTAL = sum(total for _, total in SCOPE2.values())
_passed: set[str] = set()
_xpassed: set[str] = set()
_by_rule: dict[str, set[str]] = {}   # 규칙 → 그 규칙을 확인하고 통과한 시험 (파일::함수, corpus/build_rules.py 가 씀)


def _rules(item):
    return {m.args[0] for m in item.iter_markers("rule") if m.args}


def pytest_collection_modifyitems(session, config, items):
    for item in items:
        item.user_properties.append(("rules", sorted(_rules(item))))
        item.user_properties.append(("unverified", item.get_closest_marker("unverified") is not None))


def pytest_runtest_logreport(report):
    if report.when != "call":
        return
    props = dict(report.user_properties)
    rules = props.get("rules", [])
    if not report.passed:
        return
    if hasattr(report, "wasxfail") or props.get("unverified"):
        _xpassed.update(rules)
    else:
        _passed.update(rules)
        test = report.nodeid.split("[")[0]
        for r in rules:
            _by_rule.setdefault(r, set()).add(test if test.startswith("tests/") else "tests/" + test)


def pytest_terminal_summary(terminalreporter):
    first = {r for r in _passed if not r.startswith(SCOPE2_PREFIX)}
    xp = {r for r in _xpassed - _passed if not r.startswith(SCOPE2_PREFIX)}
    terminalreporter.write_line(
        f"시험으로 확인된 규칙: {len(first)} / {RULE_TOTAL}"
        f" (검수 전 정답으로만 맞은 규칙 {len(xp)}개 따로)"
    )
    for prefix, (name, total) in SCOPE2.items():
        second = {r for r in _passed if r.startswith(prefix)}
        terminalreporter.write_line(f"2차 범위 규칙({name}): {len(second)} / {total}")


def pytest_sessionfinish(session, exitstatus):
    """EBF_RULES_OUT이 있으면 통과·대조 전 통과 규칙 번호를 JSON으로 남김(eval/rule_coverage.py·stats.py가 읽음)."""
    out = os.environ.get("EBF_RULES_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"passed": sorted(_passed), "xpassed": sorted(_xpassed - _passed),
                   "by_rule": {r: sorted(t) for r, t in sorted(_by_rule.items())}}, f, ensure_ascii=False)

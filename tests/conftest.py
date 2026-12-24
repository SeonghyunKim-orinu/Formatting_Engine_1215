"""시험 집계: 「시험으로 확인된 규칙 수 / 221」 (ROADMAP 주간 공유 지표)와 2차 범위 규칙(11장 표) 따로.

@pytest.mark.rule 표시가 붙은 시험 중 통과한 것의 서로 다른 규칙 번호를 센다.
작성자 대조 전 정답으로 통과한 것(XPASS, 그리고 통과 목록의 unverified 골든)은 따로 센다.
"""
import json
import os

RULE_TOTAL = 221
# 11장(표)은 1차 분모 221 밖 — 2차 범위 규칙으로 따로 센다. 분모 = 11장 [V] 223 (12-24 사용자 결정, decisions.md)
SCOPE2_PREFIX, SCOPE2_TOTAL = ("R11-",), 223
_passed: set[str] = set()
_xpassed: set[str] = set()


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


def pytest_terminal_summary(terminalreporter):
    first = {r for r in _passed if not r.startswith(SCOPE2_PREFIX)}
    xp = {r for r in _xpassed - _passed if not r.startswith(SCOPE2_PREFIX)}
    terminalreporter.write_line(
        f"시험으로 확인된 규칙: {len(first)} / {RULE_TOTAL}"
        f" (검수 전 정답으로만 맞은 규칙 {len(xp)}개 따로)"
    )
    second = {r for r in _passed if r.startswith(SCOPE2_PREFIX)}
    terminalreporter.write_line(f"2차 범위 규칙(11장 표): {len(second)} / {SCOPE2_TOTAL}")


def pytest_sessionfinish(session, exitstatus):
    """EBF_RULES_OUT이 있으면 통과·대조 전 통과 규칙 번호를 JSON으로 남김(scripts/rule_coverage.py·stats.py가 읽음)."""
    out = os.environ.get("EBF_RULES_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"passed": sorted(_passed), "xpassed": sorted(_xpassed - _passed)}, f, ensure_ascii=False)

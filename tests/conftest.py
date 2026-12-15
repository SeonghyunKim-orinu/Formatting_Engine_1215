"""시험 집계: 「시험으로 확인된 규칙 수 / 219」 (ROADMAP 주간 공유 지표).

@pytest.mark.rule 표시가 붙은 시험 중 통과한 것의 서로 다른 규칙 번호를 센다.
검수 전 정답(xfail)으로 통과한 XPASS는 따로 센다.
"""
RULE_TOTAL = 219
_passed: set[str] = set()
_xpassed: set[str] = set()


def _rules(item):
    return {m.args[0] for m in item.iter_markers("rule") if m.args}


def pytest_collection_modifyitems(session, config, items):
    for item in items:
        item.user_properties.append(("rules", sorted(_rules(item))))


def pytest_runtest_logreport(report):
    if report.when != "call":
        return
    rules = dict(report.user_properties).get("rules", [])
    if report.passed and not hasattr(report, "wasxfail"):
        _passed.update(rules)
    elif report.passed and hasattr(report, "wasxfail"):
        _xpassed.update(rules)


def pytest_terminal_summary(terminalreporter):
    xp = _xpassed - _passed
    terminalreporter.write_line(
        f"시험으로 확인된 규칙: {len(_passed)} / {RULE_TOTAL}"
        f" (검수 전 정답으로만 맞은 규칙 {len(xp)}개 따로)"
    )

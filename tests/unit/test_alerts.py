import pytest

from en_braille_formats.common.alerts import Alert, Alerts


def test_groups():
    a = Alerts()
    a.add("FORCED_SPLIT", "쪽 1 줄 3", ["R01-088"])
    a.add("TABLE_SKIPPED", "블록 4")
    assert [x.code for x in a.findings()] == ["FORCED_SPLIT"]
    assert [x.code for x in a.asks()] == ["TABLE_SKIPPED"]


def test_unknown_code_is_refused():
    with pytest.raises(ValueError):
        Alert("MY_NEW_CODE", "x")

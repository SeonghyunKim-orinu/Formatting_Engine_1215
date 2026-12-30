"""eval/audit.py — BRF 감사(ko eval/audit.py brf 와 같은 절차)의 가짜 번역기와 대상이 늘 같은 값을 낸다."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("audit", Path(__file__).resolve().parents[1] / "eval" / "audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_fake_translator_is_fixed_braille():
    out = audit.fake("Ab c")
    assert out == audit.fake("Ab c") and len(out) == 4 and out[2] == "⠀"
    assert all(0x2800 <= ord(ch) <= 0x28FF for ch in out)


def test_goldens_hash_without_errors_and_repeatably():
    a, b = audit.goldens(), audit.goldens()
    assert a and a == b
    assert not any(v["brf"].startswith("ERR") for v in a.values())

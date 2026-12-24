"""format_ir의 오류 경계 (2차 기획서 2.3): 번역기가 어디서 실패해도 예외 대신 engine_errors.

번역기는 블록 점역(ueb.translate_blocks)만이 아니라 버전 확인(version), 긴 낱말 나누기 함수 만들기
(lines.make_divider), 쪽 채우기 중 긴 낱말 나누기(divide)에서도 불린다. 12-16까지는 블록 점역의
TranslationMissing·TranslatorError만 engine_errors로 바뀌고 나머지는 format_ir 밖으로 터졌다.

약속:
- 부르는 쪽의 입력 오류(잘못된 IR·설정, 번역기 없음)는 바로 예외 — IRError · ConfigError · TypeError
- 번역기의 실행 실패는 어디서 나든 Result(brf="", pages=[], engine_errors=[…]), 그때까지의 알림은 담음
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.config import ConfigError
from en_braille_formats.model import ir
from en_braille_formats.translate import translators as T

D = T.DictTranslator({
    "meningitis": "⠍⠢⠔⠛⠊⠞⠊⠎", "men": "⠍⠢", "ingitis": "⠔⠛⠊⠞⠊⠎", "meningi": "⠍⠢⠔⠛⠊", "tis": "⠞⠊⠎",
    "butter": "⠃⠥⠞⠞⠻", "but": "⠃", "ter": "⠞⠻", "Hello.": "⠠⠓⠑⠇⠇⠕⠲",
})
CANDIDATES = {"meningitis": ["men", "in", "gi", "tis"], "butter": ["but", "ter"]}
NARROW = {"page": {"cells_per_line": 7}}          # meningitis(8칸)가 한 줄에 안 들어가 divide가 불림
IR = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": "meningitis"},
                           {"type": "table", "cells": ["a"]}]}


class Failing:
    """bad에 든 글을 받으면 exc를 낸다. 그 밖은 사전 번역기."""

    def __init__(self, bad, exc):
        self.bad, self.exc = set(bad), exc

    def translate(self, texts):
        if any(t in self.bad for t in texts):
            raise self.exc
        return D.translate(texts)


class NthCallFails:
    """n번째 translate 호출에서 실패한다 (0부터). forever면 그 뒤로 계속 실패한다. 호출 수를 센다."""

    def __init__(self, n, exc=None, forever=False):
        self.n, self.calls, self.exc, self.forever = n, 0, exc or T.TranslatorError("서버가 끊김"), forever

    def translate(self, texts):
        k, self.calls = self.calls, self.calls + 1
        if k == self.n or (self.forever and k > self.n):
            raise self.exc
        return D.translate(texts)


def run(translator, **kw):
    kw.setdefault("end_statement", False)
    return api.format_ir(IR, translator, overrides=NARROW, hyphenation=CANDIDATES, **kw)


def assert_engine_error(res, needle=""):
    assert res.engine_errors, "engine_errors가 비어 있음"
    assert res.brf == "" and res.pages == []
    assert any(needle in e for e in res.engine_errors), res.engine_errors


# ---- 번역기가 불리는 네 곳 ----------------------------------------------------------------------

def test_failure_in_block_translation():
    assert_engine_error(run(Failing({"meningitis"}, T.TranslatorError("서버가 끊김"))), "서버가 끊김")


def test_failure_while_building_divider():
    """make_divider는 후보 낱말을 미리 점역한다 — 원고에 없는 낱말(butter)에서 실패해도."""
    assert_engine_error(run(Failing({"butter"}, T.TranslatorError("서버가 끊김"))), "서버가 끊김")


def test_failure_while_dividing_long_word_in_fill():
    """쪽 채우기 중 긴 낱말 조각(men / ingitis)을 다시 점역하다 실패."""
    assert_engine_error(run(Failing({"men"}, T.TranslatorError("서버가 끊김"))), "서버가 끊김")


def test_failure_in_version():
    class VersionFails(Failing):
        def version(self):
            raise T.TranslatorError("/version 실패")

    assert_engine_error(run(VersionFails(set(), None)), "/version 실패")


def test_alerts_found_before_failure_are_kept():
    """표(TABLE_SKIPPED)는 점역에서 알림이 된 뒤, 쪽 채우기의 divide에서 실패 — 알림은 결과에 남는다."""
    res = run(Failing({"men"}, T.TranslatorError("서버가 끊김")))
    assert_engine_error(res)
    assert "TABLE_SKIPPED" in [a.code for a in res.asks]


# ---- 번역기가 약속과 다른 것을 낼 때 --------------------------------------------------------------

@pytest.mark.parametrize("exc", [RuntimeError("라이브러리 오류"), ValueError("라이브러리 오류"),
                                 KeyError("라이브러리 오류"), ZeroDivisionError("라이브러리 오류")],
                         ids=["RuntimeError", "ValueError", "KeyError", "ZeroDivisionError"])
@pytest.mark.parametrize("where", ["meningitis", "butter", "men"], ids=["block", "divider", "divide"])
def test_any_translator_exception_becomes_engine_error(exc, where):
    """로컬 엔진 등 번역기 안의 예외가 무엇이든, 어디서 나든 engine_errors (이름과 메시지를 담음)."""
    assert_engine_error(run(Failing({where}, exc)), type(exc).__name__)


@pytest.mark.parametrize("output, needle", [
    (lambda texts: [None for _ in texts], "글이 아닌"),
    (lambda texts: [1 for _ in texts], "글이 아닌"),
    (lambda texts: None, "목록이 아닙니다"),
    (lambda texts: [], "결과 수"),
    (lambda texts: ["⠁"] * (len(texts) + 1), "결과 수"),
], ids=["None", "int", "not-a-list", "too-few", "too-many"])
def test_malformed_translator_output_becomes_engine_error(output, needle):
    class Odd:
        def translate(self, texts):
            return output(list(texts))

    assert_engine_error(api.format_ir(IR, Odd(), end_statement=False), needle)


def test_missing_piece_in_divider_still_falls_back_to_forced_split():
    """나눌 조각이 사전에 없는 것(TranslationMissing)은 실패가 아니라 '그 자리에서 못 나눔' — 기존 동작 유지."""
    res = api.format_ir(IR, D, overrides=NARROW, hyphenation={"meningitis": ["me", "ningitis"]},
                        end_statement=False)
    assert res.engine_errors == []
    assert "FORCED_SPLIT" in [a.code for a in res.findings]
    assert res.preserve_ok


def test_no_exception_whichever_call_fails():
    """번역기 호출을 하나씩 차례로 실패시켜도 format_ir는 늘 Result를 돌려준다.

    그 뒤로 계속 실패하면(서버가 끊김) 반드시 engine_errors. 한 번만 실패하면 engine_errors이거나, 미리 받는 묶음만
    실패한 것이라 필요한 글을 다시 받아 만든 결과(실패가 없을 때와 같은 BRF)다 (12-24 요청 묶기).
    """
    probe = NthCallFails(-1)
    ok = run(probe)
    assert ok.engine_errors == [] and ok.preserve_ok
    assert probe.calls >= 3                       # 블록 점역 · 나누기 함수 만들기 · 조각 점역
    for n in range(probe.calls):
        for exc in (T.TranslatorError("끊김"), RuntimeError("라이브러리")):
            assert_engine_error(run(NthCallFails(n, exc, forever=True)))
            once = run(NthCallFails(n, exc))
            if not once.engine_errors:
                assert once.brf == ok.brf and once.preserve_ok


# ---- 부르는 쪽의 입력 오류는 바로 예외 ---------------------------------------------------------------

@pytest.mark.parametrize("translator", [None, object(), 42], ids=["None", "object", "int"])
def test_not_a_translator_is_refused(translator):
    with pytest.raises(TypeError, match="translate"):
        api.format_ir(IR, translator)


def test_object_whose_translate_is_unrelated_is_an_engine_error():
    """translate가 있지만 번역기가 아닌 것(str.translate)은 막을 수 없다 — 실패는 engine_errors로."""
    assert_engine_error(api.format_ir(IR, "ueb"), "번역기 결과")


@pytest.mark.parametrize("data", [None, [], {"body": "x"}], ids=["None", "list", "body-not-list"])
def test_invalid_ir_still_raises(data):
    with pytest.raises(ir.IRError):
        api.format_ir(data, D)


def test_invalid_config_still_raises():
    with pytest.raises(ConfigError):
        api.format_ir(IR, D, overrides={"page": {"cells_per_line": 0}})


# ---- 감싼 번역기 (translators.guarded) ---------------------------------------------------------

def test_guarded_passes_results_and_missing_through():
    g = T.guarded(D)
    assert g.translate(["men", "tis"]) == ["⠍⠢", "⠞⠊⠎"]
    with pytest.raises(T.TranslationMissing):
        g.translate(["없는 글"])
    assert g.version() is None                      # 사전 번역기에는 version이 없음


def test_guarded_hides_nothing_but_keeps_cause():
    g = T.guarded(Failing({"men"}, ZeroDivisionError("원인")))
    with pytest.raises(T.TranslatorError, match="ZeroDivisionError: 원인") as e:
        g.translate(["men"])
    assert isinstance(e.value.__cause__, ZeroDivisionError)


def test_guarded_twice_is_same_object():
    g = T.guarded(D)
    assert T.guarded(g) is g

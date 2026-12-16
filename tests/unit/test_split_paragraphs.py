"""원본 쪽 사이에서 나뉜 단락과 대응 단위 알림 (2차 기획서 4.4, 1차 완료 기준 4).

CUT_UNSURE · PAGE_SPLIT_WORD(E-1 기본값) · PARA_ONLY_MAPPING(E-2 기본값) · NESTED_LIST가 findings에 들어가는지 본다.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.translate import translators
from helpers import brf_pages


def split_doc(front, back, join="space"):
    return {"meta": {"language": "en"}, "body": [
        {"type": "page", "n": "1"}, {"type": "para", "style": "indented", "text": front},
        {"type": "page", "n": "2"}, {"type": "para", "style": "indented", "text": back, "cont": True, "join": join}]}


def codes(alerts):
    return [a.code for a in alerts]


@pytest.mark.rule("R01-095")
def test_split_paragraph_with_clean_cut_has_no_alert():
    tr = translators.DictTranslator.from_brf({"one two": "one two", "three four.": "?ree f\\r4",
                                      "one two three four.": "one two ?ree f\\r4"})
    res = api.format_ir(split_doc("one two", "three four."), tr, end_statement=False)
    p = brf_pages(res.pages)[0]
    assert p[0].startswith("  ONE TWO") and p[1].startswith("---") and p[2] == "?REE F\\R4"
    assert res.findings == [] and res.preserve_ok


@pytest.mark.rule("R01-091")
def test_cut_unsure_is_a_finding():
    # 이어 점역하면 앞·뒤 조각 모양이 모두 달라지는 경우(시험용 가상 점자): 경계를 확실히 못 찾음
    tr = translators.DictTranslator.from_brf({"and the": "& !", "end.": "5d4", "and the end.": "&!5d4"})
    res = api.format_ir(split_doc("and the", "end."), tr, end_statement=False)
    assert codes(res.findings) == ["CUT_UNSURE"]
    assert res.preserve_ok and not res.engine_errors


@pytest.mark.rule("R01-091")
def test_word_split_between_print_pages_gets_hyphen_and_finding():
    tr = translators.DictTranslator.from_brf({"abc": "abc", "def": "def", "abcdef": "abcdef"})
    res = api.format_ir(split_doc("abc", "def", join="none"), tr, end_statement=False)
    p = brf_pages(res.pages)[0]
    assert p[0].startswith("  ABC-") and p[2] == "DEF"          # E-1 기본값: 앞 조각 끝 ⠤
    assert codes(res.findings) == ["PAGE_SPLIT_WORD"]


def test_sentence_mapping_mismatch_is_a_finding():
    tr = translators.DictTranslator.from_brf({"One. Two.": ",one4 ,two4", "One.": ",one4", "Two.": ",two4"})
    same = api.format_ir({"meta": {}, "body": [{"type": "para", "text": "One. Two."}]}, tr,
                         sentence_mapping=True, end_statement=False)
    assert same.findings == []
    tr2 = translators.DictTranslator.from_brf({"One. Two.": ",,one4 ,two4", "One.": ",one4", "Two.": ",two4"})
    diff = api.format_ir({"meta": {}, "body": [{"type": "para", "text": "One. Two."}]}, tr2,
                         sentence_mapping=True, end_statement=False)
    assert codes(diff.findings) == ["PARA_ONLY_MAPPING"]           # E-2 기본값: 단락 통째 결과를 씀
    assert brf_pages(diff.pages)[0][0].startswith("  ,,ONE4")


@pytest.mark.rule("R08-009")
def test_nested_list_is_flattened_with_finding():
    tr = translators.DictTranslator.from_brf({"a": "a", "b": "b"})
    res = api.format_ir({"meta": {}, "body": [{"type": "list", "items": [
        {"text": "a"}, {"text": "b", "level": 2}]}]}, tr, end_statement=False)
    p = brf_pages(res.pages)[0]
    assert p[:2] == ["A", "B"]
    assert codes(res.findings) == ["NESTED_LIST"]

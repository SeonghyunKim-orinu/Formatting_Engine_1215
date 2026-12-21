"""공개 API (할 일 4-4): format_ir의 결과 모양, BRF 문자열, 오류 처리."""
import pytest

from en_braille_formats import __version__, api
from en_braille_formats.model import ir
from en_braille_formats.translate import translators

TR = translators.DictTranslator.from_brf({"Hello.": ",hello4", "Table here.": ",table "})


def doc(*body, **meta):
    return {"meta": {"language": "en", **meta}, "body": list(body)}


def test_to_brf_text_uses_crlf_and_form_feed():
    assert api.to_brf_text([["⠁⠃", ""], ["⠉"]]) == "AB\r\n\r\n\fC\r\n\f"


def test_result_carries_version_and_empty_alerts():
    res = api.format_ir(doc({"type": "para", "text": "Hello."}), TR)
    assert res.version == __version__
    assert res.findings == [] and res.asks == [] and res.engine_errors == []
    assert res.brf.startswith("  ,HELLO4")


def test_missing_translation_goes_to_engine_errors():
    res = api.format_ir(doc({"type": "para", "text": "Unknown."}), TR)
    assert res.engine_errors and res.pages == [] and res.brf == ""


def test_invalid_ir_is_refused_with_reasons():
    with pytest.raises(ir.IRError) as e:
        api.format_ir({"meta": {}, "body": [{"type": "nope"}]}, TR)
    assert e.value.reasons


def test_table_and_image_are_alerts_not_output():
    res = api.format_ir(doc({"type": "para", "text": "Hello."}, {"type": "table", "rows": []},
                            {"type": "image"}), TR)
    assert [a.code for a in res.asks] == ["TABLE_SKIPPED"]
    assert [a.code for a in res.findings] == ["IMAGE_SKIPPED"]


def test_end_statement_can_be_turned_off():
    on = api.format_ir(doc({"type": "para", "text": "Hello."}), TR)
    off = api.format_ir(doc({"type": "para", "text": "Hello."}), TR, end_statement=False)
    assert "@.<" in on.brf and "@.<" not in off.brf


def test_parse_file_reads_only_docx():
    with pytest.raises(ValueError, match="DOCX"):
        api.parse_file("x.hwpx")


def test_alerts_carried_in_ir_go_to_result():
    """parse_file이 IR에 담은 쪽 경계 알림(PAGE_COUNT_MISMATCH)이 format_ir 결과 asks로 나온다."""
    data = {"meta": {"language": "en"}, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "x"}],
            "alerts": [{"code": "PAGE_COUNT_MISMATCH", "where": "원본 쪽 2", "rules": ["R01-092"],
                        "message": "못 찾음"}]}
    res = api.format_ir(data, translators.DictTranslator.from_brf({"x": "X"}), end_statement=False)
    assert [a.code for a in res.asks] == ["PAGE_COUNT_MISMATCH"]

"""공개 API (할 일 4-4): format_ir의 결과 모양, BRF 문자열, 오류 처리."""
import pytest

from en_braille_formats import __version__, api, ir, ueb

TR = ueb.DictTranslator.from_brf({"Hello.": ",hello4", "Table here.": ",table "})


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


def test_parse_file_waits_for_extract():
    with pytest.raises(NotImplementedError):
        api.parse_file("x.docx")

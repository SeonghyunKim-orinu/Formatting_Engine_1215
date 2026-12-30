"""공개 계약 (ko_braille_formats 와 같은 모양): parse_file(바이트, 이름) → {ir, warnings}, format_ir(IR) → dict.

ko 의 __init__ 공개 계약과 이름·인자·반환 열쇠·실패 규약을 맞춘다. 개발용 입구(run·read·Result)는 test_api.
"""
import copy
import io
import json
import zipfile

import pytest

import en_braille_formats as en
from en_braille_formats import ir
from en_braille_formats import pipeline
from en_braille_formats import translate as T

import workspace

TR = T.DictTranslator.from_brf({"Hello.": ",hello4", "World.": ",world4"})
DOC = {"meta": {"language": "en"}, "body": [{"type": "para", "text": "Hello."}]}
KO_KEYS = {"ir", "pages", "brf", "asks", "findings", "engine_errors", "version"}

_CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
       '<Default Extension="xml" ContentType="application/xml"/>'
       '<Override PartName="/word/document.xml" '
       'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
         'Target="word/document.xml"/></Relationships>')


def docx(*paras: str) -> bytes:
    """문단만 있는 가장 작은 DOCX 바이트."""
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paras)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document '
           'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body>{body}</w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


# ---- 이름 ------------------------------------------------------------------------------------------

def test_public_names_match_ko_contract():
    """ko __init__.__all__ 과 같은 이름을 내보낸다."""
    assert set(en.__all__) == {"__version__", "parse_file", "format_ir", "ParseError", "UnsupportedFormat",
                               "TranslatorError", "make_brf", "GatewayTranslator", "default_gateway",
                               "ir", "layout", "brf"}
    for name in en.__all__:
        assert getattr(en, name) is not None


def test_errors_are_the_shared_extract_errors():
    from braille_formats_extract.common import ParseError
    assert en.ParseError is ParseError
    assert issubclass(en.UnsupportedFormat, ParseError)
    assert en.TranslatorError is T.TranslatorError


# ---- format_ir ----------------------------------------------------------------------------------------

def test_format_ir_returns_ko_keys_as_plain_data():
    out = en.format_ir(DOC, TR)
    assert KO_KEYS <= set(out)
    assert out["brf"].startswith("  ,HELLO4") and out["engine_errors"] == []
    assert out["version"] == en.__version__
    assert out["pages"] and all(isinstance(line, str) for p in out["pages"] for line in p)
    json.dumps(out, ensure_ascii=False)   # dict 그대로 JSON 으로 보낼 수 있다 (ko 와 같음)


def test_format_ir_matches_run():
    """공개 계약은 개발용 run 과 같은 결과를 꺼낸다 (모양만 다르다)."""
    out, res = en.format_ir(DOC, TR), pipeline.run(copy.deepcopy(DOC), TR)
    assert out["brf"] == res.brf and out["pages"] == res.pages
    assert out["lint"] == res.lint and out["preserve_problems"] == res.preserve_problems


def test_format_ir_does_not_change_doc():
    before = copy.deepcopy(DOC)
    out = en.format_ir(DOC, TR)
    assert DOC == before and out["ir"] == before and out["ir"] is not DOC


def test_alerts_are_dicts():
    doc = {"meta": {"language": "en"}, "body": [{"type": "para", "text": "Hello."}, {"type": "table", "rows": []},
                                                {"type": "image"}]}
    out = en.format_ir(doc, TR)
    assert [a["code"] for a in out["asks"]] == ["TABLE_SKIPPED"]
    assert [a["code"] for a in out["findings"]] == ["IMAGE_SKIPPED"]
    assert set(out["asks"][0]) == {"code", "where", "rules", "message"}
    assert isinstance(out["asks"][0]["rules"], list)


def test_callable_translator_like_ko():
    """ko 처럼 callable(text) → 점자 글, 또는 /convert 꼴 dict 를 번역기로 받는다."""
    table = {"Hello.": "⠠⠓⠑⠇⠇⠕⠲"}
    by_str = en.format_ir(DOC, lambda t: table[t])
    by_dict = en.format_ir(DOC, lambda t: {"braille_text": table[t]})
    assert by_str["brf"] == by_dict["brf"] == en.format_ir(DOC, TR)["brf"]


def test_make_brf(tmp_path):
    out = tmp_path / "x.brf"
    text = en.make_brf(DOC, TR, str(out))
    assert text == en.format_ir(DOC, TR)["brf"] and out.read_bytes() == text.encode("ascii")


def test_translator_outage_raises_like_ko():
    """번역기 장애는 TranslatorError 로 멈춘다 — 원문이 실린 결과를 정상 결과로 내보내지 않는다 (ko 실패 규약)."""
    def down(_):
        raise ConnectionError("연결 실패")
    with pytest.raises(en.TranslatorError, match="ConnectionError"):
        en.format_ir(DOC, down)


def test_missing_piece_is_data_not_exception():
    """사전에 없는 글처럼 결과를 만들지 못한 이유는 engine_errors 에 담는다."""
    out = en.format_ir({"meta": {"language": "en"}, "body": [{"type": "para", "text": "Unknown."}]}, TR)
    assert out["engine_errors"] and out["brf"] == "" and out["pages"] == []


def test_invalid_ir_is_value_error_with_reasons():
    with pytest.raises(ValueError) as e:
        en.format_ir({"meta": {}, "body": [{"type": "nope"}]}, TR)
    assert isinstance(e.value, ir.IRError) and e.value.reasons


def test_default_translator_is_gateway(monkeypatch):
    """번역기를 주지 않으면 default_gateway() — .env 의 ueb-api (주소가 없으면 TranslatorError)."""
    monkeypatch.setattr("braille_formats_extract.common.load_env", lambda: None)
    monkeypatch.delenv("UEB_API_URL", raising=False)
    with pytest.raises(en.TranslatorError, match="UEB_API_URL"):
        en.format_ir(DOC)
    monkeypatch.setenv("UEB_API_URL", "http://localhost:9")
    assert isinstance(en.default_gateway(), en.GatewayTranslator)


# ---- parse_file --------------------------------------------------------------------------------------

def test_parse_file_reads_docx_bytes():
    got = en.parse_file(docx("Hello.", "World."), "story.docx")
    assert set(got) == {"ir", "warnings"} and got["warnings"] == []
    texts = [n.get("text") for n in got["ir"]["body"] if n.get("type") == "para"]
    assert texts == ["Hello.", "World."]
    assert en.format_ir(got["ir"], TR)["engine_errors"] == []


def test_parse_file_reads_by_content_and_warns():
    """확장자와 내용이 다르면 내용대로 읽고 안내를 warnings 에 (ko 와 같음)."""
    got = en.parse_file(docx("Hello."), "story.hwpx")
    assert got["warnings"] and "docx" in got["warnings"][0]


@pytest.mark.parametrize("blob, name", [(b"plain text", "a.txt"), (b"x", "noext"), (b"%PDF-1.4", "a.pdf")])
def test_parse_file_refuses_other_formats(blob, name):
    with pytest.raises(en.UnsupportedFormat):
        en.parse_file(blob, name)


def test_parse_file_broken_docx_is_parse_error():
    with pytest.raises(en.ParseError):
        en.parse_file(b"PK\x03\x04broken", "a.docx")


def test_parse_file_zip_bomb_limit():
    with pytest.raises(en.ParseError, match="압축을 푼 크기"):
        en.parse_file(docx("Hello."), "a.docx", max_unzipped=10)


def test_parse_file_same_ir_as_read():
    """바이트 입구와 파일 입구가 같은 IR 을 만든다 (인쇄 PDF 포함) — 시험 원고가 있을 때만."""
    d = workspace.manuscript_dir()
    exp = json.loads((workspace.ROOT / "tests" / "data" / "manuscript_expect.json").read_text(encoding="utf-8"))
    src, pdf = d / exp["docx"], d / exp["pdf"]
    if not (src.exists() and pdf.exists()):
        pytest.skip("시험 원고 없음")
    got = en.parse_file(src.read_bytes(), src.name, pdf=pdf.read_bytes())["ir"]
    assert got == pipeline.read(src, pdf)


# ---- process · main (ko 의 python -m ko_braille_formats.pipeline 과 같은 자리) ------------------------

def test_process_writes_brf_and_report(tmp_path):
    src = tmp_path / "My Story!.docx"
    src.write_bytes(docx("Hello.", "World."))
    r = pipeline.process(str(src), str(tmp_path / "out"), translator=TR)
    assert r["slug"] == "My_Story" and r["engine_errors"] == [] and r["pages"] >= 1
    brf = (tmp_path / "out" / "My_Story.brf").read_bytes().decode("ascii")
    assert brf == en.format_ir(en.parse_file(src.read_bytes(), src.name)["ir"], TR)["brf"]
    report = json.loads((tmp_path / "out" / "My_Story.report.json").read_text(encoding="utf-8"))
    assert {"asks", "findings", "engine_errors", "lint", "version", "warnings"} <= set(report)


def test_main_cli(tmp_path, capsys, monkeypatch):
    src = tmp_path / "a.docx"
    src.write_bytes(docx("Hello."))
    monkeypatch.setattr(pipeline, "default_gateway", lambda: TR)
    assert pipeline.main([str(src), str(tmp_path / "o")]) == 0
    assert (tmp_path / "o" / "a.brf").exists() and "쪽 1" in capsys.readouterr().out
    assert pipeline.main([str(tmp_path / "x.txt"), str(tmp_path / "o")]) == 2   # 없는 파일 — 한 줄 오류

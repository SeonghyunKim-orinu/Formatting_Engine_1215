"""Word 「Strict Open XML 문서」로 저장한 DOCX (12-28 W38 → PR 검토 의견 3).

Strict는 네임스페이스가 `http://purl.oclc.org/ooxml/wordprocessingml/main`이고 길이에 단위(`18pt`)를 붙인다.
목록·첫 줄 들여쓰기는 extract 가 읽는다: 요소를 이름으로만 찾으므로 네임스페이스와 상관없고, 길이는 단위까지 읽는다
(`formats.docx._len_twips`). en 이 직접 읽는 값(표 제목 행 등)은 `document._xml`이 Strict를 Transitional로 바꿔 읽는다.
"""
import zipfile

import pytest

from braille_formats_extract.formats import docx as xdocx
from en_braille_formats import pipeline as api

T = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://purl.oclc.org/ooxml/wordprocessingml/main"


def _docx(tmp_path, ns, first, name):
    paras = [
        f'<w:p><w:pPr><w:ind w:firstLine="{first}"/></w:pPr><w:r><w:t>Indented paragraph one.</w:t></w:r></w:p>',
        '<w:p><w:pPr><w:pStyle w:val="ListBullet"/></w:pPr><w:r><w:t>Item from a list style.</w:t></w:r></w:p>',
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="3"/></w:numPr></w:pPr>'
        '<w:r><w:t>Item with direct numbering.</w:t></w:r></w:p>',
        '<w:p><w:r><w:t>Plain blocked paragraph.</w:t></w:r></w:p>',
    ]
    doc = f'<?xml version="1.0"?><w:document xmlns:w="{ns}"><w:body>{"".join(paras)}</w:body></w:document>'
    styles = (f'<?xml version="1.0"?><w:styles xmlns:w="{ns}"><w:style w:type="paragraph" w:styleId="ListBullet">'
              '<w:pPr><w:numPr><w:numId w:val="5"/></w:numPr></w:pPr></w:style></w:styles>')
    numbering = (f'<w:numbering xmlns:w="{ns}"><w:abstractNum w:abstractNumId="0">'
                 '<w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl>'
                 '<w:lvl w:ilvl="1"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl></w:abstractNum>'
                 '<w:num w:numId="3"><w:abstractNumId w:val="0"/></w:num>'
                 '<w:num w:numId="5"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/numbering.xml", numbering)
    return path


def _shape(path):
    out = []
    for n in api.read(path)["body"]:
        if n["type"] == "list":
            out += [("item", it["level"]) for it in n["items"]]
        elif n["type"] == "para":
            out.append((n["style"], None))
    return out


def test_w38_strict_reads_the_same_as_transitional(tmp_path):
    want = [("indented", None), ("item", 1), ("item", 2), ("blocked", None)]
    assert _shape(_docx(tmp_path, T, "360", "t.docx")) == want
    assert _shape(_docx(tmp_path, S, "18pt", "s.docx")) == want


@pytest.mark.parametrize("value, twips", [("18pt", 360), ("0.25in", 360), ("1cm", 567), ("360", 360), ("12.5pt", 250),
                                          ("", None), ("x", None)])
def test_w38_length_units(value, twips):
    assert xdocx._len_twips(value) == twips

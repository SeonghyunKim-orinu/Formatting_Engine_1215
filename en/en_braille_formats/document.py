"""[층 5] 원고 → 영어 IR — extract 결과에서 제목·단락·목록·각주·표 검출, 그림은 image 노드. 할 일 4-1.

구조는 한글 저장소의 extract(점자와 무관한 추출 결과 {meta, items, notes})로 읽고, 이 모듈이 영어 IR로 조립한다
(2차 기획서 2.1·2.2). extract는 같은 저장소의 `extract/` 패키지(braille_formats_extract)를 설치해 쓴다
(`pip install -e extract -e en`). 형식 모듈은 `braille_formats_extract.formats.<형식>`.

extract가 주지 않는 것 두 가지는 DOCX XML에서 직접 읽는다.
- 단락 첫 줄 들여쓰기 → para.style (R01-079·080: 인쇄본대로 3-1 / 1-1)
- 목록 문단 여부(numPr) → list 노드, 목록 단계(ilvl) → 항목 level (R08-009, 12-24)
원본 쪽 경계는 여기서 정하지 않는다. extract의 쪽 항목(Word 렌더 흔적, 문단 단위)은 인쇄 PDF가 없을 때만 쓴다(4-2, 2차 4.7).
"""
from __future__ import annotations

import importlib
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from braille_formats_extract.common import zip_tag_counts   # 원본 XML 태그 셈은 파서 기반 층(ko raw_counts 와 같은 함수)
from braille_formats_extract.parsing import INLINE_PIC, NOTE_REF

from . import ir

_LINE_MARKS = "  "
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# 문맥 전환 기호만 있는 줄 (R01-085·086): 글자·숫자 없이 기호와 빈칸만
_BREAK_LINE = re.compile(r"^[^\w\s]+(?:\s+[^\w\s]+)*$")


class ExtractUnavailable(RuntimeError):
    """extract 패키지를 찾지 못함."""


def load_extract(name: str = "docx"):
    """extract 형식 모듈(braille_formats_extract.formats.<name>)을 불러온다. 설치되지 않았으면 ExtractUnavailable."""
    mod = f"braille_formats_extract.formats.{name}"
    try:
        return importlib.import_module(mod)
    except ImportError as e:
        raise ExtractUnavailable(f"extract를 찾지 못했습니다: {mod} — 저장소 최상위에서 "
                                 f"`pip install -e extract -e en`") from e


# ---- DOCX에서 직접 읽는 정보 ---------------------------------------------------------------------
# 단락의 목록 여부·단계와 첫 줄 들여쓰기는 extract 결과(TextItem.list_level·first_indent)로 받는다(12-28 PR 검토 의견 3).
# 아래는 hwpx 등 다른 형식과 함께 정할 값이라 별도 과제로 남긴 직접 읽기: 표 제목 행 수, 쪽 나눔 수, Word 쪽 수, 문서 제목.
@dataclass
class TableInfo:
    """DOCX 표 하나: 대조용 첫 칸 글, 「제목 행 반복」(w:tblHeader) 표시가 붙은 앞 행 수 (12-24 표)."""
    key: str
    header: int


@dataclass
class DocxInfo:
    """DOCX에서 직접 읽은 정보: 표 제목 행, 쪽 나눔 수, Word가 기록한 쪽 수, 문서 제목."""
    tables: list[TableInfo] = field(default_factory=list)
    pages: int | None = None          # docProps/app.xml <Pages> (Word 마지막 저장 때 쪽 수)
    rendered_breaks: int = 0          # 본문의 <w:lastRenderedPageBreak> 수 (Word 가 마지막 저장 때 끊은 자리)
    explicit_breaks: int = 0          # 본문의 <w:br w:type="page"> 수 (직접 넣은 쪽 나눔)
    title: str | None = None          # docProps/core.xml dc:title


def norm_key(s: str) -> str:
    """대조용 글: NFKC 뒤 글자·숫자만 소문자로."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", s).lower() if ch.isalnum())


def _table_info(tbl) -> TableInfo:
    """본문 표(w:tbl) → 첫 칸 글의 대조용 글과 앞에서부터 이어진 제목 행(w:trPr/w:tblHeader) 수."""
    rows = tbl.findall(_W + "tr")
    first = rows[0].find(_W + "tc") if rows else None
    key = norm_key("".join(t.text or "" for t in first.iter(_W + "t"))) if first is not None else ""
    header = 0
    for tr in rows:
        pr = tr.find(_W + "trPr")
        if pr is None or pr.find(_W + "tblHeader") is None:
            break
        header += 1
    return TableInfo(key[:24], header)


def _grid_rows(payload: Any) -> tuple[list[list[str]], list[list[int]] | None] | None:
    """extract 표 → (칸 글 행들, spans 또는 None). 첫 행의 가로 병합(복합 표 상위 열 제목, §11.4.3)만 받아 rows를 칸
    격자로 펴고(가려진 칸은 "") spans를 돌려준다. 그 밖의 병합·세로 병합·표 속 표·그림이면 None (12-24, 12-29)."""
    if not isinstance(payload, dict):
        return None
    rows = payload.get("rows")
    if not isinstance(rows, list) or len(rows) < 2 or payload.get("subs") or payload.get("pics"):
        return None
    if not all(isinstance(r, list) and all(isinstance(c, str) for c in r) for r in rows):
        return None
    if any(v for r in payload.get("vcont") or [] for v in r):
        return None
    spans = payload.get("spans") or [[1] * len(r) for r in rows]
    if len(spans) != len(rows) or any(len(s) != len(r) for s, r in zip(spans, rows)):
        return None
    if any(v != 1 for s in spans[1:] for v in s):
        return None
    width = sum(spans[0])
    if width < 2 or any(len(r) != width for r in rows[1:]):
        return None
    if all(v == 1 for v in spans[0]):
        return rows, None
    grid, sp = [], []
    for text, v in zip(rows[0], spans[0]):
        grid += [text] + [""] * (v - 1)
        sp += [v] + [0] * (v - 1)
    return [grid] + rows[1:], [sp] + [[1] * width for _ in rows[1:]]


_STRICT = b"http://purl.oclc.org/ooxml/wordprocessingml/main"      # Word 「Strict Open XML 문서」 네임스페이스 (12-28 W38)


def _xml(z: zipfile.ZipFile, name: str):
    """DOCX 안 XML 을 읽는다. Strict 네임스페이스는 Transitional 로 바꿔 같은 이름으로 찾게 한다 (12-28 W38)."""
    data = z.read(name)
    if _STRICT in data:
        data = data.replace(_STRICT, _W[1:-1].encode())
    return ET.fromstring(data)


def read_docx_info(path: str | Path) -> DocxInfo:
    """본문 표의 제목 행, 쪽 나눔 수, Word 쪽 수, 제목 속성 (단락 서식은 extract 결과로 받음, 12-28)."""
    info = DocxInfo()
    with zipfile.ZipFile(path) as z:
        body = _xml(z, "word/document.xml").find(_W + "body")
        for p in (body if body is not None else []):
            if p.tag == _W + "tbl":
                info.tables.append(_table_info(p))
        root = _xml(z, "word/document.xml")      # 쪽 나눔은 본문 어디든(표 안 포함) 센다
        info.explicit_breaks = sum(1 for e in root.iter(_W + "br") if e.get(_W + "type") == "page")
        try:
            app = ET.parse(z.open("docProps/app.xml")).getroot()
            pg = next((e.text for e in app.iter() if e.tag.endswith("}Pages")), None)
            info.pages = int(pg) if pg and pg.isdigit() else None
        except KeyError:
            pass
        try:
            core = ET.parse(z.open("docProps/core.xml")).getroot()
            info.title = next((e.text.strip() for e in core.iter() if e.tag.endswith("}title") and e.text
                               and e.text.strip()), None)
        except KeyError:
            pass
    info.rendered_breaks = zip_tag_counts(path, "word/document", {"lastRenderedPageBreak": "n"}).get("n", 0)
    return info


# ---- extract 결과 → IR -----------------------------------------------------------------------
def _clean(s: str, html_entities: bool = False) -> str:
    """extract 표지를 걷는다: 본문 주석 표시 표지는 지우고 인쇄 표시 글자는 둔다, 칸 안 줄 표지는 빈칸.

    수식은 IR 약속(\\(…\\))으로 바꾼다(_math_spans, 12-17 M3). 보이지 않는 글자를 지우고 U+00A0은 빈칸,
    html_entities면 HTML 엔티티도 푼다(ir.clean_text, 12-17 I1·I2).
    """
    s = ir.clean_text(s, html_entities=html_entities)
    s = s.replace(NOTE_REF, "").replace(INLINE_PIC, " ")
    for m in _LINE_MARKS:
        s = s.replace(m, " ")
    return _math_spans(re.sub(r"[ \t]+", " ", s).strip())


def _math_spans(s: str) -> str:
    """extract의 수식 표기 → IR 수식 구간 (12-17 M3).

    extract는 Word 수식(OMML)을 글 자리에 `$LaTeX$`로, 원문 글자 `$`는 `\\$`로 준다
    (extract docx._para_text·mathtex.escape_dollar). 수식 밖 `\\$` → `$`, `$…$` → `\\(…\\)`.
    수식 안의 `\\$`(LaTeX 글자 $)는 그대로 둔다. 짝 없는 `$`가 남으면 글자 그대로 둔다.
    수식 밖의 원문 글자 `\\(` `\\)`는 IR 약속대로 `\\\\(` `\\\\)`로 적는다 — 수식 구간이 아님(12-17 N2).
    """
    if "$" not in s:
        return _literal_parens(s)
    out, inside, i = [], False, 0
    while i < len(s):
        if s.startswith("\\$", i):
            out.append("\\$" if inside else "$")
            i += 2
            continue
        if not inside and s[i:i + 2] in ("\\(", "\\)") and not (i and s[i - 1] == "\\"):
            out.append("\\" + s[i:i + 2])
            i += 2
            continue
        if s[i] == "$":
            out.append("\\)" if inside else "\\(")
            inside = not inside
        else:
            out.append(s[i])
        i += 1
    if inside:                                   # 짝 없는 $ — 수식으로 보지 않음
        return _literal_parens(s.replace("\\$", "$"))
    return "".join(out)


def _literal_parens(s: str) -> str:
    """원문 글자 `\\(` `\\)` → IR 표기 `\\\\(` `\\\\)` (12-17 N2). 이미 `\\\\`이 앞에 있으면 그대로."""
    return re.sub(r"(?<!\\)\\([()])", r"\\\\\1", s)


MATH_WARN = "수식 변환 경고 — "     # extract mathtex.wrap이 notes에 남기는 머리 (모르는 요소·기호)


def _math_alerts(notes: dict | None) -> list[dict]:
    """extract notes의 수식 변환 경고 → MATH_UNREAD 알림 (12-17 M3, 사용자 결정). 위치는 문서 전체(extract가 자리를 안 줌)."""
    out = []
    for key, n in (notes or {}).items():
        if isinstance(key, str) and key.startswith(MATH_WARN):
            out.append({"code": "MATH_UNREAD", "where": "문서 전체", "rules": [],
                        "message": f"원고 수식을 다 읽지 못함({n}곳): {key[len(MATH_WARN):]} — 점자 수식을 사람이 확인해야 함"})
    return out


_MARK = re.compile(r"^\s*(\d{1,3}|[^\w\s]{1,3})\s*")


def _note_mark(t: str) -> tuple[str, str]:
    """각주 첫 조각(표지 + 표시 + 글) → (표시, 글). 표시가 없으면 ('', 글)."""
    t = t.replace(NOTE_REF, "", 1)
    m = _MARK.match(t)
    if not m:
        return "", t.strip()
    return m.group(1), t[m.end():].strip()


def _table_text(payload: Any) -> list[str]:
    """표 항목의 칸 글 (PDF 대조용). extract 표 모양을 모르면 글을 모두 모은다."""
    out: list[str] = []

    def walk(v):
        """표 payload를 돌며 칸 글을 모은다 (XML·그림 등 글이 아닌 키는 건너뜀)."""
        if isinstance(v, str):
            if v.strip():
                out.append(v.strip())
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ("src_xml", "pics", "data", "diag"):
                    walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
    walk(payload)
    return out


def build_ir(src: dict, info: DocxInfo | None = None, *, use_doc_pages: bool = True,
             html_entities: bool = False) -> dict:
    """extract 결과 {meta, items, notes} → 영어 IR dict (2차 기획서 2.2).

    - 개요 수준이 있는 글 → heading(level), 목록 문단 → list, 기호만 있는 가운데 줄 → break(context)
    - 그 밖의 글 → para. 첫 줄 들여쓰기가 있으면 indented(3-1), 없으면 blocked(1-1) (R01-079·080)
    - 각주 → 그 문단 바로 뒤 footnote(mark, text). 같은 주석의 둘째 단락부터는 text 안 줄바꿈
    - 표 → table(칸 글만, TABLE_SKIPPED), 그림 → image(IMAGE_SKIPPED)
    - 글상자·테두리·음영 문단(extract 의 box) → box(children). 안의 글·각주·글상자도 같은 규칙으로 (7장, 12-29).
      상자 안 상자는 ir.BOX_DEPTH 단계까지, 더 깊으면 안쪽 상자의 내용을 그 상자에 그대로 둔다
    - use_doc_pages: extract의 쪽 항목(문단 단위)을 page 노드로. 인쇄 PDF 대조(4-2)를 할 때는 끈다
    - html_entities: 글의 HTML 엔티티(`&amp;` 등)를 푼다. DOCX 기본은 끔(원문 글자일 수 있음, 12-17 I2)
    - 정리하고 나서 빈 글(빈칸·보이지 않는 글자뿐)인 문단·각주·미주는 넣지 않는다(12-17 I3)
    - 제목 단계 번호의 빈칸을 없앤다(12-29 W44): 가장 높은 단계는 원고 값 그대로 두고 그 아래를 하나씩 채운다 —
      「제목 1·3」 → 1·2, 「제목 2·4」 → 2·3. 손으로 만든 IR의 단계는 엔진이 그대로 쓴다
    """
    b = _IrBuilder(info, use_doc_pages, html_entities)
    for kind, payload, level in src.get("items", []):
        b.add(kind, payload, level)
    for node in _walk(b.body):                # 목록마다 가장 얕은 단계를 1로 (Word 둘째 단계부터 쓴 목록은 한 단계)
        if node["type"] == "list":
            top = min(it["level"] for it in node["items"])
            for it in node["items"]:
                it["level"] -= top - 1
    start = str(b.first_page if b.first_page and b.first_page > 0 else 1)
    body = b.body
    body.insert(0, {"type": "page", "n": start})
    heads = [n for n in body if n["type"] == "heading" and n["level"] == 1]
    title = (info.title if info and info.title else None) or (heads[0]["text"] if heads else None)
    _close_heading_levels(body)               # 서명 줄(title)은 원고의 개요 수준 1로 고른 뒤에 (바뀌지 않게)
    out = {"meta": {"language": "en", "title": title, "running_head": None}, "body": body}
    alerts = _math_alerts(src.get("notes"))
    if alerts:
        out["alerts"] = alerts
    return out


def _close_heading_levels(body: list[dict]) -> None:
    """원고에 쓰인 제목 단계 사이의 빈칸을 채운다 (12-29 W44). 「제목 1·3」 → 1·2(3이 cell-7로 건너뛰지 않고 cell-5),
    「제목 2·4」 → 2·3. 가장 높은 단계는 그대로 둔다: 「제목 2」만 쓴 원고를 가운데 제목으로 올릴지는 12-28 사용자 결정
    (셋 이하 문서는 그대로 — 지침 예시 조각과 구별 못 함)에 따라 바꾸지 않는다."""
    heads = [n for n in _walk(body) if n["type"] == "heading"]
    levels = sorted({n["level"] for n in heads})
    rank = {lv: levels[0] + k for k, lv in enumerate(levels)}
    for n in heads:
        n["level"] = rank[n["level"]]


def _walk(body: list[dict]):
    """body 노드를 상자 안까지 차례대로."""
    for node in body:
        yield node
        if node.get("type") == "box":
            yield from _walk(node.get("children", []))


class _IrBuilder:
    """build_ir의 작업 상태: 만들고 있는 body, 열린 목록, 첫 쪽 번호, DOCX 단락 서식 짝짓기 자리."""

    def __init__(self, info: DocxInfo | None, use_doc_pages: bool, html_entities: bool = False) -> None:
        """DOCX 단락 서식 목록과 page 노드를 넣을지, HTML 엔티티를 풀지를 받아 빈 body로 시작한다."""
        self.html_entities = html_entities
        self.tables = list(info.tables) if info else []
        self.use_doc_pages = use_doc_pages
        self.body: list[dict] = []
        self.open_list: dict | None = None
        self.first_page: int | None = None
        self.box_depth = 0                    # 지금 채우는 상자 단계 (0: 본문)

    def header_rows(self, first_cell: str) -> int | None:
        """첫 칸 글이 맞는 DOCX 표의 제목 행 수 (차례대로 짝짓기). 못 찾거나 표시가 없으면 None — 첫 행을 열 제목으로 보고
        알린다(12-24 사용자 결정, TABLE_REFORMATTED)."""
        key = norm_key(first_cell)[:24]
        for j, t in enumerate(self.tables):
            if t.key == key:
                del self.tables[:j + 1]
                return t.header or None
        return None

    def clean(self, s: str) -> str:
        """이 원고의 정리 방식으로 _clean."""
        return _clean(s, self.html_entities)

    def close_list(self) -> None:
        """열린 목록을 닫는다 (다음 목록 문단은 새 list 노드)."""
        self.open_list = None

    def add(self, kind: str, payload, level) -> None:
        """extract 항목 하나를 IR 노드로 바꿔 body에 더한다."""
        body = self.body
        if kind == "page":
            self.close_list()
            if self.first_page is None:
                self.first_page = int(payload) - 1
            if self.use_doc_pages:
                body.append({"type": "page", "n": str(payload)})
        elif kind == "text":
            self.add_text(payload, level)
        elif kind == "footnote":
            t, more = payload[0], payload[1]
            last = next((n for n in reversed(body) if n["type"] == "footnote"), None)
            if more and last is not None:
                if self.clean(t):                          # 빈 둘째 단락은 거름 (12-17 I3)
                    last["text"] += "\n" + self.clean(t)
            else:
                mark, text = _note_mark(t)
                if self.clean(text):
                    body.append({"type": "footnote", "mark": mark or "*", "text": self.clean(text)})
        elif kind == "endnote":
            self.close_list()
            if self.clean(payload[0]):
                body.append({"type": "para", "style": "indented", "text": self.clean(payload[0])})
        elif kind == "table":
            self.close_list()
            node = {"type": "table", "cells": _table_text(payload)}
            got = _grid_rows(payload)
            rows, spans = got if got else (None, None)
            cleaned = None if rows is None else [
                ["\n".join(x for x in (self.clean(p) for p in c.split("\n")) if x.strip()) for c in r] for r in rows]
            head = self.header_rows(rows[0][0]) if cleaned else None
            if spans is not None and head != 2:            # 상위 열 제목은 원고가 두 행을 열 제목으로 표시했을 때만 (12-29)
                cleaned = None
            if cleaned and any(c.strip() for r in cleaned[1:] for c in r):   # 본문 칸이 모두 빈 양식은 rows 없이
                node["rows"] = cleaned
                node["header_rows"] = head
                if spans is not None:
                    node["spans"] = spans
            body.append(node)
        elif kind == "image":
            body.append({"type": "image"})
        elif kind == "box":
            self.add_box(payload)

    def add_box(self, pieces) -> None:
        """extract 상자(글상자·테두리·음영 문단) → box 노드 (R07-001·014). 안의 조각(종류, 내용)은 본문과 같은 규칙으로.

        12-29 전에는 안의 글만 블록 단락으로 꺼내 상자선이 없었고, 상자 안 각주·글상자는 기록 없이 사라졌다.
        쪽 노드뿐이면 상자를 만들지 않고 쪽 노드만 둔다. ir.BOX_DEPTH 보다 깊은 상자는 내용을 지금 상자에 그대로 둔다.
        """
        self.close_list()
        if self.box_depth >= ir.BOX_DEPTH:
            for piece in pieces:
                self.add(piece[0], piece[1], None)
            self.close_list()
            return
        outer, self.body = self.body, []
        self.box_depth += 1
        try:
            for piece in pieces:
                self.add(piece[0], piece[1], None)
            self.close_list()
        finally:
            inner, self.body = self.body, outer
            self.box_depth -= 1
        if any(n["type"] != "page" for n in inner):
            outer.append({"type": "box", "children": inner})
        else:
            outer.extend(inner)

    def add_text(self, payload, level) -> None:
        """글 문단 → heading / list 항목 / break(context, R01-085·086) / para(indented·blocked, R01-079·080), 뒤에 글 속 그림."""
        body = self.body
        raw = payload[0]
        center = bool(payload[3]) if len(payload) > 3 else False
        pics = raw.count(INLINE_PIC)
        text = self.clean(raw)
        known = len(payload) > 7                                     # extract 가 목록·들여쓰기 칸을 냈는가 (docx, 12-28)
        listed = payload[6] if known else None                       # 목록 단계 (목록이 아니면 None)
        first = (payload[7] or 0) if known else None                 # 첫 줄 들여쓰기 twip (값이 없으면 0)
        if not text:
            return
        if level:
            self.close_list()
            body.append({"type": "heading", "level": int(level), "text": text})
        elif listed is not None:
            if self.open_list is None:
                self.open_list = {"type": "list", "items": []}
                body.append(self.open_list)
            self.open_list["items"].append({"text": text, "level": int(listed) + 1})
        elif center and _BREAK_LINE.match(text) and len(text) <= 20:
            self.close_list()
            body.append({"type": "break", "kind": "context", "symbol": text})
        else:
            self.close_list()
            indented = first > 0 if first is not None else True       # 모르면 들여쓴 단락 (전과 같음)
            body.append({"type": "para", "style": "indented" if indented else "blocked", "text": text})
        body.extend({"type": "image"} for _ in range(pics))


def doc_page_alert(data: dict, info: DocxInfo) -> dict | None:
    """인쇄 PDF 없이 DOCX만 받았을 때 원본 쪽 경계를 믿을 수 있는지 알리는 문서 전체 알림 하나 (12-28 W39).

    PDF가 없으면 원본 쪽 경계는 extract 가 Word 렌더 흔적(lastRenderedPageBreak)과 직접 넣은 쪽 나눔으로 문단 앞에 둔다.
    흔적은 Word 가 마지막 저장 때만 남기므로 다른 프로그램이 만든 DOCX 에는 없고, 저장 뒤 편집으로 낡는다.
    extract(ko 와 함께 씀)는 고치지 않고 엔진에서 알리기만 한다(사용자 결정 12-28) — 새 코드 없이 PAGE_COUNT_MISMATCH.
    ① 렌더 흔적이 없음 ② 원본 쪽 수가 Word 기록 쪽 수와 다름 ③ 그 밖에는 「흔적으로 정했으니 대조 필요」.
    한 쪽짜리 원고(쪽 나눔·흔적 없음에 Word 기록 1쪽, 기록이 없으면 글 1,500자 미만)는 알리지 않는다 — 지침 밖 판단:
    인쇄 한 쪽은 대략 2,000자 넘게 든다.
    """
    body = data.get("body", [])
    n = sum(1 for x in body if x.get("type") == "page")
    chars = sum(len(x.get("text", "")) + sum(len(i.get("text", "")) for i in x.get("items", [])) for x in body)
    if n <= 1 and not info.rendered_breaks and not info.explicit_breaks and (
            info.pages == 1 or (info.pages is None and chars < 1500)):
        return None
    if not info.rendered_breaks:
        found = (f"직접 넣은 쪽 나눔 {info.explicit_breaks}곳만 원본 쪽 경계로 둠" if info.explicit_breaks
                 else "쪽 경계를 하나도 찾지 못해 원본 쪽을 한 쪽으로 둠")
        why = (f"Word 렌더 흔적이 없어(다른 프로그램이 만든 DOCX 등) {found}"
               + (f", Word 기록 쪽 수 {info.pages}" if info.pages else ""))
    elif info.pages and info.pages != n:
        why = f"Word 렌더 흔적으로 정한 원본 쪽 {n}쪽이 Word 기록 쪽 수 {info.pages}쪽과 다름(저장 뒤 편집 등)"
    else:
        why = "원본 쪽 경계를 Word가 마지막 저장 때 남긴 흔적으로 정함(문단 가운데 쪽 바뀜은 문단 앞에 둠)"
    return {"code": "PAGE_COUNT_MISMATCH", "where": "문서 전체", "rules": ["R01-091", "R01-092"],
            "message": f"인쇄 PDF 없이 DOCX만 받음 — {why} — 인쇄 PDF를 함께 주거나 인쇄본과 대조 필요"}


def read_document(path: str | Path, *, use_doc_pages: bool = True,
                  html_entities: bool = False) -> tuple[dict, DocxInfo]:
    """DOCX 원고 → (IR dict, DOCX 정보). 머리말·꼬리말은 읽지 않는다(R01-013). html_entities는 build_ir과 같다."""
    path = Path(path)
    if path.suffix.lower() != ".docx":
        raise ValueError(f"1차는 DOCX 원고만 읽습니다: {path.name} (HWPX는 [확인 필요])")
    src = load_extract("docx").extract(str(path), images=False)
    info = read_docx_info(path)
    return build_ir(src, info, use_doc_pages=use_doc_pages, html_entities=html_entities), info

"""[층 4] 원고 → 영어 IR — extract 결과에서 제목·단락·목록·각주·표 검출, 그림은 image 노드. 할 일 4-1.

구조는 한글 저장소의 extract(점자와 무관한 추출 결과 {meta, items, notes})로 읽고, 이 모듈이 영어 IR로 조립한다
(2차 기획서 2.1·2.2). extract는 태그 고정 설치(0-4) 전까지 **로컬 사본을 경로로** 불러 쓴다(12-15 결정):
환경 변수 또는 `.env`의 EN_BF_EXTRACT_PATH, 없으면 작업 공간의 한글 엔진 사본(docs/reference, 읽기만 함).

extract가 주지 않는 것 두 가지는 DOCX XML에서 직접 읽는다.
- 단락 첫 줄 들여쓰기 → para.style (R01-079·080: 인쇄본대로 3-1 / 1-1)
- 목록 문단 여부(numPr) → list 노드, 목록 단계(ilvl) → 항목 level (R08-009, 12-24)
원본 쪽 경계는 여기서 정하지 않는다. extract의 쪽 항목(Word 렌더 흔적, 문단 단위)은 인쇄 PDF가 없을 때만 쓴다(4-2, 2차 4.7).
"""
from __future__ import annotations

import importlib
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..model import ir
from ..translate.translators import load_env

EXTRACT_ENV = "EN_BF_EXTRACT_PATH"
# 작업 공간의 한글 엔진 사본 (저장소 밖, 읽기 전용). 이식 때 태그 설치로 바꾼다(0-4)
_DEFAULT_EXTRACT = (Path(__file__).resolve().parents[4] / "docs" / "reference" / "한글 점자 서식 엔진"
                    / "braille_formats-main - 한글 점자 도서 제작 지침 엔진" / "braille_formats-main" / "extract")

NOTE_REF = "⁎"       # extract parsing.NOTE_REF — 본문·주석 첫머리의 주석 표시 표지
INLINE_PIC = "﷒"     # extract parsing.INLINE_PIC — 글 사이 그림
_LINE_MARKS = "  "
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# 문맥 전환 기호만 있는 줄 (R01-085·086): 글자·숫자 없이 기호와 빈칸만
_BREAK_LINE = re.compile(r"^[^\w\s]+(?:\s+[^\w\s]+)*$")


class ExtractUnavailable(RuntimeError):
    """extract 패키지를 찾지 못함."""


def load_extract(name: str = "docx"):
    """extract 형식 모듈을 불러온다. 설치본이 있으면 그것, 없으면 경로(환경 변수·작업 공간 사본)에서."""
    mod = f"braille_formats_extract.{name}"
    try:
        return importlib.import_module(mod)
    except ImportError:
        pass
    load_env(names=(EXTRACT_ENV,))            # UEB_BRAILLE_PATH처럼 .env에서도 (이식 전, 12-21)
    path = Path(os.environ.get(EXTRACT_ENV) or _DEFAULT_EXTRACT)
    if not (path / "braille_formats_extract").is_dir():
        raise ExtractUnavailable(f"extract를 찾지 못했습니다: {path} (환경 변수 {EXTRACT_ENV})")
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True            # 읽기 전용 사본에 __pycache__를 만들지 않음
    sys.path.insert(0, str(path))
    try:
        return importlib.import_module(mod)
    finally:
        sys.path.remove(str(path))
        sys.dont_write_bytecode = keep


# ---- DOCX에서 직접 읽는 단락 정보 -----------------------------------------------------------------
@dataclass
class ParaInfo:
    """DOCX 단락 하나의 서식: 대조용 글(앞 24자), 첫 줄 들여쓰기 여부, 목록 문단 여부, 목록 단계."""
    key: str                 # 글자·숫자만 소문자로 (extract 글과 짝 맞추기)
    indented: bool
    listed: bool
    level: int = 0           # 목록 단계 w:ilvl (0부터). 목록이 아니면 0 (12-24)


@dataclass
class TableInfo:
    """DOCX 표 하나: 대조용 첫 칸 글, 「제목 행 반복」(w:tblHeader) 표시가 붙은 앞 행 수 (12-24 표)."""
    key: str
    header: int


@dataclass
class DocxInfo:
    """DOCX에서 직접 읽은 정보: 단락 서식 목록, 표 제목 행, Word가 기록한 쪽 수, 문서 제목."""
    paras: list[ParaInfo] = field(default_factory=list)
    tables: list[TableInfo] = field(default_factory=list)
    pages: int | None = None          # docProps/app.xml <Pages> (Word 마지막 저장 때 쪽 수)
    rendered_breaks: int = 0          # 본문의 <w:lastRenderedPageBreak> 수 (Word 가 마지막 저장 때 끊은 자리)
    explicit_breaks: int = 0          # 본문의 <w:br w:type="page"> 수 (직접 넣은 쪽 나눔)
    title: str | None = None          # docProps/core.xml dc:title


def norm_key(s: str) -> str:
    """대조용 글: NFKC 뒤 글자·숫자만 소문자로."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", s).lower() if ch.isalnum())


def _ilvl(num) -> int | None:
    """numPr 요소의 목록 단계 w:ilvl 값. 없거나 숫자가 아니면 None."""
    il = num.find(_W + "ilvl") if num is not None else None
    try:
        return int(il.get(_W + "val")) if il is not None else None
    except (TypeError, ValueError):
        return None


# extract 글 앞에 붙는 Word 자동 번호: 1. · 2) · 1.1.2 · (a) · (iv) · a) · ii. · 5 (1) · (b)(ii) (12-24, 실제 문서 41개에서 모은 꼴)
_NUM_TOKEN = r"(?:\d+(?:\.\d+)*[.)]?|[A-Za-z]{1,4}[.)]|\((?:\d+|[A-Za-z]{1,4})\))"
_LIST_NUMBER = re.compile(rf"^\s*{_NUM_TOKEN}(?:\s*{_NUM_TOKEN})?\s+")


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


def _simple_rows(payload: Any) -> list[list[str]] | None:
    """extract 표가 단순 표(병합 칸·표 속 표·그림 없음, 2행 2열 이상, 행마다 칸 수 같음)이면 칸 글 행들, 아니면 None (12-24)."""
    if not isinstance(payload, dict):
        return None
    rows = payload.get("rows")
    if not isinstance(rows, list) or len(rows) < 2 or payload.get("subs") or payload.get("pics"):
        return None
    if not all(isinstance(r, list) and all(isinstance(c, str) for c in r) for r in rows):
        return None
    if len({len(r) for r in rows}) != 1 or len(rows[0]) < 2:
        return None
    if any(s != 1 for r in payload.get("spans") or [] for s in r) or any(v for r in payload.get("vcont") or [] for v in r):
        return None
    return rows


def _twips(el, name: str) -> int:
    """XML 요소의 twip(1/20pt) 속성 값. 없거나 숫자가 아니면 0."""
    v = el.get(_W + name) if el is not None else None
    try:
        return int(v) if v is not None else 0
    except ValueError:
        return 0


def read_docx_info(path: str | Path) -> DocxInfo:
    """본문 문단(표 밖)의 첫 줄 들여쓰기·목록 여부, 쪽 수, 제목 속성."""
    info = DocxInfo()
    with zipfile.ZipFile(path) as z:
        styles: dict[str, tuple[int | None, bool, str | None]] = {}
        style_ilvl: dict[str, int] = {}
        try:
            for st in ET.parse(z.open("word/styles.xml")).getroot().iter(_W + "style"):
                ppr = st.find(_W + "pPr")
                ind = ppr.find(_W + "ind") if ppr is not None else None
                first = None if ind is None else _twips(ind, "firstLine") - _twips(ind, "hanging")
                listed = ppr is not None and ppr.find(_W + "numPr") is not None
                il = _ilvl(ppr.find(_W + "numPr")) if listed else None
                if il is not None:
                    style_ilvl[st.get(_W + "styleId")] = il
                based = st.find(_W + "basedOn")
                styles[st.get(_W + "styleId")] = (first, listed, based.get(_W + "val") if based is not None else None)
        except KeyError:
            pass

        def style_val(sid, i):
            """스타일 상속(basedOn)을 따라 올라가며 i번째 값(들여쓰기·목록)을 찾는다. 순환은 멈춘다."""
            seen = set()
            while sid and sid not in seen and sid in styles:
                seen.add(sid)
                v = styles[sid][i]
                if v not in (None, False):
                    return v
                sid = styles[sid][2]
            return None

        def style_level(sid):
            """스타일 상속을 따라 올라가며 목록 단계(ilvl)를 찾는다. 없으면 0."""
            seen = set()
            while sid and sid not in seen and sid in styles:
                seen.add(sid)
                if sid in style_ilvl:
                    return style_ilvl[sid]
                sid = styles[sid][2]
            return 0

        body = ET.parse(z.open("word/document.xml")).getroot().find(_W + "body")
        for p in (body if body is not None else []):
            if p.tag == _W + "tbl":
                info.tables.append(_table_info(p))
                continue
            if p.tag != _W + "p":
                continue
            text = "".join(t.text or "" for t in p.iter(_W + "t"))
            if not text.strip():
                continue
            ppr = p.find(_W + "pPr")
            sid = None
            if ppr is not None and ppr.find(_W + "pStyle") is not None:
                sid = ppr.find(_W + "pStyle").get(_W + "val")
            ind = ppr.find(_W + "ind") if ppr is not None else None
            if ind is not None and (ind.get(_W + "firstLine") is not None or ind.get(_W + "hanging") is not None):
                first = _twips(ind, "firstLine") - _twips(ind, "hanging")
            else:
                first = style_val(sid, 0) or 0
            num = ppr.find(_W + "numPr") if ppr is not None else None
            listed = num is not None or bool(style_val(sid, 1))
            level = 0
            if listed:
                il = _ilvl(num)
                level = il if il is not None else style_level(sid)
            info.paras.append(ParaInfo(norm_key(text), first > 0, listed, level))
        body = z.read("word/document.xml")
        info.rendered_breaks = body.count(b"lastRenderedPageBreak")
        info.explicit_breaks = len(re.findall(rb'<w:br\b[^>]*w:type="page"', body))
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
    - 표 → table(칸 글만, TABLE_SKIPPED), 그림 → image(IMAGE_SKIPPED), 글상자 → 안의 글을 단락으로
    - use_doc_pages: extract의 쪽 항목(문단 단위)을 page 노드로. 인쇄 PDF 대조(4-2)를 할 때는 끈다
    - html_entities: 글의 HTML 엔티티(`&amp;` 등)를 푼다. DOCX 기본은 끔(원문 글자일 수 있음, 12-17 I2)
    - 정리하고 나서 빈 글(빈칸·보이지 않는 글자뿐)인 문단·각주·미주는 넣지 않는다(12-17 I3)
    """
    b = _IrBuilder(info, use_doc_pages, html_entities)
    for kind, payload, level in src.get("items", []):
        b.add(kind, payload, level)
    for node in b.body:                       # 목록마다 가장 얕은 단계를 1로 (Word 둘째 단계부터 쓴 목록은 한 단계)
        if node["type"] == "list":
            top = min(it["level"] for it in node["items"])
            for it in node["items"]:
                it["level"] -= top - 1
    start = str(b.first_page if b.first_page and b.first_page > 0 else 1)
    body = b.body
    body.insert(0, {"type": "page", "n": start})
    heads = [n for n in body if n["type"] == "heading" and n["level"] == 1]
    title = (info.title if info and info.title else None) or (heads[0]["text"] if heads else None)
    out = {"meta": {"language": "en", "title": title, "running_head": None}, "body": body}
    alerts = _math_alerts(src.get("notes"))
    if alerts:
        out["alerts"] = alerts
    return out


class _IrBuilder:
    """build_ir의 작업 상태: 만들고 있는 body, 열린 목록, 첫 쪽 번호, DOCX 단락 서식 짝짓기 자리."""

    def __init__(self, info: DocxInfo | None, use_doc_pages: bool, html_entities: bool = False) -> None:
        """DOCX 단락 서식 목록과 page 노드를 넣을지, HTML 엔티티를 풀지를 받아 빈 body로 시작한다."""
        self.html_entities = html_entities
        self.paras = list(info.paras) if info else []
        self.tables = list(info.tables) if info else []
        self.pi = 0
        self.use_doc_pages = use_doc_pages
        self.body: list[dict] = []
        self.open_list: dict | None = None
        self.first_page: int | None = None

    def para_info(self, text: str) -> ParaInfo | None:
        """extract 글에 맞는 DOCX 단락 서식을 앞으로 6개 안에서 찾는다 (차례대로 짝짓기).

        그대로 짝이 없으면 앞머리 자동 번호(`1.`·`(a)`·`1.1.2`)를 뗀 글로 다시 찾는다. extract 글에는 Word 자동 번호가
        붙고 DOCX 원문 글에는 없어, 번호 목록이 짝을 못 찾고 짝짓기 자리가 멈췄음(12-24). 점역할 글은 그대로 둔다.
        """
        found = self._match(norm_key(text)[:24])
        if found is None:
            m = _LIST_NUMBER.match(text)
            if m and norm_key(text[m.end():]):
                found = self._match(norm_key(text[m.end():])[:24])
        return found

    def _match(self, key: str) -> ParaInfo | None:
        """대조용 글 key로 짝짓기 자리부터 앞으로 6개 안에서 DOCX 단락을 찾고, 찾으면 자리를 그 뒤로 옮긴다."""
        for j in range(self.pi, min(self.pi + 6, len(self.paras))):
            if self.paras[j].key.startswith(key) or key.startswith(self.paras[j].key[:24]):
                self.pi = j + 1
                return self.paras[j]
        return None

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
            rows = _simple_rows(payload)
            cleaned = None if rows is None else [
                ["\n".join(x for x in (self.clean(p) for p in c.split("\n")) if x.strip()) for c in r] for r in rows]
            if cleaned and any(c.strip() for r in cleaned[1:] for c in r):   # 본문 칸이 모두 빈 양식은 rows 없이
                node["rows"] = cleaned
                node["header_rows"] = self.header_rows(rows[0][0])
            body.append(node)
        elif kind == "image":
            body.append({"type": "image"})
        elif kind == "box":
            self.close_list()
            for k, v in payload:
                if k == "text" and self.clean(v[0]):
                    body.append({"type": "para", "style": "blocked", "text": self.clean(v[0])})

    def add_text(self, payload, level) -> None:
        """글 문단 → heading / list 항목 / break(context, R01-085·086) / para(indented·blocked, R01-079·080), 뒤에 글 속 그림."""
        body = self.body
        raw = payload[0]
        center = bool(payload[3]) if len(payload) > 3 else False
        pics = raw.count(INLINE_PIC)
        text = self.clean(raw)
        fmt = self.para_info(raw)
        if not text:
            return
        if level:
            self.close_list()
            body.append({"type": "heading", "level": int(level), "text": text})
        elif fmt is not None and fmt.listed:
            if self.open_list is None:
                self.open_list = {"type": "list", "items": []}
                body.append(self.open_list)
            self.open_list["items"].append({"text": text, "level": fmt.level + 1})
        elif center and _BREAK_LINE.match(text) and len(text) <= 20:
            self.close_list()
            body.append({"type": "break", "kind": "context", "symbol": text})
        else:
            self.close_list()
            indented = fmt.indented if fmt is not None else True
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

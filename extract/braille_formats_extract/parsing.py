"""파서 공용 도구. HWPX·HWP·DOCX·PDF 파서가 함께 쓴다(ko 쪽도 일부 가져다 씀).

XML 로컬명, 표 격자 정리, 그림 MIME, 주석 표시 표지, 파일 형식·제목,
추출 글의 제어 문자·보이지 않는 서식 문자 거르기(plain_result — 모든 파서의 extract() 를 감싼다).

추출 결과 — 파서마다 extract(path) 가 내는 점자와 무관한 dict:
  meta   {"title": 파일 이름, …형식별(pdf: source·table_hints)}
  items  (종류, 내용, 개요 수준) 목록. 종류: text·table·image·box·page·footnote·endnote
         text 내용은 TextItem
         page 내용은 쪽 번호, 범위 (첫 쪽, 끝 쪽), 또는 쪽 전체에 걸친 표의 {"n": (첫 쪽, 끝 쪽), "across": True}
  notes  파서가 스스로 한 변환·삭제 집계 (tally)
  raw  hwp 만 — 원본 구조 태그 수 (변환한 .hwpx 에서 센다)
IR 조립(body.build_body)은 점자 쪽 ko_braille_formats.document.parse 가 한다 (ko/docs/parser_boundary.md).
"""
import functools
import re
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

from .common import tally
from .glyphs import depua

# 주석 표시 표지 — 파서가 원본 각주·미주 표시 자리(본문·주석 첫머리)에 넣는다. 뒤에 원본 번호가
# 이어진다(⁎1)). 점자 쪽(ir·translate·layout)은 이 표지를 읽어 별표로 적는다.
NOTE_REF = "⁎"  # U+204E

def sup_star(text: str) -> str:
    """위 첨자로 적은 별표만 든 글 조각(「인*으로」의 *)은 원본이 주석 표시로 적은 자리다 — 별표 앞에 주석 표시 표지
    NOTE_REF 를 넣는다 (「⁎*」). 별표 말고 다른 글이 든 위 첨자는 그대로 둔다."""
    core = text.strip()
    if not core or core.strip("*＊"):
        return text
    a = text.index(core)
    return text[:a] + NOTE_REF + text[a:]


# 글 사이 그림 표지 — 글자처럼 놓인 글줄 크기 그림(밑줄·네모 같은 표시 기호를 그림으로 넣은 것)이 앞뒤 글 사이에 있으면
# 문단을 끊지 않고 그 자리에 둔다. 점자 쪽은 시각 자료 유형만 주표로 적는다 (3장 2절 1. 5), 3장 3절 2. 3) (2)).
# 글 사이 표지는 장식 판정을 받지 않는다 — 문장 안 그림을 버리면 글이 빠진다 (3장 2절 1. 1))
INLINE_PIC = "\ufdd2"  # 비문자 U+FDD2

# 칸 안 줄 경계(\n) 바로 뒤에 붙는 줄 배치 표지 (linefill). 문단 나눈 자리에서 앞 문단 끝 줄이 줄 너비를 채우기 전에
# 나눴으면 SHORT_BREAK(작성자가 일부러 나눔), 끝 줄이 차 있었으면 FULL_BREAK(줄 너비 탓일 수 있음). 표지 없는 \n 은 모름이다.
# 둘 다 빈칸 문자라 strip·split 하면 사라진다 — 표지를 모르는 쪽은 예전처럼 \n 만 본다
SHORT_BREAK = "\u2029"  # PARAGRAPH SEPARATOR
FULL_BREAK = "\u2028"   # LINE SEPARATOR

# 제어 문자(C0·DEL·C1, 탭·줄바꿈·CR 제외) — 글자가 아니라 원본 조판·글꼴 부호화가 남긴 것이다. PDF 에서는 대응표 없는
# 글꼴 부호(빈칸 폭 글리프, 대응 없는 기호)나 조판 프로그램의 들여쓰기·탭 제어로 나온다. 낱말 경계 자리에 있어
# 지우면 낱말이 붙을 수 있으므로 빈칸으로 본다. 맞닿은 빈칸과 합쳐 한 칸으로 하고, 글 처음·끝과 줄바꿈·탭 옆이면 지운다
_CTRL = "\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f"
_CTRL_RUN = re.compile(f"[ {_CTRL}]*[{_CTRL}][ {_CTRL}]*")
# 보이지 않는 서식 문자 — 모양도 폭도 없다: 폭 없는 공백 U+200B, 단어 결합자 U+2060, BOM U+FEFF. 지운다.
# ZWJ·ZWNJ(U+200D·U+200C)는 글자 결합 모양을 정하므로 둔다
_INVISIBLE = re.compile("[\u200b\u2060\ufeff]")
# 소프트 하이픈 U+00AD — 그리는 쪽에 따라 뜻이 다르다. 한컴(HWP·HWPX)은 글꼴의 붙임표 글리프로 그리고 글머리표로도 쓰인다.
# PDF 글은 그려진 글리프이고 한컴이 낸 PDF 에도 폭 있는 붙임표로 남는다. Word 는 줄 끝에서만 보이는 선택 하이픈이다
SHY = "\u00ad"

# 글 속 강조 표지 — 파서가 밑줄·색으로 강조한 글 앞뒤에 넣는다(한글 점자 제56항·[붙임]). 점자 쪽 본문 조립이 문단 글의
# 강조 구간(IR emphasis)으로 바꾸고 표지는 지운다 — IR 에는 싣지 않는다. 강조 종류마다 여는 표지·닫는 표지
EMPHASIS_KINDS = ("underline", "color")
EMPHASIS_OPEN = {"underline": "\ufdd3", "color": "\ufdd5"}
EMPHASIS_CLOSE = {"underline": "\ufdd4", "color": "\ufdd6"}
EMPHASIS_MARKS = "".join(EMPHASIS_OPEN.values()) + "".join(EMPHASIS_CLOSE.values())
_EMPHASIS_RE = re.compile(f"[{EMPHASIS_MARKS}]")
# 지침 밖 판단: 주소·전자우편만 든 강조는 문서 편집기가 링크에 입히는 꼴이라 강조로 보지 않는다 — 제56항은 링크 꼴을
# 정하지 않는다
_LINK = re.compile(r"(?:https?://|www\.)\S+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.I)
_LINK_EDGE = "()[]{}<>〈〉「」『』\"'.,;:·"


def emphasis_wrap(text: str, kinds) -> str:
    """글 조각을 강조 표지로 감싼다. 앞뒤 빈칸은 표지 밖에 둔다 — 문단 끝 빈칸 정리가 그대로 맞다. 빈칸뿐이면 그대로."""
    core = text.strip()
    if not core or not kinds:
        return text
    a = len(text) - len(text.lstrip())
    kinds = [k for k in EMPHASIS_KINDS if k in kinds]
    return (text[:a] + "".join(EMPHASIS_OPEN[k] for k in kinds) + core
            + "".join(EMPHASIS_CLOSE[k] for k in reversed(kinds)) + text[a + len(core):])


def _rgb(color):
    """「#RRGGBB」·「RRGGBB」 → (r, g, b). 자동·없음은 None."""
    s = (color or "").strip().lstrip("#").lower()
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4)) if re.fullmatch(r"[0-9a-f]{6}", s) else None


# 지침 밖 판단: 본문 색과 채널마다 이만큼 이내로 다른 색은 본문 색과 같다고 본다 — 눈으로 갈리지 않는 차이
_SAME_COLOR = 48
# 지침 밖 판단: 흰 글자처럼 아주 밝은 글자는 칠한 바탕 위 대비 꾸밈이다 — 제56항 [다만]의 시각적 장식
_LIGHT = 0.8


def emphasis_kinds(styles: dict, counts) -> dict:
    """글자 모양 id → 강조 종류(tuple). styles: id → (밑줄인가, 글자 색 또는 None). counts: id → 글자 수.

    밑줄은 글 아래 밑줄만 본다(윗줄·취소선은 아니다). 색은 본문 색(글자 수가 가장 많은 색, 자동은 검정)과 다른 색만
    본다(본문 색과 같으면 강조가 아니다). 지침 밖 판단: 아주 밝은 색(_LIGHT)과 거의 같은 색(_SAME_COLOR)은 강조로
    보지 않는다."""
    black = (0, 0, 0)
    weight = Counter()
    for k, (_, color) in styles.items():
        weight[_rgb(color) or black] += counts.get(k, 0)
    body = weight.most_common(1)[0][0] if weight else black
    out = {}
    for k, (under, color) in styles.items():
        c = _rgb(color) or black
        light = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255 >= _LIGHT
        colored = max(abs(x - y) for x, y in zip(c, body)) > _SAME_COLOR and not light
        kinds = (("underline",) if under else ()) + (("color",) if colored else ())
        if kinds:
            out[k] = kinds
    return out


def take_emphasis(s: str):
    """강조 표지가 든 글 → (표지를 지운 글, [[시작, 끝, 종류], ...]). 구간은 글 자리 [시작, 끝).

    같은 종류 구간 사이가 빈칸과 글 사이 그림 표지(INLINE_PIC)뿐이면 한 구간으로 잇는다(글자 모양이 낱말마다 나뉜 강조, 강조
    글 속 글자처럼 놓인 그림). 구간 앞뒤 빈칸은 뺀다. 주소·전자우편과 그 둘레 괄호·문장 부호만 든 구간은 링크 꼴이라 빼고 —
    강조 구간 안에 든 링크는 그 구간과 함께 남는다 — 문장 부호·기호만 든 구간도 뺀다(_worded)."""
    if not _EMPHASIS_RE.search(s):
        return s, []
    out, opened, spans = [], {}, []
    for ch in s:
        kind = next((k for k in EMPHASIS_KINDS if ch in (EMPHASIS_OPEN[k], EMPHASIS_CLOSE[k])), None)
        if kind is None:
            out.append(ch)
        elif ch == EMPHASIS_OPEN[kind]:
            opened.setdefault(kind, len(out))
        elif kind in opened:
            spans.append([opened.pop(kind), len(out), kind])
    text = "".join(out)
    spans += [[a, len(text), k] for k, a in opened.items()]
    merged = []
    for a, b, k in sorted(spans, key=lambda x: (EMPHASIS_KINDS.index(x[2]), x[0])):
        a += len(text[a:b]) - len(text[a:b].lstrip())
        b -= len(text[a:b]) - len(text[a:b].rstrip())
        if a >= b:
            continue
        if merged and merged[-1][2] == k and not text[merged[-1][1]:a].replace(INLINE_PIC, "").strip():
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b, k])
    keep = [x for x in merged if not _LINK.fullmatch(text[x[0]:x[1]].strip(_LINK_EDGE)) and _worded(text[x[0]:x[1]])]
    return text, sorted(keep)


def _worded(s: str) -> bool:
    """글자나 숫자가 든 구간인가. 지침 밖 판단: 문장 부호·기호만 든 강조(글머리 「❏」, 따옴표 「‘」, 괄호)는 제56항
    [다만]의 시각적 장식으로 보아 글자체표를 적지 않는다 — 묶을 낱말 없이 기호만 꾸민 것이다."""
    return any(unicodedata.category(c)[0] in "LN" for c in s)


def drop_emphasis(v):
    """글(문자열·목록·튜플·사전 안 글까지)에서 강조 표지를 지운다 — 강조 구간을 싣지 않는 자리(표 칸·주석 등)."""
    if isinstance(v, str):
        return _EMPHASIS_RE.sub("", v) if _EMPHASIS_RE.search(v) else v
    if isinstance(v, list):
        return [drop_emphasis(x) for x in v]
    if isinstance(v, tuple):
        return tuple(drop_emphasis(x) for x in v)
    if isinstance(v, dict):
        return {k: drop_emphasis(x) for k, x in v.items()}
    return v


def plain_text(s: str, notes=None, shy: str = "-") -> str:
    """추출 글의 제어 문자 → 빈칸, 보이지 않는 서식 문자 → 삭제, 소프트 하이픈 → shy (_CTRL_RUN·_INVISIBLE·SHY)."""
    s, n = _INVISIBLE.subn("", s)
    if n:
        tally(notes, "보이지 않는 서식 문자 삭제", n)
    n = s.count(SHY)
    if n:
        tally(notes, f"소프트 하이픈 → 「{shy}」" if shy else "소프트 하이픈 삭제", n)
        s = s.replace(SHY, shy)
    n = len(re.findall(f"[{_CTRL}]", s))
    if n:
        tally(notes, "제어 문자 → 빈칸", n)
        s = _CTRL_RUN.sub(lambda m: "" if m.start() == 0 or m.end() == len(s) or s[m.start() - 1].isspace()
                          or s[m.end()].isspace() else " ", s)
    return s


def _slot(i, default=None):
    return property(lambda self: self[i] if len(self) > i else default)


class TextItem(tuple):
    """추출 결과 text 내용 (글, 크기[, 굵게[, 가운데[, 제목 추정[, 앞 경계 줄 배치 표지]]]]).
    text: 글, size: 글자 크기, bold: 굵게, center: 가운데 정렬, guess: 제목 추정(레이아웃 인식이 제목으로 본 칸),
    break_mark: 앞 경계 줄 배치 표지 — 본문 문단을 나눈 자리에서 앞 문단 끝 줄이 줄 너비를 채웠으면 FULL_BREAK,
    일찍 나눴으면 SHORT_BREAK, 모르면 "" (hwp·hwpx, linefill).
    list_level: 목록 단계(0~8) — 목록 문단이 아니면 None, first_indent: 본문 첫 줄 들여쓰기 twip(firstLine − hanging,
    문단에 없으면 스타일 값) — 모르면 None (docx).
    뒤 칸은 그 칸을 아는 파서만 낸다. 파서가 낸 칸 수를 그대로 지키는 튜플이라 인덱스·len·같음 비교·JSON 은 튜플과
    같다. 자르기·더하기 결과는 맨 튜플이다. 이름으로 읽으면 없는 칸은 기본값이다."""
    __slots__ = ()
    text = _slot(0)
    size = _slot(1)
    bold = _slot(2, False)
    center = _slot(3, False)
    guess = _slot(4, False)
    break_mark = _slot(5, "")
    list_level = _slot(6)
    first_indent = _slot(7)


def plain_result(shy: str = "-", pua: bool = True):
    """파서 extract() 감싸개 — 추출 결과의 글(items·meta)을 모두 plain_text 로 거른다. 표 src_xml 은 원본 발췌라 둔다.
    글 조각 내용 튜플은 TextItem 으로 바꾼다.
    shy: 그 형식에서 소프트 하이픈이 뜻하는 글 (SHY).
    pua: 글꼴을 모르는 채로 기호 글꼴 코드를 푼다(depua). 글자마다 글꼴을 보고 이미 푼 파서는 False —
    정체 모르는 기호 글꼴 코드를 Wingdings 로 다시 풀지 않게."""
    def walk(v, notes):
        if isinstance(v, str):
            v = plain_text(v, notes, shy)
            return depua(v, notes) if pua else v
        if isinstance(v, list):
            return [y for x, y in ((x, walk(x, notes)) for x in v) if not (_text(y) == "" and _text(x))]
        if isinstance(v, tuple):
            v = tuple(walk(x, notes) for x in v)
            return v[:1] + (TextItem(v[1]),) + v[2:] if _text(v) is not None and isinstance(v[1], tuple) else v
        if isinstance(v, dict):
            return {k: x if k == "src_xml" else walk(x, notes) for k, x in v.items()}
        return v

    def _text(item):
        """글 조각 ("text", 글 또는 (글, …)) 의 글. 글 조각이 아니면 None.
        거른 뒤 빈 글이 된 조각(제어·서식 문자만 있던 글)은 뺀다 — 파서는 빈 글 조각을 내지 않는다."""
        if isinstance(item, tuple) and len(item) > 1 and item[0] == "text":
            return item[1][0] if isinstance(item[1], tuple) else item[1]
        return None

    def deco(extract):
        @functools.wraps(extract)
        def wrapper(*a, **kw):
            src = extract(*a, **kw)
            notes = src.setdefault("notes", {})
            src["meta"] = walk(src["meta"], notes)
            src["items"] = walk(src["items"], notes)
            return src
        return wrapper
    return deco


# 지침 밖 판단: 표시 기호로 볼 그림 높이 — 둘레 글자 크기의 배수. 넘으면 글줄을 차지하는 그림(그림 선택지 등)이라 문단을
# 나눈다. 글 사이 그림의 크기를 정한 조문은 없다
GLYPH_MAX = 2.0


def glyph_pic(info, pt) -> bool:
    """글자처럼 놓인 그림이 글줄 안 표시 기호 크기인가 (높이 ≤ 글자 크기 × GLYPH_MAX). 높이를 모르면 아니다."""
    h = (info or {}).get("h")
    return bool(h) and h <= GLYPH_MAX * (pt or 10.0)


def settle_pics(txt: str, pics: list):
    """INLINE_PIC 표지가 든 문단 글 → (앞 그림들, 글, 뒤 그림들). 글 사이 표지만 남기고 문단 첫머리·끝의 표지는 그림
    조각으로 돌린다 — 문장을 끊지 않는 자리라 그림(장식 판정 포함)으로 둔다. pics: 글 안 표지 차례대로의 그림 정보."""
    if not pics:
        return [], txt, []
    t = txt.strip()
    k = len(t) - len(t.lstrip(INLINE_PIC + " "))
    head = t[:k].count(INLINE_PIC)
    rest = t[k:]
    m = len(rest) - len(rest.rstrip(INLINE_PIC + " "))
    tail = rest[len(rest) - m:].count(INLINE_PIC) if m else 0
    body = rest[:len(rest) - m].strip() if m else rest
    return pics[:head], body, pics[len(pics) - tail:] if tail else []


class Frames:
    """테두리·음영 문단을 글상자 항목으로 모은다 (1장 2절 5 「테두리 있는 글상자와 색·음영 상자 모두 글상자 형식」).
    이어진 테두리 문단은 한 상자다. 그 문단에 딸린 것(각주, 문단에 앉은 표·그림)은 상자 안에 든다. 테두리 없는 문단과
    문단 밖 블록(본문 직속 표)은 상자를 닫는다."""

    def __init__(self, items: list):
        self.items, self.open = items, None

    def para(self, pieces):
        """테두리 문단의 조각 [(종류, 내용)] — 열린 상자에 잇거나 새 상자를 연다."""
        if self.open is None:
            self.open = []
            self.items.append(("box", self.open, None))
        self.open.extend(pieces)

    def attach(self, pieces):
        """앞 문단에 딸린 조각 — 상자가 열려 있으면 그 안, 아니면 본문 항목."""
        if self.open is not None:
            self.open.extend(pieces)
        else:
            self.items.extend((k, v, None) for k, v in pieces)

    def close(self):
        """테두리 없는 문단·문단 밖 블록 앞에서 상자를 닫는다. 빈 상자는 남기지 않는다."""
        if self.open is not None and not self.open:
            self.items.pop()
        self.open = None


# 제목 후보 글 길이 한도 — 이보다 길면 크기와 무관하게 본문. 문서 구조 층(paragraphs)의 제목 판정과
# HWP 파서의 꾸밈 이름표 판정이 함께 쓴다.
HEAD_MAX_LEN = 60

# 그림 바이트의 MIME — hwpx(BinData)·hwp(bindata)·docx 의 extract()가 공유
MIMES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
          "gif": "image/gif", "bmp": "image/bmp", "webp": "image/webp", "tiff": "image/tiff"}


local_name = lambda e: e.tag.rpartition("}")[2]


def child(el, name):
    """로컬명이 name 인 첫 직속 자식. 없으면 None."""
    return next((c for c in el if local_name(c) == name), None)


def attr(el, name, default=None):
    """네임스페이스 무시 속성 조회 — ElementTree 가 '{ns}val' 로 주므로 로컬명으로 찾는다."""
    for k, v in el.attrib.items():
        if k.rpartition("}")[2] == name:
            return v
    return default


def table_skeleton(el, row_tags=("tr",), cell_tags=("tc", "td", "th"), max_rows=40) -> str:
    """표 요소 → 원본 XML 골격 발췌 (행·셀 태그 + 병합 속성 + 셀 텍스트).

    "표 구조는 파일이 선언한다"의 검수용 증거 — 리포트에 원문 IR 옆에 표기한다.
    스타일 태그를 걷어낸 발췌이지 재구성이 아니다: 태그명·속성·텍스트는 원본 그대로."""
    head = f"<{local_name(el)}"
    for k in ("rowCnt", "colCnt"):
        if el.get(k):
            head += f' {k}="{el.get(k)}"'
    out = [head + ">"]
    rows = [e for e in el.iter() if local_name(e) in row_tags]
    for tr in rows[:max_rows]:
        out.append(f"  <{local_name(tr)}>")
        for tc in (e for e in tr if local_name(e) in cell_tags):
            span = child(tc, "cellSpan")
            attrs = ""
            if span is not None and (span.get("colSpan", "1"), span.get("rowSpan", "1")) != ("1", "1"):
                attrs = f' colSpan="{span.get("colSpan")}" rowSpan="{span.get("rowSpan")}"'
            for k in ("colspan", "rowspan"):  # xhtml(hwp) 병합 속성
                if tc.get(k) and tc.get(k) != "1":
                    attrs += f' {k}="{tc.get(k)}"'
            txt = " ".join("".join(tc.itertext()).split())
            out.append(f"    <{local_name(tc)}{attrs}> {txt[:60]}")
    if len(rows) > max_rows:
        out.append(f"  … (행 {len(rows) - max_rows}개 생략)")
    out.append(f"</{local_name(el)}>")
    return "\n".join(out)


def put_cell(grid, r, c, rs, cs, text):
    """병합 칸 하나를 격자에 놓는다 — grid_to_rows 가 읽는 격자 (HWPX·HWP 공용).

    세로 병합은 덮는 행마다 값을 전개하고, 이어진 칸(dr>0)에 표지를 단다 — 없으면
    서명란처럼 같은 값이 진짜로 반복되는 행과 구분할 수 없다. 가로 병합 연속칸은
    None(칸 제거 표지) — 중복 낭독 방지."""
    for dr in range(rs):
        grid[(r + dr, c)] = (text, dr > 0)
        for dc in range(1, cs):
            grid[(r + dr, c + dc)] = None


def grid_to_rows(grid, max_r, max_c):
    """격자 → (행 목록, 행별 칸 너비, 세로 병합 이어짐 표지).

    가로 병합 연속칸(None)은 지우되 **몇 칸을 덮었는지는 남긴다** — 지우기만 하면
    행마다 칸 수가 달라져 열 대응이 끊어지고, 「소 계 | 100」의 100 이 배점 열 값이라는
    사실을 IR 만 보고는 알 수 없다.
    칸을 지우는 것 자체는 유지한다 — 남기면 점자에서 '소계 소계 소계'로 중복 낭독된다.

    세로 병합은 값을 행마다 전개하되 이어진 칸에 표지를 단다. 값만 보고는
    서명란처럼 같은 값이 진짜로 반복되는 행(「위 원 | | (인)」 여러 줄)과
    구분할 수 없다 — 지우면 진짜 행이 사라지고, 두면 캡션이 두 번 낭독된다."""
    rows, spans, conts = [], [], []
    for r in range(max_r):
        row, wide, cont = [], [], []
        for c in range(max_c):
            v = grid.get((r, c), "")
            if v is None:          # 가로 병합 연속칸 — 앞 칸의 너비를 늘린다
                if wide:
                    wide[-1] += 1
                continue
            txt, is_cont = v if isinstance(v, tuple) else (v, False)
            row.append(txt); wide.append(1); cont.append(is_cont)
        rows.append(row); spans.append(wide); conts.append(cont)
    return rows, spans, conts


def grid_cells(grid, spots) -> list:
    """격자 자리 [(행, 격자 열)] → [[행, 칸 번호]] — grid_to_rows 가 가로 병합 연속칸을 지운 뒤의 칸 번호."""
    return [[r, sum(1 for k in range(c) if grid.get((r, k), "") is not None)] for r, c in sorted(spots)]


def table_payload(rows, **extra) -> dict:
    """grid_to_rows 꼴 (행 목록, 칸 너비, 세로 이어짐) → 표 payload dict.
    extra(caption·pics·subs·anchor·src_xml 등)는 준 순서대로 뒤에 붙는다 — 주지 않은 키는 없다.
    diag: 왼쪽 위에서 오른쪽 아래로 대각선이 그어진 칸 [[행, 칸 번호]] (hwp·hwpx·docx)."""
    r, s, v = rows
    return {"rows": r, "spans": s, "vcont": v, **extra}


def nested_pics(subs) -> list:
    """중첩 표 payload 들의 셀 그림 — 깊이 우선, 문서 순서."""
    out = []
    for q in subs or []:
        out += (q.get("pics") or []) + nested_pics(q.get("subs"))
    return out


def iter_images(items):
    """추출 항목의 그림 정보 dict — 그림 항목, 표 셀 그림, 중첩 표 셀 그림, 글상자 안의 그림과 표 (문서 순서).
    파서가 그림 바이트를 붙일 때 쓴다."""
    for k, v, *_ in items:   # 글상자 안 조각은 (종류, 내용) 둘뿐이다
        if k == "image":
            yield v
        elif k == "table" and isinstance(v, dict):
            yield from (v.get("pics") or []) + nested_pics(v.get("subs"))
        elif k == "box":
            yield from iter_images(v)


def content_kind(path: str):
    """파일 내용(앞 바이트)이 말하는 형식. 모르면 None. 형식을 고르는 기준이 아니라 확장자 확인용.
    OLE 는 HWP 서명(FileHeader 「HWP Document File」)이 있어야 hwp — .doc 등 다른 OLE 는 "ole"."""
    with open(path, "rb") as f:
        head = f.read(8)
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        try:
            import olefile                       # [hwp] 선택 의존 — 없으면 HWP 도 못 읽는다
        except ImportError:
            return None
        with olefile.OleFileIO(path) as ole:
            ok = ole.exists("FileHeader") and ole.openstream("FileHeader").read(17) == b"HWP Document File"
        return "hwp" if ok else "ole"
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG"):
        return "png"
    if head.startswith(b"\xff\xd8"):
        return "jpg"
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
        except zipfile.BadZipFile:
            return None
        if "word/document.xml" in names:
            return "docx"
        if any(n.startswith("Contents/") for n in names):
            return "hwpx"
    return None


def file_kind(path: str):
    """파서를 고를 형식 → (형식, 불일치 안내 또는 None). 기준은 확장자다.

    내용이 확장자와 다를 때만 내용대로 읽고 안내를 돌려준다 — 확장자는 .hwpx 인데 내용은
    HWP(OLE)인 파일이 있고, 확장자대로면 zip 을 못 열어 실패한다.
    호출자는 안내를 리포트·단계 기록에 남긴다."""
    ext = path.rsplit(".", 1)[-1].lower()
    real = content_kind(path)
    if real is None or real == {"jpeg": "jpg"}.get(ext, ext):
        return ext, None
    return real, f"확장자 불일치 — .{ext} 인데 내용은 {real}, {real} 로 읽음"


def master_own(masters) -> list:
    """확장 바탕쪽(마지막 쪽·임의 쪽)에서 그 쪽에만 놓인 개체. masters = 한 구역의 바탕쪽 [(확장 여부, [(개체, 자리)])],
    자리 = 종류·기준·정렬·위치·크기. 같은 자리 개체가 다른 바탕쪽에도 있으면 쪽 꾸밈을 되풀이한 것이다(머리 띠·쪽 번호)."""
    seen = Counter(k for _, objs in masters for _, k in objs)
    return [o for ext, objs in masters if ext for o, k in objs if seen[k] == 1]


def file_title(path) -> str:
    """확장자 뺀 파일 이름. macOS 의 NFD 한글을 NFC 로 합친다 — 자모는 엔진이 점역하지 못하고 slug 에서 빠진다."""
    return unicodedata.normalize("NFC", Path(str(path)).stem)


__all__ = ["NOTE_REF", "sup_star", "INLINE_PIC", "SHY", "TextItem", "plain_text", "plain_result", "glyph_pic", "settle_pics", "Frames", "HEAD_MAX_LEN", "MIMES", "local_name", "child", "attr", "table_skeleton", "put_cell", "grid_to_rows", "table_payload", "nested_pics", "iter_images",
           "master_own", "content_kind", "file_kind", "file_title"]

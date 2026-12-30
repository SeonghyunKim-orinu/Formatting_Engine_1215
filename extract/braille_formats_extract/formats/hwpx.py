"""HWPX 네이티브 파서 — zip 안 OWPML XML을 직접 읽어 추출 항목(items)으로 변환.

구조가 태그로 명시돼 있어(문단 <p>, 표 <tbl>/<tr>/<tc>, 그림 <pic>) PDF처럼
추론하지 않는다. 제목 판정 신호는 두 겹:
  1) paraPr의 개요(heading type=OUTLINE) 수준 — 문서가 개요 스타일을 썼으면 확정적
  2) 폴백: 글자 크기(charPr height) 문서 상대 비율
원본 쪽 경계: 문단 줄 배치(linesegarray)의 세로 위치와 쪽 나누기에서 찾는다 (hwpx_pages·pages 모듈, 2장 2절 2. 3)).

사용: src = hwpx.extract("문서.hwpx") — IR 은 document.parse 가 조립한다.
"""
import functools
import hashlib
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import groupby
import xml.etree.ElementTree as etree

from ..common import parse_errors, tally, zip_tag_counts
from ..equations.mathtex import escape_dollar
from ..glyphs import compose_text, depua, font_kind
from ..parsing import child, file_title, Frames, HEAD_MAX_LEN, INLINE_PIC, MIMES, NOTE_REF, glyph_pic, settle_pics, grid_cells, grid_to_rows, iter_images, local_name, master_own, put_cell, table_payload, table_skeleton
from ..parsing import emphasis_kinds, emphasis_wrap, plain_result, sup_star
from ..equations.hwpeq import inline
from .hwpx_pages import SHAPES, body_top, hwpunit, page_marks
from ..listmarks import outline_number, owpml_marker
from ..notes import HWPX_FMT, note_items, note_number
from .. import linefill, pages, qr


_PIC_JUNK = re.compile(r"^\s*그림입니다\.?")  # 한글이 자동 생성한 '그림 설명' 잡문
_PIC_NAME = re.compile(r"원본 그림의 이름:\s*([^\n]+)")


_HWPUNIT_PT = 100   # HWPUNIT(1/7200 in) → pt (72 pt = 7200)

def _caption_text(el, sizes=None) -> str:
    """<hp:caption> 의 글. 표 제목·표 주기·그림 설명이 여기 들어 있다.
    본문 문단과 별개 가지라 tc/run 만 훑으면 사라진다 (「(단위 : 백만원)」 등)."""
    cap = child(el, "caption")   # 직속만 — 중첩 표 캡션 제외
    if cap is None:
        return ""
    fonts = getattr(sizes, "fonts", {})
    # 문단 안 글 조각(run)은 그대로 잇고 문단 사이만 빈칸 한 칸 — 글자 모양이 바뀌는 자리에 빈칸을 넣지 않는다 (「<」+「제목」+「>」)
    paras = ("".join(_t_text(x, None, fonts.get(r.get("charPrIDRef"), (None, None)))   # 본문과 같게
                     for r in p if local_name(r) == "run" for x in r if local_name(x) == "t")
             for p in cap.iter() if local_name(p) == "p")
    return " ".join(t.strip() for t in paras if t.strip())


def _pic_clip(pic):
    """잘라 낸 그림의 보이는 부분(imgClip) — 그림 원본 크기(imgDim)에 대한 비율 (왼쪽, 위, 오른쪽, 아래).
    자르지 않았거나, 크기를 모르거나, 자른 값이 넓이 없는 네모면 None."""
    clip, dim = child(pic, "imgClip"), child(pic, "imgDim")
    if clip is None or dim is None:
        return None
    w, h = hwpunit(dim.get("dimwidth")), hwpunit(dim.get("dimheight"))
    if w <= 0 or h <= 0:
        return None
    x0, y0, x1, y1 = box = tuple(min(max(hwpunit(clip.get(k)) / n, 0), 1)
                                 for k, n in (("left", w), ("top", h), ("right", w), ("bottom", h)))
    return box if x0 < x1 and y0 < y1 and box != (0, 0, 1, 1) else None


def _pic_info(pic) -> dict:
    """<hp:pic> → {desc, name, w, h(pt), bin[, clip(_pic_clip)]}. shapeComment=한글 '그림 설명'(대체 텍스트) 필드 —
    저자 미작성 시 자동 잡문이 들어있으므로 걸러내고, 잡문 속 파일명은 힌트로 회수."""
    # 묶음 개체 속 그림은 sz 없이 현재 크기(curSz)만 적는다. 크기 0 은 모르는 값이라 원래 크기(orgSz)로 내려간다
    sz = next((x for x in (child(pic, k) for k in ("sz", "curSz", "orgSz"))
               if x is not None and int(x.get("width", "0"))), None)
    w = int(sz.get("width", "0")) / _HWPUNIT_PT if sz is not None else None
    h = int(sz.get("height", "0")) / _HWPUNIT_PT if sz is not None else None
    comment = next((c for c in pic.iter() if local_name(c) == "shapeComment"), None)
    text = "".join(comment.itertext()).strip() if comment is not None else ""
    m = _PIC_NAME.search(text)
    name = m.group(1).strip() if m else None
    desc = _caption_text(pic) or (None if (not text or _PIC_JUNK.match(text)) else escape_dollar(text))
    ref = next((c.get("binaryItemIDRef") for c in pic.iter()
                if c.get("binaryItemIDRef")), None)
    clip = _pic_clip(pic)
    return {"desc": desc, "name": name, "w": w, "h": h, "bin": ref, **({"clip": clip} if clip else {})}


def _chart_title(xml: bytes):
    """차트 XML(OOXML c:chartSpace)의 제목 글. 없으면 None."""
    title = next((e for e in etree.fromstring(xml).iter() if local_name(e) == "title"), None)
    txt = " ".join("".join(t.itertext()) for t in title.iter() if local_name(t) == "t").strip() \
        if title is not None else ""
    return escape_dollar(" ".join(txt.split())) or None


class _CharSizes(dict):
    """charPr id → 글자 크기(pt). fonts: 기호 글꼴이 걸린 charPr id → (사용자 영역 글자 글꼴, 라틴 글자 글꼴) — depua 의 font·latin.
    emphasis: charPr id → 밑줄·색 강조 종류 — 글을 강조 표지로 감싼다(parsing.emphasis_wrap)."""

    def __init__(self):
        super().__init__()
        self.fonts = {}
        self.styles = {}   # charPr id → (밑줄인가, 글자 색) — parsing.emphasis_kinds
        self.emphasis = {}   # charPr id → 강조 종류 (extract 가 본문 색을 센 뒤 채운다)
        self.sup = set()     # 위 첨자 charPr id — 별표만 든 위 첨자는 주석 표시 (parsing.sup_star)


@dataclass(frozen=True)
class Ctx:
    """문서 문맥 — 문단·표·주석을 읽는 함수가 함께 넘기는 문서 값.
    sizes: charPr id → 글자 크기(_CharSizes 또는 dict), bolds: charPr id → 굵게, centers: paraPr id → 가운데 정렬,
    lists: 자동 글머리·번호와 문단·칸 모양(header_maps), charts: 차트 파일 → 제목, fmt: 각주·미주 번호 서식(_section_setup).
    foot·end: 각주·미주 내용 모음 — None 이면 내용은 버린다(이미 다른 경로가 모은 문단을 다시 돌 때).
    notes: 파서가 한 변환·삭제의 집계 — None 이면 세지 않는다."""
    sizes: dict = field(default_factory=dict)
    notes: dict | None = None
    bolds: dict | None = None
    centers: dict = field(default_factory=dict)
    lists: dict = field(default_factory=dict)
    charts: dict = field(default_factory=dict)
    fmt: dict = field(default_factory=dict)
    foot: list | None = None
    end: list | None = None


def _char_fonts(e, faces):
    """charPr fontRef → (사용자 영역 글자 글꼴, 라틴 글자 글꼴). 사용자 영역 글자는 사용자·기호 슬롯 가운데 기호 글꼴이
    걸린 쪽으로 푼다. 기호 글꼴이 아닌 슬롯은 None (글꼴 없이 푼다)."""
    ref = child(e, "fontRef")
    if ref is None:
        return None, None
    face = {k: faces.get(k.upper(), {}).get(ref.get(k)) for k in ("user", "symbol", "latin")}
    pua = next((face[k] for k in ("user", "symbol") if font_kind(face[k])), None)
    return pua, face["latin"] if font_kind(face["latin"]) else None


def header_maps(root):
    """header.xml 한 번 훑어 charPr id→(글자크기 pt, 굵기), paraPr id→(개요 수준, 가운데정렬 여부),
    자동 글머리·번호 정의(lists)를 낸다.

    굵기·정렬은 본문과 같은 크기로 쓴 장 제목('제1장 총칙')을 잡는 신호다.
    자동 글머리·번호(paraPr heading type=BULLET/NUMBER)는 글자가 본문에 없고 정의(hh:bullet char,
    hh:numbering paraHead)로만 있다 — 읽지 않으면 기호가 사라지고 목록이 평범한 문단이 된다.
    지침 2장 3절 5-2: 기호는 원본대로. lists:
    {"paras": {paraPr id: (종류, idRef, 수준0)}, "bullets": {id: 문자}, "nums": {id: {수준1: (형식, 서식글, 시작)}}, "count": {}}"""
    sizes, outlines, bolds, centers = _CharSizes(), {}, {}, {}
    paras, bullets, nums, fonts, fill = {}, {}, {}, {}, {}
    faces = {ff.get("lang", "").upper(): {f.get("id"): f.get("face") for f in ff if local_name(f) == "font"}
             for ff in root.iter() if local_name(ff) == "fontface"}
    for e in root.iter():
        n = local_name(e)
        if n == "charPr":
            fonts[e.get("id")] = _font(e)
            sizes[e.get("id")] = int(e.get("height", "1000")) / _HWPUNIT_PT
            slots = _char_fonts(e, faces)   # 기호 글꼴 해독용 글꼴 이름 (fonts 는 줄 배치용 글자 모양)
            if any(slots):
                sizes.fonts[e.get("id")] = slots
            bolds[e.get("id")] = any(local_name(c) == "bold" for c in e)
            if any(local_name(c) == "supscript" for c in e):
                sizes.sup.add(e.get("id"))
            ul = child(e, "underline")
            sizes.styles[e.get("id")] = (ul is not None and ul.get("type") == "BOTTOM", e.get("textColor"))
        elif n == "paraPr":
            fill[e.get("id")] = _para_fill(e)
            h = child(e, "heading")
            if h is not None and h.get("type") == "OUTLINE":
                outlines[e.get("id")] = int(h.get("level", "0")) + 1
            if h is not None and h.get("type") in ("BULLET", "NUMBER"):
                paras[e.get("id")] = (h.get("type"), h.get("idRef", "0"), int(h.get("level", "0") or 0))
            a = child(e, "align")
            centers[e.get("id")] = a is not None and a.get("horizontal") == "CENTER"
        elif n == "bullet":
            bullets[e.get("id")] = e.get("char") or ""
        elif n == "numbering":
            nums[e.get("id")] = {int(ph.get("level", "1")): (ph.get("numFormat", "DIGIT"),
                                                             "".join(ph.itertext()),
                                                             int(ph.get("start", "1") or 1))
                                 for ph in e if local_name(ph) == "paraHead"}
    shown = _shown_fills(root)
    lists = {"paras": paras, "bullets": bullets, "nums": nums, "count": {}, "framed": _framed_paras(root, shown),
             "noline": {e.get("id") for e in root.iter() if local_name(e) == "borderFill"} - shown,
             "tl2br": _tl2br_fills(root), "fonts": fonts, "fill": fill}
    return sizes, outlines, bolds, centers, lists


_ALIGN = {"JUSTIFY": "justify", "CENTER": "center", "RIGHT": "right", "DISTRIBUTE": "distribute",
          "DISTRIBUTE_SPACE": "distribute"}


def _font(e) -> tuple:
    """charPr → (크기, 장평, 자간) — 장평·자간은 언어 갈래별, 상대 크기를 곱한 값 (linefill.Run)."""
    get = lambda name, k, d: int((child(e, name) if child(e, name) is not None else e).get(k) or d)
    keys = ("hangul", "latin", "hanja", "symbol")
    rel = {k: get("relSz", k, 100) for k in keys}
    return (int(e.get("height", "1000")), {k: get("ratio", k, 100) * rel[k] / 100 for k in keys},
            {k: get("spacing", k, 0) * rel[k] / 100 for k in keys})


def _para_fill(e) -> tuple:
    """paraPr → (정렬, 한글 글자 단위 줄 나눔, 첫 줄 들여쓰기 — 음수면 내어쓰기). 여백은 switch 의 case 에 HWPUNIT 로, 그 뒤
    default 에 두 배로 적힌다. switch 없이 하나만 적힌 여백도 두 배 값이다."""
    a, b = child(e, "align"), child(e, "breakSetting")
    indent = [hwpunit(x.get("value")) for x in e.iter() if local_name(x) == "intent"]
    return (_ALIGN.get(a.get("horizontal") if a is not None else "", "left"),
            b is not None and b.get("breakNonLatinWord") == "BREAK_WORD", indent[-1] / 2 if indent else 0)


def _shown_color(c) -> bool:
    """채움 색이 보이는가 — 「none」·흰색·투명(#AARRGGBB 의 AA=FF)이 아니다."""
    c = (c or "none").lower()
    return c not in ("none", "#ffffff") and not (len(c) == 9 and c.startswith("#ff"))


def _shown_fills(root) -> set:
    """테두리 선이나 채움 색이 보이는 borderFill id."""
    shown = set()
    for bf in (e for e in root.iter() if local_name(e) == "borderFill"):
        line = any(local_name(c) in ("leftBorder", "rightBorder", "topBorder", "bottomBorder")
                   and c.get("type", "NONE") != "NONE" for c in bf)
        fill = any(local_name(x) == "winBrush" and _shown_color(x.get("faceColor")) for x in bf.iter())
        if line or fill:
            shown.add(bf.get("id"))
    return shown


def _framed_paras(root, shown=None) -> set:
    """테두리 선이나 채움 색이 보이는 문단 속성 id — paraPr border → borderFill(shown)."""
    shown = _shown_fills(root) if shown is None else shown
    return {e.get("id") for e in root.iter() if local_name(e) == "paraPr"
            and any(local_name(b) == "border" and b.get("borderFillIDRef") in shown for b in e)}


def _tl2br_fills(root) -> set:
    """왼쪽 위에서 오른쪽 아래로 대각선(backSlash)을 긋는 borderFill id — 표 첫 칸 분류 제목의 칸 나눔."""
    out = set()
    for bf in (e for e in root.iter() if local_name(e) == "borderFill"):
        back, line = child(bf, "backSlash"), child(bf, "diagonal")
        if back is not None and back.get("type", "NONE") != "NONE" and (line is None or line.get("type") != "NONE"):
            out.add(bf.get("id"))
    return out


def _para_head(lists, ppr):
    """문단 속성 id → (문단 앞에 붙일 글머리·번호, 개요 수준 또는 None).

    개요 문단 번호는 구역의 개요 번호 모양(secPr outlineShapeIDRef → numbering)에서 온다 —
    글자가 본문에 없어 읽지 않으면 번호가 사라진다. 번호 셈은 문단 번호와 따로.
    번호 코드 없는 개요 모양(「❍」)은 글머리다 — 제목으로 올리지 않는다."""
    lv = lists.get("outline", {}).get(ppr)
    if not lv:
        return owpml_marker(lists, ppr), None
    ref, head = outline_number(lists, lists.get("sec", "0"), lv)
    if ref is None:
        return "", lv
    lists["paras"][f"o:{ppr}"] = ("NUMBER", ref, lv - 1)
    return owpml_marker(lists, f"o:{ppr}"), (lv if head else None)


# <hp:t> 안 빈 요소 → 글자. 줄바꿈 규칙은 세 포맷 공통: 문단 안 강제 줄바꿈은 빈칸 한 칸
# (점자는 줄을 다시 흘린다 — HWP·DOCX w:br 도 빈칸). 문단 경계만 셀 안 \n.
# 전각 빈칸(U+3000)도 빈칸 한 칸 — HWP 경로(_clean)와 같게.
# markpenBegin/End(형광펜)·titleMark(차례 표지)·deleteBegin/End 는 글이 없다 → "" (꼬리 글은 읽음)
# 하이픈 요소는 「hypen」 철자로도 온다(.hwp 를 바꾼 kordoc 변환본) — 둘 다 받는다
_T_CHILD = {"lineBreak": " ", "tab": " ", "fwSpace": " ", "nbSpace": " ", "hyphen": "-", "hypen": "-"}


def _t_text(t, notes, fonts) -> str:
    """<hp:t> → 글. "".join(itertext()) 는 자식 요소(줄바꿈·고정폭 빈칸)를 버려 낱말이 붙는다
    (「① 준공계② 설비 위치도」). 기호 글꼴 코드는 글자 모양의 글꼴로 푼다(fonts — depua 의 font·latin).
    변경 추적의 지운 글(deleteBegin~deleteEnd 사이)은 뺀다 — 인쇄되는 것은 지운 뒤의 글이다.
    알려진 한계: 지운 구간이 <hp:t> 밖으로 이어지면 그 너머는 남는다."""
    out, deleted = [t.text or ""], False
    for c in t:
        n = local_name(c)
        if n in ("deleteBegin", "deleteEnd"):
            deleted = n == "deleteBegin"
        else:
            out.append(_T_CHILD.get(n, ""))
            if n not in _T_CHILD:                      # 알 수 없는 요소에 글이 있으면 버리지 않는다
                out.append("".join(c.itertext()))
        if not deleted:
            out.append(c.tail or "")
    return escape_dollar(depua("".join(out).replace("　", " "), notes, *fonts))   # 글자 $ → \$ (수식 $…$ 와 구별)


def _sup(text, sizes, run) -> str:
    """위 첨자 글자 모양의 별표만 든 글 → 주석 표시 표지를 단 별표 (parsing.sup_star)."""
    return sup_star(text) if run.get("charPrIDRef") in getattr(sizes, "sup", ()) else text


class _Pieces:
    """문단 조각 모음. 글은 버퍼에 모았다가 표·그림·글상자를 만나면(flush) 글 조각 하나로 낸다."""

    def __init__(self, notes=None):
        self.out, self.buf, self.sz, self.bold, self.pend, self.notes = [], [], 0.0, False, [], notes
        self.lead, self.trail = [], []   # 글 도중에 앵커된 떠 있는 개체 — 그 글 조각 앞(첫 글줄 위)·뒤에 낸다 (obj)

    def text(self, t, sz, bold=False):
        """글 조각. 크기·굵기는 보이는 글자만 센다 — 큰 글자 모양의 빈칸 하나가 문단을 제목 크기로 올리지 않게."""
        self.buf.append(t)
        if t.strip():
            self.sz = max(self.sz, sz)
            self.bold = self.bold or bold

    def pic(self, info, inline, sz, above=False):
        """그림 — 글자처럼 취급한 글줄 크기 그림은 문단을 끊지 않고 표지로 (앞뒤에 글이 있는지는 flush 가 본다)."""
        if inline and glyph_pic(info, sz):
            self.buf.append(INLINE_PIC)
            self.pend.append(info)
            return
        self.obj([("image", info)], not inline, above)

    def obj(self, items, floating, above=False):
        """표·그림·글상자 조각. floating: 글 도중 앵커가 글 흐름 속 자리가 아닌 개체(떠 있는 그림·글상자, 글줄 옆 표
        _SIDE_WRAP) — 글을 끊지 않고 그 글 조각 뒤에, 첫 글줄 위에 놓였으면(above, _float_places) 앞에 둔다.
        지침 밖 판단: 문장 밖에 놓인 것으로 보고 문장 뒤가 아니라 그 글 조각 뒤에 둔다, 문장 단위 배치 안 함.
        글은 그림 표지를 빼고 본다."""
        if floating and "".join(self.buf).replace(INLINE_PIC, "").strip():
            (self.lead if above else self.trail).extend(items)
            return
        self.flush()
        self.out.extend(items)

    def flush(self):
        head, txt, tail = settle_pics("".join(self.buf).strip(), self.pend)
        n = len(self.pend) - len(head) - len(tail)
        if n:
            tally(self.notes, "글 사이 그림(글자처럼 놓인 표시 기호) → 문단 안 그림 표지", n)
        self.out.extend(self.lead)
        self.out.extend(("image", v) for v in head)
        if txt:
            self.out.append(("text", (txt, self.sz, self.bold)))
        self.out.extend(("image", v) for v in tail)
        self.out.extend(self.trail)
        self.buf, self.sz, self.bold, self.pend, self.lead, self.trail = [], 0.0, False, [], [], []


def _memo(e) -> bool:
    """메모 필드 시작 — 편집용 쪽지라 인쇄되지 않는다."""
    return local_name(e) == "fieldBegin" and e.get("type") == "MEMO"


def _sub_paras(sub):
    """subList 직속 문단."""
    return (c for c in sub if local_name(c) == "p")


def _note_ctrl(e, ctx) -> str:
    """각주·미주 컨트롤 → 본문 표시 글. 내용은 문맥의 주석 모음(foot·end)으로.
    표시: 앞 문자 + 번호(구역의 autoNumFormat 서식) + 뒤 문자 (footNote number="1" suffixChar="41" → 「1)」)."""
    marks = []
    for c in (c for c in e if local_name(c) in ("footNote", "endNote")):
        kind = "foot" if local_name(c) == "footNote" else "end"
        ch = lambda a: chr(int(c.get(a))) if c.get(a) not in (None, "", "0") else ""
        num = c.get("number", "")
        fmt = ctx.fmt.get(kind)
        if num.isdigit() and fmt:
            num = fmt[1] if fmt[0] == "USER_CHAR" and fmt[1] else \
                note_number(int(num), HWPX_FMT.get(fmt[0], "decimal"))
        mark = ch("prefixChar") + num + ch("suffixChar")
        marks.append(NOTE_REF + mark)
        inner = []
        for sp in (x for sub in c if local_name(sub) == "subList" for x in _sub_paras(sub)):
            inner.extend(para_pieces(sp, ctx))
        out = ctx.foot if kind == "foot" else ctx.end
        if out is not None:
            out.extend(note_items(kind, mark, inner, ctx.notes))
    return "".join(marks)


def _dutmal_text(e, notes, fonts) -> str:
    """덧말: 본말 위아래 작은 글. 본말 뒤에 괄호로 잇는다 — 이미 괄호류로 감싼 덧말은 그대로
    (「주방세제<위생용품>」). 읽지 않으면 본말·덧말이 둘 다 사라진다."""
    main, sub = (escape_dollar(depua("".join(x.itertext()), notes, *fonts)) for x in
                 (next((c for c in e if local_name(c) == k), etree.Element(k))
                  for k in ("mainText", "subText")))
    if sub and sub[0] not in "(<[{〈《「『（［｛＜":
        sub = f"({sub})"
    return main + sub


def _chart_piece(e, charts):
    """차트: <switch><case><chart chartIDRef> | <default><ole>. 그림 노드가 없어 읽지 않으면 존재 자체가
    사라진다 — 제목을 설명으로 그래프 노드를 남긴다."""
    ch = next(x for x in e.iter() if local_name(x) == "chart")
    info = _pic_info(ch)
    info["kind"] = "그래프"
    info["desc"] = info["desc"] or charts.get(ch.get("chartIDRef"))
    return ("image", info)


def _equation_text(e, notes) -> str:
    script = child(e, "script")
    return inline("".join(script.itertext()) if script is not None else "", notes)


def _shape(e, ctx):
    """그 밖의 run 자식 — 도형 글상자, 글상자 아닌 컨테이너, 그림만 품은 컨테이너.
    조각 목록을 돌려준다(호출부가 앞 글을 끊고 붙인다). 해당 없으면 None."""
    # 도형 글상자 (OWPML: rect 등 도형 → drawText → subList) — 지침 1장 2절 5
    # "테두리 있는 글상자와 색·음영 상자 모두 글상자 형식" → Box 노드로 보존
    draws = [d for d in e.iter() if local_name(d) == "drawText"]
    if draws:
        out = []
        # 그림과 도형을 함께 묶은 그룹 컨테이너가 있다 — 도형 안에 들지 않은
        # 그림은 여기서 건지지 않으면 사라진다 (pic + rect×2 묶음 등)
        inner_ids = {id(x) for dt in draws for x in dt.iter()}
        for pc in (d for d in e.iter()
                   if local_name(d) == "pic" and id(d) not in inner_ids):
            out.append(("image", _pic_info(pc)))
        for dt in draws:  # 도형 하나 = 글상자 하나
            inner = []
            sub = next((c for c in dt.iter() if local_name(c) == "subList"), None)
            brk = linefill.Breaks(body=True)   # 글상자 문단도 본문 문단처럼 줄 배치 표지 (_body_break)
            for sp in _sub_paras(sub) if sub is not None else ():
                got = [(k, v, None) for k, v in para_pieces(sp, ctx)]
                inner.extend((k, v) for k, v, _ in _body_break(got, sp, ctx.lists, brk))
            if inner:
                out.append(("box", inner))
        return out
    # drawText 없는 컨테이너(캡션 틀 등): 문단 평탄화
    subs = [d for d in e.iter() if local_name(d) == "subList"]
    if subs:   # 직속 subList 하나면 충분 (중첩 subList는 재귀가 처리)
        return [x for sp in _sub_paras(subs[0]) for x in para_pieces(sp, ctx)]
    # 글도 도형도 없이 그림만 품은 컨테이너 — 위 두 분기에 안 걸리므로
    # 여기서 건지지 않으면 조용히 버려진다 (<container><run><pic>)
    return [("image", _pic_info(pc)) for pc in e.iter() if local_name(pc) == "pic"] or None


def _label(got):
    """도형 조각이 꾸밈 이름표면 (글, 크기, 굵게), 아니면 None.

    이름표 = 글상자만, 표·그림·안쪽 상자 없이 글만, 합쳐 짧은 것 (바탕 그림은 따로 앞에 낸다). 절 제목·문서 제목을
    색 도형에 넣는 서식이 흔하다 (「1. 사업목적」, 번호 원 「1」 + 「사업개요」 두 도형 묶음, 두 줄 제목). 글상자(box)로
    내면 상자 안 글이 되어 제목 판정을 못 받는다. 여러 줄 차례 같은 긴 글상자는 진짜 글상자다.
    지침 밖 판단: 길이만 보므로 그림 위 짧은 설명 글상자(지도 지명, 도식 번호)도 문단 글이 된다."""
    texts = []
    for k, v in got:
        if k == "image":
            continue
        if k != "box" or any(ik != "text" for ik, _ in v):
            return None
        texts += [iv for _, iv in v]
    if not texts or sum(len(t[0]) for t in texts) > HEAD_MAX_LEN:   # 제목 후보 길이 한도
        return None
    return (" ".join(t[0] for t in texts), max(t[1] for t in texts), any(t[2] for t in texts))


def _float_places(p, top, paper=None) -> dict:
    """떠 있는 개체(글자처럼 취급 안 한 표·그림·도형) → "below" | "above". below: 문단 글줄이 모두 그 위에 놓임 — 원본에서 글
    다음에 오므로 조각을 글 뒤에 둔다 (지침 3장 1절 1. 7) 표 위치는 원본대로. 그림·도형은 지침 밖 판단: 표 규정을 견줌).
    above: 개체 위 끝이 첫 글줄 위 끝보다 위 — 글 도중에 앵커돼 있어도 그 글 앞에 둔다 (_Pieces.obj). 위 끝이
    같으면 글줄 옆에 놓인 것이라 어느 쪽도 아니다(감싸기에 따라 정함, para_pieces).
    개체 위 끝은 문단 기준이면 문단 위 끝 top(앞 문단 줄 배치로 셈) + 세로 오프셋, 종이 기준이면 세로 오프셋 − 본문 위 끝
    paper(줄 세로 위치는 본문 위 끝에서 잰다). 기준점이 위(vertAlign TOP)일 때만 오프셋이 위 끝이라 그때만 본다. 쪽 기준은
    기준점을 확인하지 못해 보지 않는다. 개체를 문단 첫머리(오프셋 0 언저리)에 두면 한글이 글줄을 개체 아래로 밀거나
    글줄이 개체와 겹쳐 글줄이 개체 위에 오지 않는다. 알려진 한계: 쪽을 넘긴 문단은 쪽마다 다시 재는 줄 위치를 함께 본다."""
    la = child(p, "linesegarray")
    segs = [x for x in la if local_name(x) == "lineseg"] if la is not None else []
    if not segs:
        return {}
    first = hwpunit(segs[0].get("vertpos"))
    low = max(hwpunit(x.get("vertpos")) + hwpunit(x.get("vertsize")) for x in segs)
    base = {"PARA": top, "PAPER": None if paper is None else -paper}
    out = {}
    for e in (e for run in p if local_name(run) == "run" for e in run if local_name(e) in _MASTER_OBJS):
        pos = child(e, "pos")
        b = base.get(pos.get("vertRelTo", "PARA")) if pos is not None and pos.get("treatAsChar") != "1" \
            and pos.get("vertAlign", "TOP") == "TOP" else None
        if b is not None:
            y = b + hwpunit(pos.get("vertOffset"))
            if low <= y:
                out[e] = "below"
            elif y < first:
                out[e] = "above"
    return out


def _para_top(prev, p):
    """최상위 문단 p 의 위 끝 세로 위치 — 앞 문단 끝 줄 아래 + 줄 간격. p 첫 줄이 그보다 위면 새 쪽이라 0. 모르면 None."""
    def segs(q):
        la = child(q, "linesegarray") if q is not None else None
        return [x for x in la if local_name(x) == "lineseg"] if la is not None else []
    a, b = segs(prev), segs(p)
    if not b:
        return None
    first = hwpunit(b[0].get("vertpos"))
    if not a:
        return 0 if first == 0 else None
    nxt = hwpunit(a[-1].get("vertpos")) + hwpunit(a[-1].get("vertsize")) + hwpunit(a[-1].get("spacing"))
    return nxt if first >= nxt else 0


# 글을 개체 옆으로 흘리는 감싸기(OWPML textWrap). 자리 차지(TOP_AND_BOTTOM)는 글줄 사이, 글 뒤·글 앞(BEHIND_TEXT·
# IN_FRONT_OF_TEXT)은 글과 겹쳐 놓인다
_SIDE_WRAP = {"SQUARE", "TIGHT", "THROUGH"}


def _as_char(e) -> bool:
    """글자처럼 취급한 개체인가 (pos treatAsChar)."""
    pos = child(e, "pos")
    return pos is not None and pos.get("treatAsChar") == "1"


class _ParaRead:
    """문단 하나를 읽는 동안의 상태 — 조각 모음 둘(acc: 글 흐름, low: 글줄 아래 놓인 떠 있는 개체)과 읽는 run 의 글자 모양.
    인자 뜻은 para_pieces."""

    def __init__(self, ctx, body, labels, taken, floated):
        self.ctx, self.body, self.labels, self.taken, self.floated = ctx, body, labels, taken, floated
        self.acc, self.low = _Pieces(ctx.notes), _Pieces(ctx.notes)
        self.run, self.sz, self.bold, self.fonts = None, 10.0, False, (None, None)

    def start(self, run):
        sizes, bolds, cid = self.ctx.sizes, self.ctx.bolds, run.get("charPrIDRef")
        self.run, self.sz = run, sizes.get(cid, 10.0)
        self.bold = bool(bolds and bolds.get(cid))
        self.fonts = getattr(sizes, "fonts", {}).get(cid, (None, None))

    def put(self, e, place):
        """run 자식 하나 → 조각. 종류마다 받는 쪽이 다르다: 글은 늘 acc, 개체는 글줄 아래면 low."""
        n, notes = local_name(e), self.ctx.notes
        if n == "ctrl" and self.ctrl(e):
            return
        a = self.low if place == "below" else self.acc
        if n in ("t", "compose"):
            self.acc.text(self.text(e, n), self.sz, self.bold)
        elif n == "tbl":
            self.table(e, a, place)
        elif n == "pic":
            a.pic(_pic_info(e), _as_char(e), self.sz, place == "above")
        elif n == "dutmal":
            self.acc.text(_dutmal_text(e, notes, self.fonts), self.sz)
            tally(notes, "덧말 → 본말 뒤에 붙임")
        elif n == "switch" and any(local_name(x) == "chart" for x in e.iter()):
            self.acc.flush()
            self.acc.out.append(_chart_piece(e, self.ctx.charts))
            tally(notes, "차트 → 그래프 노드 (제목만)")
        elif n == "equation":
            self.acc.text(depua(_equation_text(e, notes), notes), self.sz)
        else:
            self.shape(e, a, place)

    def text(self, e, n):
        sizes, notes, run = self.ctx.sizes, self.ctx.notes, self.run
        if n == "t":
            t = _sup(_t_text(e, notes, self.fonts), sizes, run)
        else:   # compose = 글자 겹치기: 겹친 글자는 composeText, 테두리 모양은 circleType 속성에 있다
            t = escape_dollar(depua(compose_text(e.get("composeText") or "", e.get("circleType"), notes), notes, *self.fonts))
        return emphasis_wrap(t, getattr(sizes, "emphasis", {}).get(run.get("charPrIDRef")))

    def table(self, e, a, place):
        # 글줄 옆 표(_SIDE_WRAP)는 글을 끊지 않는다(_Pieces.obj). 글줄 사이·글과 겹친 표는 글줄 위·아래가 아니면
        # 앵커 자리에서 글을 끊어 원본 차례대로 넘긴다 — 옮길지는 엔진 게이트가 묻는다(gate._table_place)
        ctx, pos = self.ctx, child(e, "pos")
        side = self.body and pos is not None and pos.get("treatAsChar") != "1" \
            and e.get("textWrap", "TOP_AND_BOTTOM") in _SIDE_WRAP
        _pics, _subs, _diag = [], [], []
        a.obj([("table", table_payload(_table_rows(e, ctx, _pics, _subs, _diag),
                                       caption=_caption_text(e, ctx.sizes), pics=_pics,
                                       subs=_subs, src_xml=table_skeleton(e), diag=_diag,
                                       **_frameless(e, ctx.lists)))],
              side or place == "above", place == "above")

    def ctrl(self, e) -> bool:
        """각주·미주 표시, 머리말·꼬리말·메모 빼기. 어느 것도 아니면 False (도형으로 읽는다)."""
        if any(local_name(c) in ("footNote", "endNote") for c in e):
            self.acc.buf.append(_note_ctrl(e, self.ctx))
        elif any(local_name(c) in ("header", "footer") for c in e):
            # 머리말·꼬리말은 쪽 꾸밈 — 본문에 옮기지 않는다 (지침 밖 판단, hwp 와 같다)
            tally(self.ctx.notes, "머리말·꼬리말·바탕쪽 → 본문에서 뺌 (인쇄 쪽 꾸밈)")
        elif any(_memo(c) for c in e):
            # 메모는 편집용 쪽지라 인쇄되지 않는다 — 본문에 옮기지 않는다 (지침 밖 판단)
            tally(self.ctx.notes, "메모 → 본문에서 뺌 (인쇄되지 않음)")
        else:
            return False
        return True

    def shape(self, e, a, place):
        got = _shape(e, self.ctx)
        inline = _as_char(e)
        lab = _label(got) if got and (self.labels is True or self.labels == "inline" and inline) else None
        if lab is None:
            if got is not None:
                a.obj(got, not inline, place == "above")
            return
        # 꾸밈 글상자 — 문단 글로 (바탕 그림은 앞에 따로)
        if self.taken is not None:
            self.taken.update(id(x) for x in e.iter() if local_name(x) == "p")
        pics = [x for x in got if x[0] == "image"]
        if inline:
            if pics:
                self.acc.obj(pics, False)
            # 글자처럼 취급 — 둘레 문단 글 속, 둘레 빈칸은 원문대로(「개화」+「에 대한」). 문단 첫머리 이름표(「Q1」,
            # 번호 원 「1」)만 뒤에 한 칸 — 상자 테두리가 하던 구분이다. 지침 밖 판단: 첫머리 이름표 뒤 토씨도 띄운다
            self.acc.text(lab[0] + ("" if "".join(self.acc.buf).strip() else " "), lab[1], lab[2])
        else:                                       # 떠 있는 도형 — 따로 한 문단, 자리는 그림과 같게
            a.obj(pics + [("text", lab)], True, place == "above")
            if self.floated is not None:
                self.floated.append(lab)
        tally(self.ctx.notes, "꾸밈 글상자(한 줄 이름표) → 문단 글")


def para_pieces(p, ctx, places=None, labels=True, taken=None, floated=None):
    """문단 하나 → [(kind, payload)] 순서 보존.
    text((글, 크기, 굵게)) | table(dict: rows·spans·vcont·caption·pics·subs·src_xml) |
    image(그림 정보 dict) | box([안쪽 조각]). 표·그림·글상자는 run 안에 중첩됨.
    ctx: 문서 문맥(Ctx) — 각주·미주 내용은 그 주석 모음(foot·end)으로 빼고 본문에는 표시만 남긴다.
    places: 떠 있는 개체 → 글줄 아래·위 (_float_places). 글줄 아래 개체는 문단 조각 끝에, 첫 글줄 위 개체는 글 앞에.
    본문 문단만 넘긴다 — None 이면 떠 있는 표도 앵커 자리에서 글을 끊는다(칸 안 표 자리는 앞 글 조각 수로 정해진다,
    _cell_text).
    labels: 꾸밈 이름표(_label)를 문단 글로 넣는다. "inline" 이면 글자처럼 취급한 이름표만 — 표 칸은 떠 있는 글상자 문단을
    따로 읽는다 (_cell_text). taken: 문단 글로 넣은 이름표 속 문단을 받는다(따로 다시 읽지 않게).
    floated: 떠 있는 도형 이름표로 낸 글 조각을 받는다 — 둘레 문단의 글이 아니다 (_para_items)."""
    rd = _ParaRead(ctx, places is not None, labels, taken, floated)
    places = places or {}
    for run in (c for c in p if local_name(c) == "run"):
        rd.start(run)
        for e in run:
            place = places.get(e)
            if place == "below":
                tally(ctx.notes, "글줄 아래 놓인 떠 있는 표·그림 → 문단 글 뒤")
            rd.put(e, place)
    rd.acc.flush()
    rd.low.flush()
    return rd.acc.out + rd.low.out


def _fill(p, lists):
    """문단 → linefill.Para (첫 줄·끝 줄 글, 끝 줄 너비, 첫 줄·둘째 줄 자리, 도형 글머리). 줄 배치가 없으면 None."""
    la = child(p, "linesegarray")
    segs = [x for x in la if local_name(x) == "lineseg"] if la is not None else []
    if not segs:
        return None
    fonts = lists.get("fonts") or {}
    chars = []   # (자리, 글자, 글자 모양) — 자리는 줄 배치 글자 자리(textpos): 탭·개체 8, 그 밖 1
    pos, badge = 0, None   # badge: 글 흐름에 든 첫 개체가 글 앞 도형인가
    for run in (c for c in p if local_name(c) == "run"):
        cid = run.get("charPrIDRef")
        for e in run:
            if local_name(e) != "t":
                at = child(e, "pos")
                if badge is None and local_name(e) not in ("secPr", "ctrl") and (at is None or at.get("treatAsChar") == "1"):
                    badge = local_name(e) in SHAPES and not any(ch.strip() for _, ch, _ in chars)
                pos += 8
                continue
            for ch in e.text or "":
                chars.append((pos, ch, cid))
                pos += 1
            for x in e:
                k = local_name(x)
                if k in _T_CHILD:
                    chars.append((pos, _T_CHILD[k] or " ", cid))
                    pos += 8 if k == "tab" else 1
                for ch in x.tail or "":
                    chars.append((pos, ch, cid))
                    pos += 1

    def runs(lo, hi):
        return [linefill.Run("".join(x[1] for x in g), *fonts.get(cid, (1000, 100, 0)))
                for cid, g in groupby((x for x in chars if lo <= x[0] < hi), key=lambda x: x[2])]
    tp = [hwpunit(x.get("textpos")) for x in segs] + [pos + 1]
    align, char_break, indent = (lists.get("fill") or {}).get(p.get("paraPrIDRef"), ("left", False, 0))
    lines = len({x.get("vertpos") for x in segs})   # 글 둘레 개체는 한 줄을 여러 조각으로 나눈다
    return linefill.Para(runs(tp[0], tp[1]), runs(tp[-2], tp[-1]), hwpunit(segs[-1].get("horzsize")),
                         hwpunit(segs[0].get("horzpos")), align, char_break,
                         -indent if lines > 1 else None, bool(badge))


def _cell_skips(tc) -> tuple:
    """칸 안 문단 가운데 (직접 읽지 않을 문단 id, 글상자 속 문단 id)."""
    # 안쪽 표의 문단은 여기서 읽지 않는다 — tc.iter() 가 중첩 <tbl> 속 <p> 까지
    # 집어와 안쪽 내용이 바깥 셀 텍스트로 새어 들어간다.
    inner_ps = {id(x) for t in tc.iter() if local_name(t) == "tbl"
                for x in t.iter() if local_name(x) == "p"}
    # 각주·미주 속 문단도 셀 글이 아니다 — 주석 모음(foot·end)으로 이미 빠졌다. 머리말·꼬리말·메모는 본문에서 빼는 것이다 (para_pieces)
    inner_ps |= {id(x) for t in tc.iter() if local_name(t) in ("footNote", "endNote", "header", "footer") or _memo(t)
                 for x in t.iter() if local_name(x) == "p"}
    # 글상자 속 문단은 바깥 문단 재귀가 이미 셌다 — 직접 돌 때는 세지 않는다(수식 이중 집계)
    nested_ps = {id(x) for q in tc.iter() if local_name(q) == "p"
                 for x in q.iter() if x is not q and local_name(x) == "p"}
    return inner_ps, nested_ps


def _cell_para_kind(e, pieces, nested, lists) -> tuple:
    """칸 직속 문단의 (갈래, 줄 배치) — linefill.breaks."""
    if nested or len(pieces) > 1 or pieces and pieces[0][0] != "text":
        return ("other", None)      # 글상자 속 문단·개체가 든 문단 — 앞뒤 경계를 가리지 않는다
    if pieces and pieces[0][1][0].strip():
        return ("text", _fill(e, lists))
    return ("blank", None)


def _cell_object(piece, at, texts, pics, subs, notes):
    """칸 문단의 글 아닌 조각 — 그림은 pics 로, 중첩 표는 subs 로."""
    if piece[0] == "image":
        # 지침 3장 2절: 설명이 곤란한 자료도 **유형만이라도** 적는다
        # (예 ⠠⠄사진⠠⠄). 버리면 점자책에 존재 자체가 남지 않는다.
        # 시각 자료는 위아래 한 줄을 요구하므로 셀 안에 둘 수 없다 —
        # 표 제목을 표 위로 빼는 선례(3장 1절)를 따라 표 뒤로 뺀다.
        if pics is not None:
            pics.append(piece[1])
        tally(notes, "셀 안 그림 → 표 뒤 시각 자료 노드로 이동")
    elif piece[0] == "table":
        # 지침 3장 1절 3): 중첩 표는 바깥 1단계, 안쪽 2단계 테두리.
        # 예 3-8 은 안쪽 표를 바깥 테두리 안에 **별도 블록으로 쌓는다**.
        if subs is not None:   # 자리 [행, 칸, 앞 문단 수]
            subs.append(dict(piece[1], anchor=[*at, sum(1 for t in texts if t.strip())]))
        tally(notes, "중첩 표 — 안쪽 표로 보존 (2단계 테두리)")


def _cell_text(tc, at, ctx, pics=None, subs=None) -> str:
    """<tc> → 셀 글. 셀 안 문단 경계는 \n 으로 보존한다 (예 3-10·3-15: 셀 항목별 줄바꿈).
    셀 안 그림은 pics 로, 중첩 표는 자리 [행, 칸, 앞 문단 수] 를 달아 subs 로 (_table_rows 참고). at: 이 칸의 (행, 칸)."""
    texts = []
    inner_ps, nested_ps = _cell_skips(tc)
    notes, lists = ctx.notes, ctx.lists
    # 글상자 속 문단은 세지도 주석을 모으지도 않고 글머리·번호·차트 제목·주석 서식도 끈다 — 바깥 문단 재귀가 이미 했다
    quiet = replace(ctx, notes=None, lists={}, charts={}, fmt={}, foot=None, end=None)
    paras, heads = [], []   # 칸 직속 문단마다 (갈래, 줄 배치), 글 조각마다 그 문단 번호(첫 조각만)
    taken = set()           # 글자처럼 취급한 이름표 속 문단 — 둘레 문단 글 속 그 자리에 이미 들었다 (원문 차례)
    for e in tc.iter():
        if local_name(e) != "p" or id(e) in inner_ps or id(e) in taken:
            continue
        nested = id(e) in nested_ps
        # 셀 안 문단의 자동 글머리·번호 (본문 문단은 _para_items 가 붙인다)
        mark = "" if nested else _para_head(lists, e.get("paraPrIDRef"))[0]
        pieces = para_pieces(e, quiet if nested else ctx, labels="inline", taken=taken)
        paras.append(_cell_para_kind(e, pieces, nested, lists))
        k = len(paras) - 1
        for piece in pieces:
            if piece[0] != "text":
                _cell_object(piece, at, texts, pics, subs, notes)
                continue
            if mark:
                tally(notes, "자동 글머리·번호 복원 — 문단 속성(heading BULLET/NUMBER)")
            texts.append(mark + piece[1][0])
            heads.append(k)
            k = None
            mark = ""
    kinds = linefill.breaks(paras)
    kept = [(kinds[k] if k is not None else "", t) for k, t in zip(heads, texts) if t.strip()]
    return linefill.join([t for _, t in kept], [k for k, _ in kept[1:]]).strip()


def _frameless(tbl, lists) -> dict:
    """칸이 모두 보이는 선도 채움도 없는 표면 {"frameless": True}, 아니면 {} (hwp._frameless 와 같은 규칙).
    입력 편집용 투명 표 — 인쇄면에 상자가 없다 (1장 2절 5. 1): 글상자 형식은 테두리 있는 상자와 색·음영 채움 상자)."""
    noline = lists.get("noline") or set()
    cells = [tc for tr in tbl if local_name(tr) == "tr" for tc in tr if local_name(tc) == "tc"]
    return {"frameless": True} if cells and all(tc.get("borderFillIDRef") in noline for tc in cells) else {}


def _table_rows(tbl, ctx, pics=None, subs=None, diag=None):
    """<tbl> → [[셀텍스트, ...], ...] (행 우선). 셀 안 문단 경계는 \n으로 보존 —
    지침 예 3-10·3-15가 셀 안 글머리 항목을 항목마다 줄바꿈해 3칸에 적는다.
    병합 셀(cellSpan)은 값을 덮는 칸 전체에 전개 — 모든 행이 온전한 셀 세트가 되어
    풀어쓰기(행 대응)에서 상위 항목이 하위 행에 상속된다.
    diag: 왼쪽 위→오른쪽 아래 대각선 칸 [[행, 칸 번호]] 을 받는다."""
    grid, max_r, max_c = {}, 0, 0
    tl2br, spots = ctx.lists.get("tl2br") or set(), set()
    for tr in (e for e in tbl if local_name(e) == "tr"):  # 직속만 — 중첩 표 주소 충돌 방지
        for tc in (e for e in tr if local_name(e) == "tc"):
            addr = child(tc, "cellAddr")
            span = child(tc, "cellSpan")
            r = int(addr.get("rowAddr", "0")) if addr is not None else max_r
            c = int(addr.get("colAddr", "0")) if addr is not None else 0
            rs = int(span.get("rowSpan", "1")) if span is not None else 1
            cs = int(span.get("colSpan", "1")) if span is not None else 1
            text = _cell_text(tc, (r, c), ctx, pics, subs)
            put_cell(grid, r, c, rs, cs, text)   # 세로 병합은 행마다 전개 (행 단독 읽기)
            max_r, max_c = max(max_r, r + rs), max(max_c, c + cs)
            if tc.get("borderFillIDRef") in tl2br:
                spots.add((r, c))
    if diag is not None:
        diag += grid_cells(grid, spots)
    return grid_to_rows(grid, max_r, max_c)


def _section_setup(root, ctx):
    """구역 머리: 각주·미주 번호 서식(autoNumFormat)과 개요 번호 모양(secPr outlineShapeIDRef)을 문맥에."""
    for pr in (x for x in root.iter() if local_name(x) in ("footNotePr", "endNotePr")):
        f = child(pr, "autoNumFormat")
        if f is not None:
            ctx.fmt["foot" if local_name(pr) == "footNotePr" else "end"] = \
                (f.get("type", "DIGIT"), f.get("userChar", ""))
    sec = next((x for x in root.iter() if local_name(x) == "secPr"), None)
    ctx.lists["sec"] = sec.get("outlineShapeIDRef", "0") if sec is not None else "0"


_EXTENDED = ("LAST_PAGE", "OPTIONAL_PAGE")    # 확장 바탕쪽 — 마지막 쪽·임의 쪽 (BOTH·ODD·EVEN 은 쪽마다 깔린다)
# 바탕쪽에서 비교하는 개체, 본문에서 글줄 위치를 보는 개체 (_float_places) — 표와 그리기 개체 (hwp 의 TableControl·GShapeObjectControl)
_MASTER_OBJS = {"tbl", "pic", "container", "rect", "ellipse", "line", "arc", "polygon", "curve", "connectLine", "ole",
                "textart", "video"}


def _master_place(e) -> tuple:
    """바탕쪽 개체의 자리 — 종류·기준·정렬·위치·크기."""
    pos, sz = child(e, "pos"), child(e, "sz")
    get = lambda el, k: el.get(k) if el is not None else None
    return ((local_name(e),) + tuple(get(pos, k) for k in ("vertRelTo", "horzRelTo", "vertAlign", "horzAlign",
                                                           "vertOffset", "horzOffset"))
            + tuple(get(sz, k) for k in ("width", "height")))


def _master_items(z, hrefs, root, ctx) -> list:
    """구역 바탕쪽(secPr masterPage → masterpage*.xml) 가운데 확장 바탕쪽에만 놓인 개체(master_own)의 항목 — 구역 끝
    문단 뒤에 둔다. 그 밖의 바탕쪽 개체와 바탕쪽에 바로 적힌 글은 쪽 꾸밈이라 뺀다 (지침 밖 판단, hwp 와 같다)."""
    sec = next((x for x in root.iter() if local_name(x) == "secPr"), None)
    masters = []
    for ref in (m.get("idRef") for m in (sec if sec is not None else ()) if local_name(m) == "masterPage"):
        name = next((n for n in (hrefs.get(ref), f"Contents/{hrefs.get(ref)}", f"Contents/{ref}.xml")
                     if n in z.namelist()), None)          # href 는 꾸러미 뿌리 기준, 아니면 Contents 기준
        if name is None:
            continue
        mp = etree.fromstring(z.read(name))
        tally(ctx.notes, "머리말·꼬리말·바탕쪽 → 본문에서 뺌 (인쇄 쪽 꾸밈)")
        objs = [((run, e), _master_place(e)) for sub in mp if local_name(sub) == "subList" for p in _sub_paras(sub)
                for run in p if local_name(run) == "run" for e in run if local_name(e) in _MASTER_OBJS]
        masters.append((mp.get("type") in _EXTENDED, objs))
    out = []
    for run, e in master_own(masters):
        p = etree.Element("p")
        etree.SubElement(p, "run", charPrIDRef=run.get("charPrIDRef", "0")).append(e)
        got = _para_items(p, ctx)
        out += got + ctx.foot
        ctx.foot.clear()
        if got:
            tally(ctx.notes, "확장 바탕쪽(마지막 쪽·임의 쪽)에만 놓인 개체 → 딸린 문단 끝")
    return out


def _para_items(p, ctx, top=None, paper=None) -> list:
    """본문 문단 → 항목. 자동 글머리·번호는 첫 글 조각 앞에, 가운데 정렬은 글 조각마다. top: 문단 위 끝 (_para_top),
    paper: 종이 위 끝에서 본문 위 끝까지 (hwpx_pages.body_top).
    떠 있는 도형 이름표 조각은 문단 속성(글머리·번호, 개요 수준, 가운데 정렬)을 받지 않는다 — 문단 글의 것이다."""
    cen = ctx.centers.get(p.get("paraPrIDRef"), False)
    # 자동 글머리·번호·개요 번호 — 표 셀보다 먼저 세어야 번호가 문서 순서를 따른다
    mark, lv = _para_head(ctx.lists, p.get("paraPrIDRef"))
    out, floated = [], []
    for k, v in para_pieces(p, ctx, _float_places(p, top, paper), floated=floated):
        if any(v is x for x in floated):
            out.append((k, v, None))
            continue
        if k == "text" and mark:
            tally(ctx.notes, "자동 글머리·번호 복원 — 문단 속성(heading BULLET/NUMBER)")
            v, mark = (mark + v[0],) + tuple(v[1:]), ""
        # 가운데 정렬은 문단 속성이라 조각마다 붙인다 (지침 §4: 1단계 제목)
        if k == "text" and cen:
            v = (v[0], v[1], v[2], True)
        out.append((k, v, lv))
    return out


def _body_break(got, p, lists, brk) -> list:
    """본문 문단 항목 got 의 글 조각에 앞 경계 표지를 단다 (linefill.with_break) — 앞 본문 문단 끝 줄이 (거의) 차고 이 문단이
    들여 맞춰 시작해 앞 문장을 이어 적은 줄이면 FULL_BREAK (linefill.carries). 글 조각 하나뿐인 문단만 판정하고 개체가 든
    문단은 경계를 끊는다."""
    if not got:
        mark = brk.step("blank", None)
    elif len(got) == 1 and got[0][0] == "text":
        mark = brk.step("text", _fill(p, lists))
    else:
        brk.step("other", None)
        mark = ""
    if mark:
        k, v, lv = got[0]
        got = [(k, linefill.with_break(v, mark), lv)]
    return got


def _attach_bins(z, items, notes, images):
    """그림 파일 — BinData/<id>.*  (조판에는 쓰이지 않는다). 돌려주는 것은 그림 속 QR 을 읽을(qr.attach) [(그림 정보, 파일 이름)].
    images 면 바이트를 그림 정보에 싣는다 — 촉각 그림·대체 설명처럼 그림 자체를 받아야 하는 도구용.
    셀 안 그림도 같다 — 유형만 적힌 노드로는 그런 도구를 부를 수 없다."""
    bins = {n.rsplit("/", 1)[-1].rsplit(".", 1)[0]: n
            for n in z.namelist() if n.startswith("BinData/")}
    read = functools.cache(z.read)   # 한 그림을 여러 번 가리키는 파일이 메모리를 키우지 않게
    first, pics = {}, []

    @functools.cache
    def same(name):
        """내용이 같은 첫 파일 이름. 조각씩 끝까지 읽으므로 풀지 못하는 파일은 여기서 드러난다."""
        h = hashlib.sha256()
        with z.open(name) as f:
            while part := f.read(1 << 20):
                h.update(part)
        return first.setdefault(h.digest(), name)

    for v in iter_images(items):
        name = bins.get(v.get("bin"), "")
        ext = name.rsplit(".", 1)[-1].lower()
        if ext in MIMES:
            try:
                key = same(name)
                if images:
                    v["data"], v["mime"] = read(name), MIMES[ext]
            except Exception:   # 그림 파일 하나를 못 풀어도 글은 읽는다 — 깨진 압축·모르는 압축 방식·암호마다 예외가 다르다
                tally(notes, "그림 바이트 — 압축을 풀지 못함")
            else:
                if z.getinfo(name).file_size:
                    pics.append((v, key))
    return pics


@parse_errors("HWPX")
@plain_result(pua=False)   # 기호 글꼴 코드는 글자 모양마다 글꼴로 푼다(_t_text)
def extract(path, images=True):
    """HWPX 파일 → 추출 결과 {meta, items, notes} (parsing 「추출 결과」). images=False 면 그림 바이트(data·mime)를
    싣지 않는다 — 그림 속 QR 은 그때도 읽는다."""
    items = []  # (kind, payload, outline_level)
    notes: dict = {}   # 파서가 스스로 한 변환·삭제 (pipeline stages 용)
    with zipfile.ZipFile(path) as z:
        head = etree.parse(z.open("Contents/header.xml")).getroot()
        sizes, outlines, bolds, centers, lists = header_maps(head)
        # 꾸러미 목록(content.hpf) 항목 id → 파일 — 구역의 바탕쪽 참조(masterPage idRef)를 푼다
        hpf = etree.fromstring(z.read("Contents/content.hpf")) if "Contents/content.hpf" in z.namelist() else etree.Element("x")
        hrefs = {e.get("id"): e.get("href") for e in hpf.iter() if local_name(e) == "item"}
        # 번호순 — 글자순이면 section10 이 section2 앞에 온다
        secs = sorted((n for n in z.namelist()
                       if n.startswith("Contents/section") and n.endswith(".xml")),
                      key=lambda n: int(re.sub(r"\D", "", n) or 0))
        lists["outline"] = outlines  # 자동 글머리·번호 — 셀 안 문단(_table_rows)도 문맥으로 받는다
        # 각주는 문단마다 비우고, 미주는 문서 끝에
        ctx = Ctx(sizes, notes, bolds, centers, lists, foot=[], end=[],
               charts={n: _chart_title(z.read(n)) for n in z.namelist()
                       if n.startswith("Chart/") and not n.endswith("/")})   # 폴더 항목은 건너뜀
        marks = page_marks(z, head, secs, notes)
        roots = [etree.parse(z.open(s)).getroot() for s in secs]
        # 본문 색 — 글자 수가 가장 많은 색 (parsing.emphasis_kinds)
        counts = Counter()
        for root in roots:
            for run in (e for e in root.iter() if local_name(e) == "run"):
                counts[run.get("charPrIDRef")] += sum(len("".join("".join(t.itertext()).split()))
                                                      for t in run if local_name(t) == "t")
        sizes.emphasis = emphasis_kinds(sizes.styles, counts)
        for si, root in enumerate(roots):
            _section_setup(root, ctx)
            frames = Frames(items)
            paras = [c for c in root if local_name(c) == "p"]
            paper = body_top(root)
            brk = linefill.Breaks(body=True)   # 본문 문단 나눈 자리의 줄 배치 신호 (linefill.carries)
            for pi, p in enumerate(paras):
                got = _para_items(p, ctx, _para_top(paras[pi - 1] if pi else None, p), paper)
                got = _body_break(got, p, lists, brk)
                framed = p.get("paraPrIDRef") in lists["framed"]
                if not framed:
                    frames.close()
                # 쪽 경계는 이어지는 상자 안, 아니면 상자 밖 — 상자 첫머리에 두면 상자 제목·꾸밈 판정이 흔들린다
                frames.attach([("page", pages.item(n)) for n in (marks[si][pi] if marks else ())])
                if framed:
                    frames.para([(k, v) for k, v, _ in got])
                else:
                    items += got
                frames.attach([(k, v) for k, v, _ in ctx.foot])   # 각주: 주석이 위치한 본문 문단 바로 다음 (§8.1 6)
                ctx.foot.clear()
            frames.close()
            if marks and len(marks[si]) > len(paras):     # 문서 끝 표가 넘긴 쪽 — 마지막 문단과 그 표 뒤
                items += [("page", pages.item(n), None) for n in marks[si][-1]]
            items += _master_items(z, hrefs, root, ctx)
            # 미주 자리가 「구역 끝」이면 구역마다 낸다
            if any(local_name(x) == "placement" and x.get("place") == "END_OF_SECTION"
                   for pr in root.iter() if local_name(pr) == "endNotePr" for x in pr):
                items += ctx.end
                ctx.end.clear()
        items += ctx.end              # 미주: 원본과 같은 자리 — 문서 끝 (§8.1 8)
        qr.attach(_attach_bins(z, items, notes, images), z.open, notes)
    return {"meta": {"title": file_title(path)}, "items": items, "notes": notes}


def raw_counts(path) -> dict:
    """원본 구역 XML 안 표·그림 태그 수 {table, image} — 단계 검사의 「원본」 행(파서 출력과 대조).
    문단은 병합·목록화로 정상적으로 줄어 세지 않는다. 읽지 못하면 예외를 그대로 낸다."""
    return zip_tag_counts(path, "Contents/section", {"tbl": "table", "pic": "image"})

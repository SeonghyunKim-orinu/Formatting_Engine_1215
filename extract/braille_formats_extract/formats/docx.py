"""DOCX(OOXML) 파서 — Word 문서 → 추출 결과(items).

hwpx와 같은 zip+XML 구조라 같은 방식(zipfile + ElementTree, 로컬명 비교)으로 읽는다.
python-docx를 쓰지 않는 이유: 의존성이 늘고, 문서 순서대로 문단·표를 훑거나 이미지
관계(rels)를 푸는 일은 어차피 직접 해야 해서 이득이 작다. hwpx.py·hwp.py와 같은 방식이 낫다.

제목 판정·글머리·목록 묶기·빈칸 정규화는 body.build_body 공용 — HWPX·HWP와 규칙이 같아진다.
자동 글머리·번호 글은 docx 가 번호 정의(numbering)에서 직접 복원한다(listmarks.word_marker).
docx는 제목 신호가 hwpx보다 확실하다(outlineLvl 또는 Heading 스타일이 명시돼 크기 추정이 거의 불필요).

사용: src = docx.extract("문서.docx") — IR 은 document.parse 가 조립한다.
"""
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
import xml.etree.ElementTree as etree

from .. import linefill
from ..common import parse_errors, tally, zip_tag_counts
from ..equations.mathtex import escape_dollar
from ..listmarks import word_marker
from ..glyphs import depua
from ..parsing import attr, child, file_title, Frames, INLINE_PIC, MIMES, NOTE_REF, glyph_pic, local_name, settle_pics, table_payload, table_skeleton
from ..parsing import emphasis_kinds, emphasis_wrap, plain_result
from ..notes import note_items, note_number
from ..equations.omml import inline

# 스타일 이름에서 제목 단계: 영문 Word "Heading 3" / 한글판 "제목 3"
_HEADING_STYLE = re.compile(r"^(?:heading|제목)\s*(\d)", re.I)
_EMU_PT = 12700          # 914400 EMU = 1 inch = 72 pt
_DEFAULT_PT = 10.0


def _kids(el, name):
    """직속 자식만 (중첩 표·중첩 문단이 상위 것으로 새지 않게)."""
    return [c for c in el if local_name(c) == name]


def _first(el, name):
    return next((c for c in el.iter() if local_name(c) == name), None)


def _styles(z) -> tuple:
    """styles.xml 한 번 읽어 (크기맵, 기본pt, 이름맵, 번호맵, 서식맵)을 낸다 (_style_maps·_style_fmt)."""
    try:
        root = etree.parse(z.open("word/styles.xml")).getroot()
    except KeyError:
        return {}, _DEFAULT_PT, {}, {}, {}
    return (*_style_maps(root), _style_fmt(root))


def _style_maps(root) -> tuple:
    """styles.xml → (크기맵, 기본pt, 이름맵, 번호맵).

    번호맵이 필요한 이유: Word는 목록을 문단이 아니라 **스타일**에 걸어 두는 일이 흔하다
    (List Bullet 스타일 안에 numPr). 문단만 보면 글머리 정보가 통째로 사라진다."""
    sizes, names, nums, default = {}, {}, {}, _DEFAULT_PT
    dd = _first(root, "docDefaults")
    if dd is not None:
        sz = _first(dd, "sz")
        if sz is not None and attr(sz, "val", "").isdigit():
            default = int(attr(sz, "val")) / 2
    for st in root.iter():
        if local_name(st) != "style":
            continue
        sid = attr(st, "styleId")
        if not sid:
            continue
        sz = _first(st, "sz")
        if sz is not None and attr(sz, "val", "").isdigit():
            sizes[sid] = int(attr(sz, "val")) / 2
        nm = _first(st, "name")
        names[sid] = attr(nm, "val", sid) if nm is not None else sid
        npr = _first(st, "numPr")
        if npr is not None:
            nid, il = _first(npr, "numId"), _first(npr, "ilvl")
            if nid is not None:
                nums[sid] = (attr(nid, "val"), attr(il, "val", "0") if il is not None else "0")
    return sizes, default, names, nums


def _on(el) -> bool:
    """켜고 끄는 속성(w:b 등) — val 없으면 켬, 0·false·off 면 끔."""
    return attr(el, "val", "1") not in ("0", "false", "off")


def _bold_of(rpr):
    """rPr → 굵게 True/False, 지정 없으면 None. w:b 우선, 없으면 w:bCs."""
    if rpr is None:
        return None
    b = child(rpr, "b")
    if b is None:
        b = child(rpr, "bCs")
    return None if b is None else _on(b)


def _style_fmt(root) -> dict:
    """styles.xml → {styleId: (굵게, 가운데)} — basedOn 사슬까지 풀어서, 지정 없으면 None.
    키 None 은 기본 문단 스타일(pStyle 없는 문단). 가운데+굵게 제목 규칙(build_body)의
    신호다 — HWPX 는 charPr·paraPr 로, DOCX 는 이 서식맵으로 준다."""
    raw, default = {}, None
    for st in root.iter():
        if local_name(st) != "style" or not attr(st, "styleId"):
            continue
        sid = attr(st, "styleId")
        rpr = child(st, "rPr")
        ppr = child(st, "pPr")
        jc = child(ppr, "jc") if ppr is not None else None
        base = child(st, "basedOn")
        raw[sid] = (_bold_of(rpr), None if jc is None else attr(jc, "val") == "center",
                    attr(base, "val") if base is not None else None)
        if attr(st, "type") == "paragraph" and attr(st, "default") in ("1", "true", "on"):
            default = sid

    def resolve(sid, depth=0):
        b, c, base = raw.get(sid, (None, None, None))
        if base and depth < 10 and (b is None or c is None):
            bb, bc = resolve(base, depth + 1)
            b = bb if b is None else b
            c = bc if c is None else c
        return b, c
    out = {sid: resolve(sid) for sid in raw}   # 지정 없음은 None 으로 둔다(글자 스타일은 문단 스타일을 따름)
    out[None] = out.get(default, (None, None))
    return out


def _marks_of(rpr) -> tuple:
    """rPr → (밑줄 켬·끔, 글자 색), 지정 없으면 None. 색 auto 는 지정한 값이라 「auto」 그대로 둔다(스타일을 잇지 않는다)."""
    if rpr is None:
        return None, None
    u, c = child(rpr, "u"), child(rpr, "color")
    return (None if u is None else attr(u, "val", "single") not in ("none", "0", "false"),
            None if c is None else attr(c, "val"))


def _style_marks(z) -> dict:
    """styles.xml → {styleId: (밑줄, 글자 색)} — basedOn 사슬까지 풀어서, 지정 없으면 None."""
    try:
        root = etree.parse(z.open("word/styles.xml")).getroot()
    except KeyError:
        return {}
    raw = {}
    for st in root.iter():
        if local_name(st) == "style" and attr(st, "styleId"):
            base = child(st, "basedOn")
            raw[attr(st, "styleId")] = (*_marks_of(child(st, "rPr")), attr(base, "val") if base is not None else None)

    def resolve(sid, depth=0):
        u, c, base = raw.get(sid, (None, None, None))
        if base and depth < 10 and (u is None or c is None):
            bu, bc = resolve(base, depth + 1)
            u, c = bu if u is None else u, bc if c is None else c
        return u, c
    out = {sid: resolve(sid) for sid in raw}
    # 문단 스타일 없는 문단은 기본 문단 스타일을 따른다
    default = next((attr(st, "styleId") for st in root.iter() if local_name(st) == "style"
                    and attr(st, "type") == "paragraph" and attr(st, "default") in ("1", "true", "on")), None)
    out[None] = out.get(default, (None, None))
    dd = next((e for e in root.iter() if local_name(e) == "rPrDefault"), None)   # 문서 기본 글자 서식
    base = _marks_of(_first(dd, "rPr")) if dd is not None else (None, None)
    return {k: (u if u is not None else base[0], c if c is not None else base[1]) for k, (u, c) in out.items()}


def _pstyle(p):
    ppr = child(p, "pPr")
    ps = _first(ppr, "pStyle") if ppr is not None else None
    return attr(ps, "val") if ps is not None else None


def _run_mark(r, pstyle, marks) -> tuple:
    """글 조각의 (밑줄인가, 글자 색) — 직접 서식 → 글자 스타일 → 문단 스타일 순서. 색 auto·지정 없음은 None."""
    rpr = child(r, "rPr")
    under, color = _marks_of(rpr)
    rs = child(rpr, "rStyle") if rpr is not None else None
    for u, c in (marks.get(attr(rs, "val")) if rs is not None else (None, None), marks.get(pstyle, (None, None))):
        under, color = u if under is None else under, c if color is None else color
    return bool(under), None if color in (None, "auto") else color


def _emphasis_setup(z, body) -> tuple:
    """(스타일 밑줄·색, 글 조각 (밑줄, 색) → 강조 종류). 본문 색은 문서 글자 수가 가장 많은 색 (parsing.emphasis_kinds)."""
    marks, counts = _style_marks(z), Counter()
    for p in (e for e in body.iter() if local_name(e) == "p"):
        ps = _pstyle(p)
        for r in (e for e in p.iter() if local_name(e) == "r"):   # 감싸는 요소(_WRAPS) 안 글 조각까지
            counts[_run_mark(r, ps, marks)] += sum(len("".join("".join(t.itertext()).split()))
                                                   for t in r if local_name(t) == "t")
    return marks, emphasis_kinds({k: k for k in counts}, counts)


def _numbering(z) -> dict:
    """numbering.xml → {(numId, ilvl): (numFmt, lvlText, start)}. lvlText 는 기호 글꼴 코드를 푼 글.

    docx 목록은 글머리 기호가 텍스트에 없고 번호 정의로만 있다 — 그대로 두면 목록이
    평범한 문단으로 내려가 지침 2장 3절 5(글머리 항목)가 적용되지 않는다. 그래서
    정의에서 기호·번호 형식을 꺼내 문단 앞에 복원한다(지침 5-2: 기호는 원본대로)."""
    out = {}
    try:
        root = etree.parse(z.open("word/numbering.xml")).getroot()
    except KeyError:
        return out

    def levels(parent):
        lvls = {}
        for lv in _kids(parent, "lvl"):
            fmt, txt, st = _first(lv, "numFmt"), _first(lv, "lvlText"), _first(lv, "start")
            txt = attr(txt, "val", "") if txt is not None else ""
            # 글머리·번호 글의 기호는 수준 서식의 글꼴이 그린다. 번호 자리(%N, 홀수 조각)는 서식 부호라 풀지 않는다
            fonts = _run_fonts(child(lv, "rPr"))
            txt = "".join(x if i % 2 else depua(x, None, *fonts) for i, x in enumerate(re.split(r"(%[1-9])", txt)))
            lvls[attr(lv, "ilvl", "0")] = (
                attr(fmt, "val", "bullet") if fmt is not None else "bullet", txt,
                int(attr(st, "val", "1")) if st is not None and attr(st, "val", "").isdigit() else 1)
        return lvls
    abstract = {attr(an, "abstractNumId"): levels(an) for an in root if local_name(an) == "abstractNum"}
    for num in (e for e in root if local_name(e) == "num"):
        nid = attr(num, "numId")
        ref = _first(num, "abstractNumId")
        lvls = dict(abstract.get(attr(ref, "val") if ref is not None else None, {}))
        for ov in _kids(num, "lvlOverride"):      # 목록 인스턴스별 시작 번호·수준 재정의
            il = attr(ov, "ilvl", "0")
            so = _first(ov, "startOverride")
            lvls.update(levels(ov))
            if so is not None and il in lvls and attr(so, "val", "").isdigit():
                f, t, _ = lvls[il]
                lvls[il] = (f, t, int(attr(so, "val")))
        for ilvl, v in lvls.items():
            out[(nid, ilvl)] = v
    return out


# 문단 안 글 조각을 감싸는 요소 — 안으로 들어가 읽는다 (하이퍼링크·변경 추적 삽입·내용 컨트롤 등).
# 직속 w:r 만 읽으면 차례 하이퍼링크·내용 컨트롤 글이 사라진다.
_WRAPS = {"hyperlink", "ins", "moveTo", "smartTag", "sdt", "sdtContent", "fldSimple",
          "customXml", "bdo", "dir"}
# 글 조각 안 빈 요소 → 글자. 문단 안 강제 줄바꿈은 빈칸 한 칸 (hwpx._T_CHILD 와 같은 규칙,
# 점자는 줄을 다시 흘린다). 셀 안 항목 경계는 문단 경계(\n)만.
_R_CHILD = {"br": " ", "cr": " ", "tab": " ", "ptab": " ", "noBreakHyphen": "‑",
            "softHyphen": ""}


def _run_fonts(rpr) -> tuple:
    """글 조각 서식의 직접 글꼴 → (사용자 영역 글자를 그리는 hAnsi, ASCII·라틴-1 글자를 그리는 ascii) — depua 의 font·latin."""
    rf = child(rpr, "rFonts") if rpr is not None else None
    if rf is None:
        return None, None
    a, h = attr(rf, "ascii"), attr(rf, "hAnsi")
    return h or a, a or h


def _run_pt(rpr) -> float:
    """글 조각의 글자 크기(pt). 지정 없으면 0."""
    sz = _first(rpr, "sz") if rpr is not None else None
    return int(attr(sz, "val")) / 2 if sz is not None and attr(sz, "val", "").isdigit() else 0.0


def _run_bold(rpr, fmt):
    """글 조각이 굵은가 — 직접 서식 → 글자 스타일 → 문단 스타일 순서. fmt 가 없으면 None (보지 않는다)."""
    if fmt is None:
        return None
    bold = _bold_of(rpr)
    rs = child(rpr, "rStyle") if rpr is not None else None
    if bold is None and rs is not None:
        bold = fmt.get("rbold", {}).get(attr(rs, "val"))
    return fmt.get("pbold", False) if bold is None else bold


class _ParaText:
    """문단 하나를 읽는 동안의 상태 — 글 조각(buf), 가장 큰 글자(size), 그림(rels: 따로 낼 것, inl: 글 속 표지),
    weight: [굵은 글자 수, 전체 글자 수] — 빈칸 제외. 인자 뜻은 _para_text."""

    def __init__(self, p, notes, fn, fmt):
        self.notes, self.fn = notes, fn
        self.buf, self.size, self.rels, self.inl, self.weight = [], 0.0, [], [], [0, 0]
        self.emph = (fn or {}).get("emphasis")   # 밑줄·색 강조 (_emphasis_setup) — 하이퍼링크 안 글은 링크 꼴이라 보지 않는다
        self.pstyle = _pstyle(p) if self.emph else None
        self.fmt = fmt

    def walk(self, el, link=False):
        for r in el:
            n = local_name(r)
            if n in ("oMath", "oMathPara"):
                self.buf.append(" ".join(depua(inline(om, self.notes), self.notes) for om in
                                         ([r] if n == "oMath" else _kids(r, "oMath"))))
            elif n == "r":
                self.run(r, link)
            elif n in _WRAPS:
                self.walk(r, link or n == "hyperlink")   # sdt 는 sdtPr·sdtEndPr 를 지나 sdtContent 로 들어간다

    def run(self, r, link=False):
        rpr = child(r, "rPr")
        pt, bold, fonts = _run_pt(rpr), _run_bold(rpr, self.fmt), _run_fonts(rpr)
        for e in r:
            n = local_name(e)
            if n == "t":
                self.text(e, r, link, pt, bold, fonts)
            elif n in _R_CHILD:
                self.buf.append(_R_CHILD[n])
            elif n == "sym":
                self.sym(e)
            elif n in ("footnoteReference", "endnoteReference") and self.fn is not None:
                self.note_ref(e, "foot" if n == "footnoteReference" else "end")
            elif n in ("drawing", "pict"):
                self.pic(e, pt)
            elif n == "AlternateContent":
                self.alt(e, pt)

    def text(self, e, r, link, pt, bold, fonts):
        t = depua("".join(e.itertext()).replace("　", " "), self.notes, *fonts)
        emph = self.emph
        kinds = emph[1].get(_run_mark(r, self.pstyle, emph[0])) if emph and not link else None
        self.buf.append(emphasis_wrap(escape_dollar(t), kinds))   # 전각 빈칸 → 빈칸 (HWP·HWPX 와 같게), 글자 $ → \$
        self.size = max(self.size, pt)
        k = len("".join(t.split()))
        self.weight[1] += k
        self.weight[0] += k if bold else 0

    def sym(self, e):
        """기호 글꼴 글자 — w:font 가 그 코드를 그린다."""
        try:
            ch = chr(int(attr(e, "char", ""), 16))
        except ValueError:
            return
        self.buf.append(escape_dollar(depua(ch, self.notes, attr(e, "font"), symbol=True)))

    def note_ref(self, e, kind):
        mark = self.fn["marks"].get((kind, attr(e, "id")), "")
        self.buf.append(NOTE_REF + mark)
        self.fn["refs"].append((kind, attr(e, "id"), mark))

    def alt(self, e, pt):
        """같은 개체의 두 표현(Choice: DrawingML, Fallback: VML) — 첫 것만 읽는다(두 번 읽지 않게)."""
        alt = next((c for c in e if local_name(c) in ("Choice", "Fallback")), None)
        for c in (alt if alt is not None else []):
            if local_name(c) in ("drawing", "pict"):
                self.pic(c, pt)

    def pic(self, e, pt):
        # 글자처럼 놓인 글줄 크기 그림은 그 자리에 표지 — 앞뒤에 글이 있는지는 끝에서 본다
        if local_name(e) == "drawing" and _inline_pic(e) and glyph_pic(_pic_size(e), pt or _DEFAULT_PT):
            self.buf.append(INLINE_PIC)
            self.inl.append(e)
        else:
            self.rels.append(e)


def _para_text(p, notes=None, fn=None, fmt=None) -> tuple:
    """fmt: {"pbold": 문단 스타일 굵게, "rbold": {글자 스타일: 굵게}} 를 주면 글자가 모두
    굵은 문단인지 fmt["bold"] 에 적는다(가운데+굵게 제목 신호).
    문단 → (텍스트, 최대 글자 pt, [이미지 relId…]). 줄바꿈(w:br)은 빈칸 한 칸.
    Word 수식(m:oMath, 문단 수식은 m:oMathPara 안)은 글자 자리에 $LaTeX$.
    각주·미주 참조는 표시(⁎1)만 남기고 fn["refs"] 에 적는다 — 내용은 extract 가 문단 뒤·문서 끝에.
    감싸는 요소(_WRAPS) 안 글 조각도 읽고, 지운 글(w:del·w:moveFrom)은 읽지 않는다."""
    rd = _ParaText(p, notes, fn, fmt)
    rd.walk(p)
    if fmt is not None:
        fmt["bold"] = rd.weight[1] > 0 and rd.weight[0] == rd.weight[1]
    inl = rd.inl
    head, txt, tail = settle_pics("".join(rd.buf), inl)
    if len(inl) > len(head) + len(tail):
        tally(notes, "글 사이 그림(글자처럼 놓인 표시 기호) → 문단 안 그림 표지", len(inl) - len(head) - len(tail))
    return txt, rd.size, head + rd.rels + tail


def _inline_pic(el) -> bool:
    """글자처럼 놓인 그림(wp:inline)인가 — 글상자·차트가 아닌 그림(blip)."""
    return (any(local_name(c) == "inline" for c in el) and _txbx(el) is None
            and any(local_name(x) == "blip" for x in el.iter()))


def _pic_size(el) -> dict:
    """그림 개체의 높이(pt) — 표시 기호 크기 판정용."""
    ext = _first(el, "extent")
    return {"h": int(attr(ext, "cy", "0")) / _EMU_PT if ext is not None else None}


def _txbx(el):
    """그림 개체 안 글상자(w:txbxContent)의 문단들. 글상자가 아니면 None.
    읽지 않으면 글상자 글이 기록 없이 사라진다(그림 노드도 남지 않는다)."""
    box = next((x for x in el.iter() if local_name(x) == "txbxContent"), None)
    return None if box is None else [x for x in box.iter() if local_name(x) == "p"]


def _blocks(body):
    """본문 직속 블록 — 블록 내용 컨트롤(w:sdt, 차례 등)·customXml 안 문단·표도 본문 자리에서.
    직속 w:p·w:tbl 만 읽으면 sdt 로 감싼 차례 문단이 사라진다."""
    for el in body:
        if local_name(el) in ("sdt", "customXml"):
            yield from _blocks(next((c for c in el if local_name(c) == "sdtContent"), el))
        else:
            yield el


def _pic_info(el, rels, z) -> dict:
    """w:drawing / w:pict → {desc, name, w, h(pt), data, mime}. 대체 텍스트는 docPr/@descr."""
    docpr = _first(el, "docPr")
    desc = escape_dollar((attr(docpr, "descr") or "").strip()) if docpr is not None else ""
    name = (attr(docpr, "name") or "").strip() if docpr is not None else ""
    ext = _first(el, "extent")
    w = int(attr(ext, "cx", "0")) / _EMU_PT if ext is not None else None
    h = int(attr(ext, "cy", "0")) / _EMU_PT if ext is not None else None
    # blip(@r:embed) — DrawingML. VML(w:pict)은 v:imagedata(@r:id)
    rid = None
    for e in el.iter():
        rid = attr(e, "embed") or attr(e, "id") if local_name(e) in ("blip", "imagedata") else rid
        if rid:
            break
    info = {"desc": desc or None, "name": name or None, "w": w, "h": h}
    target = rels.get(rid)
    if target and z is not None:   # z 가 None 이면 그림 바이트를 읽지 않는다 (extract images=False)
        part = "word/" + target.lstrip("/") if not target.startswith("word/") else target
        try:
            data = z.read(part)
        except KeyError:
            return info
        mime = MIMES.get(part.rsplit(".", 1)[-1].lower())
        if mime:
            info["data"], info["mime"] = data, mime
    return info


_ALIGN = {"center": "center", "both": "justify", "distribute": "distribute", "right": "right", "end": "right"}
_CELL_MARGIN = 108       # Word 표 칸 왼쪽·오른쪽 기본 여백 (twip)


def _twips(el, *names) -> int:
    for n in names:
        v = attr(el, n, "") if el is not None else ""
        if v.lstrip("-").isdigit():
            return int(v)
    return 0


_UNIT_TWIPS = {"pt": 20, "in": 1440, "cm": 567, "mm": 56.7, "pc": 240, "pi": 240}   # Strict 문서는 길이에 단위를 붙인다


def _len_twips(v: str):
    """길이 값 → twip. Transitional 의 twip 숫자와 Strict 의 단위 붙은 값(18pt·0.25in)을 읽는다. 읽지 못하면 None."""
    if not v:
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return round(float(v[:-2]) * _UNIT_TWIPS[v[-2:]]) if v[-2:] in _UNIT_TWIPS else None
        except ValueError:
            return None


def _first_indent(ind):
    """w:ind → 본문 첫 줄 들여쓰기 twip (firstLine − hanging). 두 값이 다 없으면 None — 스타일 값을 쓴다."""
    if ind is None:
        return None
    first, hang = _len_twips(attr(ind, "firstLine", "")), _len_twips(attr(ind, "hanging", ""))
    return None if first is None and hang is None else (first or 0) - (hang or 0)


def _style_indents(z) -> dict:
    """styles.xml → {styleId: 첫 줄 들여쓰기 twip}. 스타일에 값이 없으면 basedOn 을 따라 올라가 처음 나온 값 (순환은 멈춤).
    문단 결과 first_indent 용 (12-28)."""
    try:
        root = etree.parse(z.open("word/styles.xml")).getroot()
    except KeyError:
        return {}
    own, based = {}, {}
    for st in root.iter():
        if local_name(st) != "style" or not attr(st, "styleId"):
            continue
        sid = attr(st, "styleId")
        ppr = child(st, "pPr")
        own[sid] = _first_indent(_first(ppr, "ind") if ppr is not None else None)
        b = child(st, "basedOn")
        based[sid] = attr(b, "val") if b is not None else None
    out = {}
    for sid in own:
        seen, cur = set(), sid
        while cur in own and cur not in seen and own[cur] is None:
            seen.add(cur)
            cur = based.get(cur)
        if cur in own and own[cur] is not None:
            out[sid] = own[cur]
    return out


def _para_indent(ppr, sid, doc):
    """문단의 본문 첫 줄 들여쓰기 twip — 문단 w:ind, 없으면 스타일(basedOn 따라). 모르면 None."""
    v = _first_indent(_first(ppr, "ind")) if ppr is not None else None
    return v if v is not None else doc.get("style_ind", {}).get(sid)


def _level(key):
    """목록 키 (numId, ilvl) → 단계 정수. 목록이 아니면 None."""
    if not key:
        return None
    try:
        return int(key[1])
    except (TypeError, ValueError):
        return 0


def _cell_width(tc, tbl, col, span) -> int:
    """칸 글 너비(twip) — 격자 열 너비 합(없으면 칸 너비 w:tcW)에서 칸 왼쪽·오른쪽 여백을 뺀다. 모르면 0."""
    grid = child(tbl, "tblGrid")
    cols = [_twips(g, "w") for g in grid if local_name(g) == "gridCol"] if grid is not None else []
    pr = child(tc, "tcPr")
    w = _first(pr, "tcW") if pr is not None else None
    full = sum(cols[col:col + span]) if len(cols) >= col + span else \
        _twips(w, "w") if w is not None and attr(w, "type", "dxa") == "dxa" else 0
    tpr = child(tbl, "tblPr")
    mar = [m for m in (_first(pr, "tcMar") if pr is not None else None,
                       _first(tpr, "tblCellMar") if tpr is not None else None) if m is not None]
    side = lambda *ks: next((_twips(_first(m, k), "w") for m in mar for k in ks if _first(m, k) is not None),
                            _CELL_MARGIN)
    return max(full - side("left", "start") - side("right", "end"), 0) if full else 0


def _fill(p, avail, styles):
    """칸 안 문단 → linefill.Para. Word 는 줄 배치를 저장하지 않아 칸 글 너비와 글자 크기로 줄을 나눠 본다 (linefill.wrap)."""
    ppr = child(p, "pPr")
    ps = _first(ppr, "pStyle") if ppr is not None else None
    sid = attr(ps, "val") if ps is not None else None
    sizes, default, fmt = styles
    base = sizes.get(sid, default) * 20
    runs = []

    def walk(el):
        for r in el:
            n = local_name(r)
            if n in _WRAPS:
                walk(r)
            elif n == "r":
                rpr = child(r, "rPr")
                sz, scale, sp = (_first(rpr, k) if rpr is not None else None for k in ("sz", "w", "spacing"))
                size = _twips(sz, "val") * 10 or base
                text = "".join("".join(e.itertext()) if local_name(e) == "t" else _R_CHILD.get(local_name(e), "")
                               for e in r)
                if text:
                    runs.append(linefill.Run(text, size, _twips(scale, "val") or 100, _twips(sp, "val") * 100 / size))
    walk(p)
    if not avail or not runs:
        return None
    ind = _first(ppr, "ind") if ppr is not None else None
    left, right = _twips(ind, "left", "start"), _twips(ind, "right", "end")
    first = _twips(ind, "firstLine") - _twips(ind, "hanging")
    jc = _first(ppr, "jc") if ppr is not None else None
    align = _ALIGN.get(attr(jc, "val"), "left") if jc is not None else \
        "center" if fmt.get(sid if sid in fmt else None, (None, None))[1] else "left"
    ww = _first(ppr, "wordWrap") if ppr is not None else None
    char_break = ww is not None and not _on(ww)
    width = avail - left - right
    head, tail = linefill.wrap(runs, width, first, char_break)
    return linefill.Para(head, tail, width, left + first, align, char_break)


@dataclass(frozen=True)
class _TableCtx:
    """표 문맥 — 표·칸을 읽는 함수가 함께 넘기는 문서 값. notes: 파서가 한 변환·삭제의 집계, fn: 주석·강조·칸 서식·목록
    모음(extract), rels·z: 그림 관계와 꾸러미(그림 바이트용). 주석 속 표는 notes 만 채운다(_note_body)."""
    notes: dict | None = None
    fn: dict | None = None
    rels: dict | None = None
    z: zipfile.ZipFile | None = None


def _cell_text(tc, ctx, pics, subs, avail, at) -> str:
    """셀 → 문단 경계를 \\n으로 보존한 텍스트 (hwpx._table_rows와 같은 규약).

    셀 안 그림과 중첩 표도 hwpx 와 같은 계약으로 건진다 — 직속 문단 글만 읽으면
    그림 관계·안쪽 표가 말없이 사라진다.
    그림은 pics 로(표 뒤 시각 자료 노드, 지침 3장 2절), 안쪽 표는 subs 로(2단계 테두리,
    3장 1절 3). pics 가 None 이면(주석 속 표: 그림 관계 파일이 따로라 못 읽는다) 손실로 센다.
    at: 이 칸의 [행, 칸 번호] — 안쪽 표에 자리 [행, 칸, 앞 문단 수] 를 단다 (hwpx·hwp 와 같은 계약).
    자리가 없으면 조판이 안쪽 표를 칸 글 뒤로 몰아 「ㄱ. 제목 ㄴ. 제목 표 표」 차례가 된다 (예 3-8)."""
    notes, fn = ctx.notes, ctx.fn
    out, heads, paras = [], [], []   # 칸 글 줄, 줄마다 그 문단 번호(첫 줄만), 칸 문단마다 (갈래, 줄 배치) — linefill.breaks
    styles = (fn or {}).get("styles") or ({}, _DEFAULT_PT, {})
    # 셀 안 블록 내용 컨트롤(w:sdt)·customXml 안 문단·표도 — 본문(_blocks)과 같은 순회.
    # 직속 w:p·w:tbl 만 읽으면 서식 칸 내용 컨트롤 글이 말없이 사라진다.
    for el in _blocks(tc):
        if local_name(el) == "p":
            t, _, drawings = _para_text(el, notes, fn)
            t = t.strip()
            # 칸 안 목록 글머리·번호도 본문(_para_items)처럼 번호 정의에서 복원한다 — 빠뜨리면 「•」 항목이 앞 줄에 붙는다
            # 제목 단계 문단은 본문처럼 붙이지도 세지도 않는다
            # ponytail: 줄 배치 어림(_fill)은 붙인 표지 너비를 모른다 — 칸 너비에 꼭 찬 목록 줄만 이음 갈래가 어긋날 수 있다
            key = _list_key(child(el, "pPr"), _pstyle(el), fn["list"]) \
                if t and fn and not _outline(el, fn["list"]["style_nm"]) else None
            if key:
                t = word_marker(fn["list"]["numbering"], key, fn["list"]["counters"]) + t
            paras.append(("other", None) if drawings else ("text", _fill(el, avail, styles)) if t else ("blank", None))
            if t:
                out.append(t)
                heads.append(len(paras) - 1)
            for d in drawings:
                tb = _txbx(d)
                if tb is not None:       # 셀 안 글상자 — 글은 셀 글로
                    got = [t for t in (_para_text(q, notes, fn)[0].strip() for q in tb) if t]
                    out.extend(got)
                    heads.extend([None] * len(got))
                    tally(notes, "글상자(Word) → 글")
                    continue
                if pics is None:
                    tally(notes, "주석 속 그림 손실 — 각주·미주 안 그림 미지원")
                    continue
                pics.append(_pic_info(d, ctx.rels or {}, ctx.z))
                tally(notes, "셀 안 그림 → 표 뒤 시각 자료 노드로 이동")
        elif local_name(el) == "tbl":
            paras.append(("other", None))
            _pics, _subs, _diag = ([], [], []) if pics is not None else (None, None, [])
            rows = _table_rows(el, ctx, _pics, _subs, _diag)
            if subs is not None:
                subs.append(table_payload(rows, pics=_pics or [], subs=_subs or [],
                                          src_xml=table_skeleton(el), diag=_diag, anchor=at + [len(out)]))
            tally(notes, "중첩 표 — 안쪽 표로 보존 (2단계 테두리)")
    kinds = linefill.breaks(paras)
    return linefill.join(out, [kinds[k] if k is not None else "" for k in heads[1:]])


def _tl2br(pr) -> bool:
    """칸 속성(tcPr)에 왼쪽 위→오른쪽 아래 대각선이 보이는가."""
    b = child(pr, "tcBorders") if pr is not None else None
    d = child(b, "tl2br") if b is not None else None
    return d is not None and attr(d, "val", "none").lower() not in _NO_LINE


def _table_rows(tbl, ctx, pics=None, subs=None, diag=None) -> list:
    """w:tbl → [[셀텍스트, …], …]. 병합 셀은 덮는 칸 전체에 값을 전개해
    모든 행이 온전한 셀 세트가 되게 한다(hwpx와 동일 — 풀어쓰기에서 상위 항목 상속).
    ctx: 표 문맥(_TableCtx). pics·subs: 셀 안 그림·중첩 표 모음 (_cell_text 참고).
    diag: 왼쪽 위→오른쪽 아래 대각선(tcBorders tl2br) 칸 [[행, 칸 번호]] 을 받는다."""
    rows, prev = [], {}
    spans, conts = [], []
    for tr in (e for e in _blocks(tbl) if local_name(e) == "tr"):   # 행 내용 컨트롤 안 행도
        row, wide, cont = [], [], []
        trpr = child(tr, "trPr")
        gb = child(trpr, "gridBefore") if trpr is not None else None
        # 격자 열 → 그 열을 덮는 칸의 값 (세로 병합 상속용). gridBefore 는 행 앞 빈 격자
        col, here = int(attr(gb, "val", "0")) if gb is not None and attr(gb, "val", "").isdigit() else 0, {}
        for tc in _blocks(tr):
            if local_name(tc) != "tc":
                continue
            pr = child(tc, "tcPr")
            gs = _first(pr, "gridSpan") if pr is not None else None
            span = int(attr(gs, "val", "1")) if gs is not None else 1
            vm = _first(pr, "vMerge") if pr is not None else None
            carried = vm is not None and attr(vm, "val", "continue") != "restart"
            if carried:
                # 세로 병합 — 같은 격자 열을 덮는 윗 칸 값 상속. 칸 순번으로 찾으면 앞에
                # 가로 병합(gridSpan)이 있을 때 엉뚱한 칸 값을 받는다.
                txt = prev.get(col, "")
            else:
                txt = _cell_text(tc, ctx, pics, subs, _cell_width(tc, tbl, col, span), [len(rows), len(row)])
            # 가로 병합은 값을 한 번만 싣고 너비만 기록한다 — hwpx·hwp 와 같은 규칙.
            # span 만큼 복제하면 점자에서 '소계 소계 소계'로 중복 낭독된다.
            if diag is not None and _tl2br(pr):
                diag.append([len(rows), len(row)])
            row.append(txt); wide.append(span); cont.append(carried)
            for c in range(col, col + span):
                here[c] = txt
            col += span
        rows.append(row); spans.append(wide); conts.append(cont)
        prev = here
    return rows, spans, conts


def _outline(p, style_of) -> int:
    """문단 → 제목 단계(1~). 본문이면 None.
    outlineLvl(0기준)이 확정 신호이고, 없으면 스타일 이름 Heading N / 제목 N."""
    ppr = child(p, "pPr")
    if ppr is None:
        return None
    ol = _first(ppr, "outlineLvl")
    if ol is not None and attr(ol, "val", "").isdigit():
        lv = int(attr(ol, "val")) + 1
        return lv if lv <= 9 else None      # 9=본문 수준 표시로 쓰는 문서가 있다
    sid = attr(_first(ppr, "pStyle"), "val") if _first(ppr, "pStyle") is not None else None
    if not sid:
        return None
    m = _HEADING_STYLE.match(style_of.get(sid, sid))
    if m:
        return int(m.group(1))
    return 1 if style_of.get(sid, sid).strip().lower() in ("title", "제목") else None


def _rels(z, part="document.xml") -> dict:
    """word/_rels/<part>.rels → {relId: target}. 이미지 바이트를 찾는 유일한 경로.
    관계는 부분마다 따로다 — 주석 속 그림은 footnotes.xml.rels·endnotes.xml.rels 에 있다."""
    out = {}
    try:
        root = etree.parse(z.open(f"word/_rels/{part}.rels")).getroot()
    except KeyError:
        return out
    for r in root:
        rid, target = attr(r, "Id"), attr(r, "Target")
        if rid and target:
            out[rid] = target
    return out


def _page_start(body) -> int:
    """원본 쪽 번호의 시작 값 — <w:sectPr><w:pgNumType w:start="N">. 없으면 1."""
    for sec in (e for e in body.iter() if local_name(e) == "sectPr"):
        t = _first(sec, "pgNumType")
        if t is not None and attr(t, "start"):
            try:
                return int(attr(t, "start"))
            except ValueError:
                pass
    return 1


def _page_break(el) -> bool:
    """이 문단 **앞**에서 쪽이 바뀌는가.

    Word 가 마지막 저장 때 실제로 끊은 자리를 <w:lastRenderedPageBreak> 로 남긴다
    (HWPX·HWP 는 한글 줄 배치로 같은 일을 한다 — pages 모듈).

    `lastRendered + 명시 + 1` 이 대체로 문서 쪽수(<Pages>)에 해당한다. 다만 마지막 저장 시점의
    값이라 그 뒤 편집으로 낡을 수 있다."""
    return any(_is_break(e) for e in el.iter())


def _is_break(e) -> bool:
    return local_name(e) == "lastRenderedPageBreak" or local_name(e) == "br" and attr(e, "type") == "page"


def _cell_breaks(el) -> tuple:
    """요소 안 쪽 나눔 → (글 앞 나눔 수, 모든 나눔 수). 글 앞 나눔은 그 요소가 새 쪽에서 시작했다는 흔적이다."""
    lead, n, text = 0, 0, False
    for e in el.iter():
        if _is_break(e):
            n += 1
            lead += not text
        elif local_name(e) == "t" and (e.text or "").strip():
            text = True
    return lead, n


def _starts_page(el) -> bool:
    """이 블록이 새 쪽 첫머리에서 시작하는가 — 글보다 앞에 쪽 나눔이 있다. 표는 첫 행 칸 가운데 하나라도."""
    if local_name(el) == "tbl":
        tr = next((e for e in _blocks(el) if local_name(e) == "tr"), None)
        return tr is not None and any(_cell_breaks(tc)[0] for tc in _blocks(tr) if local_name(tc) == "tc")
    return _cell_breaks(el)[0] > 0


def _table_pages(el) -> tuple:
    """표 안 쪽 나눔 → (표째 새 쪽에서 시작, 표 안에서 바뀐 쪽 수). 칸마다 쪽이 바뀐 자리에 흔적이 남으므로 행마다
    칸 안 나눔 수의 최댓값이 그 행에서 바뀐 쪽 수다. 첫 행이 글 앞에서 나뉘면 표째 새 쪽에서 시작한 것이라 셈에서 뺀다."""
    lead, k = _starts_page(el), 0
    for i, tr in enumerate(e for e in _blocks(el) if local_name(e) == "tr"):
        got = [_cell_breaks(tc) for tc in _blocks(tr) if local_name(tc) == "tc"]
        k += max((n - (a > 0 if i == 0 and lead else 0) for a, n in got), default=0)
    return lead, k


def _note_setup(z, root) -> dict:
    """각주·미주: 번호(참조 순서 + 서식)와 내용 요소. 참조가 없으면 빈 모음."""
    fmt = {"foot": "decimal", "end": "lowerRoman"}
    start = {"foot": 1, "end": 1}
    srcs = []
    try:
        srcs.append(etree.parse(z.open("word/settings.xml")).getroot())
    except KeyError:
        pass
    for src in srcs + [root]:          # 문서 구역 설정이 문서 기본을 덮는다
        for pr in src.iter():
            kind = {"footnotePr": "foot", "endnotePr": "end"}.get(local_name(pr))
            if kind:
                nf, ns = _first(pr, "numFmt"), _first(pr, "numStart")
                if nf is not None:
                    fmt[kind] = attr(nf, "val", fmt[kind])
                if ns is not None and attr(ns, "val", "").isdigit():
                    start[kind] = int(attr(ns, "val"))
    marks, seen = {}, {"foot": 0, "end": 0}
    for e in root.iter():
        kind = {"footnoteReference": "foot", "endnoteReference": "end"}.get(local_name(e))
        if kind and (kind, attr(e, "id")) not in marks:
            # customMarkFollows: 표시가 뒤따르는 글자 그대로 — 번호를 붙이지 않는다
            custom = attr(e, "customMarkFollows") in ("1", "true", "on")
            marks[(kind, attr(e, "id"))] = "" if custom else note_number(start[kind] + seen[kind], fmt[kind])
            seen[kind] += not custom
    bodies = {}
    for kind, part in (("foot", "word/footnotes.xml"), ("end", "word/endnotes.xml")):
        try:
            for nt in etree.parse(z.open(part)).getroot():
                bodies[(kind, attr(nt, "id"))] = nt
        except KeyError:
            pass
    return {"marks": marks, "bodies": bodies, "refs": [], "done": set(), "z": z,
            "rels": {k: _rels(z, f"{k}notes.xml") for k in ("foot", "end")}}


def _note_body(fn, kind, nid, mark, notes):
    """주석 하나 → build_body 항목. 내용 첫머리의 footnoteRef 는 글자를 내지 않으므로
    note_items 가 표시를 붙인다."""
    nt = fn["bodies"].get((kind, nid))
    fn["done"].add((kind, nid))
    pieces = []
    for el in (nt if nt is not None else []):
        if local_name(el) == "p":
            txt, pt, pics = _para_text(el, notes)
            if txt.strip():
                pieces.append(("text", (txt.strip(), pt or _DEFAULT_PT)))
            pieces += [("image", _pic_info(d, fn["rels"][kind], fn["z"])) for d in pics]
        elif local_name(el) == "tbl":
            pieces.append(("table", table_payload(_table_rows(el, _TableCtx(notes)), src_xml=table_skeleton(el))))
    return note_items(kind, mark, pieces, notes, literal=False)   # 내용에 번호 글자가 없다


_PAGE_NOTE = "원본 쪽 경계 — Word 렌더 흔적(lastRenderedPageBreak)"


def _page_items(el, doc, notes) -> list:
    """이 블록 앞에서 원본 쪽이 바뀌면 쪽 경계 항목 하나. 문단 중간에서 바뀐 쪽도 그 문단 앞에 둔다.
    표는 표째 새 쪽에서 시작할 때만 — 표 안에서 바뀐 쪽은 _table_tail 이 표 뒤에 둔다."""
    if not (_starts_page(el) if local_name(el) == "tbl" else _page_break(el)):
        return []
    doc["page"] += 1
    tally(notes, _PAGE_NOTE)
    return [("page", doc["page"], None)]


def _table_tail(el, doc, notes, top: int):
    """표 안에서 바뀐 쪽 → [첫 쪽, 끝 쪽, 표 앞 변경선 자리 또는 None], 없으면 None. top: 표째 새 쪽에서 시작한 표의
    변경선 자리. 다음 블록을 보고 _put_tail 이 둔다."""
    lead, k = _table_pages(el)
    if not k:
        return None
    first = doc["page"] + 1
    doc["page"] += k
    tally(notes, _PAGE_NOTE, k)
    return [first, doc["page"], top if lead else None]


def _put_tail(items, tail, ends: bool):
    """표 안에서 바뀐 쪽의 변경선. 표를 마친 뒤 한 줄로 적고, 둘 이상이면 범위다 (3장 1절 1. 7) (4) ②).
    표가 쪽 첫머리에서 시작해 쪽 끝까지 차면(ends: 다음 블록이 새 쪽 첫머리·문서 끝) 표 앞 변경선에 걸친 쪽 번호를
    함께 적는다 (7) (5))."""
    first, last, top = tail
    if ends and top is not None:
        items[top] = ("page", {"n": (items[top][1], last), "across": True}, None)
    else:
        items.append(("page", first if first == last else (first, last), None))


def _table_item(el, doc, fn, notes):
    """w:tbl → 표 항목 (셀 그림·안쪽 표 포함)."""
    _pics, _subs, _diag = [], [], []
    rows = _table_rows(el, _TableCtx(notes, fn, doc["rels"], doc["z"]), _pics, _subs, _diag)
    return ("table", table_payload(rows, pics=_pics, subs=_subs, src_xml=table_skeleton(el), diag=_diag), None)


_NO_LINE = ("none", "nil", "")
_NO_FILL = ("auto", "ffffff", "none", "")


def _framed(p) -> bool:
    """문단 테두리(w:pBdr 의 보이는 선)나 음영(w:shd 채움 색)이 있는 문단인가."""
    ppr = child(p, "pPr")
    if ppr is None:
        return False
    bdr, shd = child(ppr, "pBdr"), child(ppr, "shd")
    line = bdr is not None and any(attr(b, "val", "").lower() not in _NO_LINE for b in bdr)
    return line or (shd is not None and attr(shd, "fill", "").lower() not in _NO_FILL)


def _list_key(ppr, sid, doc):
    """문단의 목록 (numId, ilvl). 문단 numPr 이 없으면 스타일에 걸린 목록 (List Bullet 등). 없으면 None.
    numId 0 은 Word 의 「번호 없음」(스타일 번호도 끈다), 번호 정의에 없는 numId 는 Word 도 번호를 보이지 않는다 — 둘 다 None."""
    npr = _first(ppr, "numPr") if ppr is not None else None
    nid = _first(npr, "numId") if npr is not None else None
    if nid is not None:
        il = _first(npr, "ilvl")
        key = (attr(nid, "val"), attr(il, "val", "0") if il is not None else "0")
    else:
        key = doc["style_num"].get(sid) if sid else None
    return key if key and key[0] != "0" and any(k[0] == key[0] for k in doc["numbering"]) else None


def _para_items(el, doc, fn, notes) -> list:
    """w:p → 글 조각 항목, 그 뒤 문단 안 그림·글상자 항목."""
    ppr = child(el, "pPr")
    sid = None
    if ppr is not None and _first(ppr, "pStyle") is not None:
        sid = attr(_first(ppr, "pStyle"), "val")
    style_fmt = doc["style_fmt"]
    sbold, scenter = style_fmt.get(sid if sid in style_fmt else None, (None, None))
    fmt = {"pbold": bool(sbold), "rbold": doc["rbold"]}
    txt, pt, pics = _para_text(el, notes, fn, fmt)
    jc = child(ppr, "jc") if ppr is not None else None
    center = (attr(jc, "val") == "center") if jc is not None else bool(scenter)
    size = pt or doc["style_sz"].get(sid, doc["default_pt"])
    lv = _outline(el, doc["style_nm"])
    # 목록 번호·글머리 복원 — 제목에는 붙이지 않는다
    key = _list_key(ppr, sid, doc)
    if key and not lv and txt.strip():
        txt = word_marker(doc["numbering"], key, doc["counters"]) + txt.lstrip()
    out = []
    if txt.strip():
        # 굵게·가운데 — build_body 「가운데+굵게」 제목 규칙 신호 (HWPX 와 같은 계약)
        out.append(("text", (txt.strip(), size, fmt["bold"], center, False, "",   # 제목 추정·줄 배치 표지는 docx 가 내지 않음
                             _level(key), _para_indent(ppr, sid, doc)), lv))      # 목록 단계·첫 줄 들여쓰기 (TextItem)
    for pic in pics:
        tb = _txbx(pic)
        if tb is not None:   # 글상자 — 테두리 상자로 (지침 1장 2절 5)
            inner = [("text", (t.strip(), sz or size)) for t, sz, _ in
                     (_para_text(q, notes, fn) for q in tb) if t.strip()]
            if inner:
                out.append(("box", inner, None))
                tally(notes, "글상자(Word) → 글")
            continue
        out.append(("image", _pic_info(pic, doc["rels"], doc["z"]), None))
    return out


@parse_errors("DOCX")
# Word 선택 하이픈은 줄 끝에서만 보인다 (w:softHyphen 과 같음). 기호 글꼴 코드는 글 조각마다 글꼴로 푼다(_run_fonts)
@plain_result(shy="", pua=False)
def extract(path, images=True):
    """DOCX 파일 → 추출 결과 {meta, items, notes} (parsing 「추출 결과」).
    images=False 면 그림 바이트(data)를 읽지 않는다 — 한 그림을 여러 번 가리키는 파일이 메모리를 키우지 않게."""
    items = []      # (kind, payload, outline_level)
    notes: dict = {}   # 파서가 스스로 한 변환·삭제 (pipeline stages 용)
    with zipfile.ZipFile(path) as z:
        style_sz, default_pt, style_nm, style_num, style_fmt = _styles(z)
        doc = {"z": z, "style_sz": style_sz, "default_pt": default_pt, "style_nm": style_nm,
               "style_num": style_num, "style_fmt": style_fmt,
               "rbold": {k: v[0] for k, v in style_fmt.items() if k is not None},
               "numbering": _numbering(z), "rels": _rels(z),
               "counters": {}}   # 번호 목록 카운터 numId → {수준: 현재 번호}
        doc["style_ind"] = _style_indents(z)               # 스타일 첫 줄 들여쓰기 → 문단 결과 first_indent
        img_z = z if images else None   # doc·fn 의 z 는 그림 바이트를 읽을 때만 쓴다
        root = etree.parse(z.open("word/document.xml")).getroot()
        body = _first(root, "body")
        if body is None:
            raise ValueError("word/document.xml 에 body가 없습니다 — 손상된 DOCX")
        doc["page"] = _page_start(body)
        fn = _note_setup(z, root)
        fn["emphasis"] = _emphasis_setup(z, body)
        fn["styles"] = (style_sz, default_pt, style_fmt)   # 칸 안 줄 배치 어림 (_fill)
        fn["list"] = doc                                    # 칸 안 목록 번호 (_cell_text)
        doc["z"] = fn["z"] = img_z
        ends = []                      # 미주 — 원본과 같은 자리(문서 끝)에 (§8.1 8)
        frames = Frames(items)
        tail = None                    # 앞 표 안에서 바뀐 쪽 (_table_tail)
        for el in _blocks(body):
            n = local_name(el)
            if tail is not None and n in ("tbl", "p"):
                frames.close()
                _put_tail(items, tail, _starts_page(el))
                tail = None
            if n == "tbl":
                frames.close()
                items += _page_items(el, doc, notes)
                items.append(_table_item(el, doc, fn, notes))
                tail = _table_tail(el, doc, notes, len(items) - 2)
            elif n == "p" and _framed(el):
                frames.para([(k, v) for k, v, _ in _page_items(el, doc, notes) + _para_items(el, doc, fn, notes)])
            elif n == "p":
                frames.close()
                items += _page_items(el, doc, notes)
                items += _para_items(el, doc, fn, notes)
            # 각주: 주석이 위치한 본문 문단(표) 바로 다음 (§8.1 6)
            for kind, nid, mark in fn["refs"]:
                body_items = _note_body(fn, kind, nid, mark, notes)
                if kind == "foot":
                    frames.attach([(k, v) for k, v, _ in body_items])
                else:
                    ends.extend(body_items)
            fn["refs"].clear()
        frames.close()
        if tail is not None:
            _put_tail(items, tail, True)
        items += ends
        # 읽지 못한 참조는 주석 손실로 센다. 하이퍼링크·변경 추적·내용 컨트롤 안 참조는 _WRAPS 로
        # 읽으므로 남는 것은 그 밖 자리다(tally 열쇠 문구는 notes 출력 호환 때문에 그대로)
        lost = len(set(fn["marks"]) - fn["done"])
        if lost:
            tally(notes, "주석 손실 — 하이퍼링크 등 문단 직속 글 조각 밖 참조", lost)
    return {"meta": {"title": file_title(path)}, "items": items, "notes": notes}


def raw_counts(path) -> dict:
    """원본 본문 XML 안 표·그림 태그 수 {table, image} — 단계 검사의 「원본」 행(파서 출력과 대조).
    문단은 병합·목록화로 정상적으로 줄어 세지 않는다. 읽지 못하면 예외를 그대로 낸다."""
    return zip_tag_counts(path, "word/document", {"tbl": "table", "blip": "image"})

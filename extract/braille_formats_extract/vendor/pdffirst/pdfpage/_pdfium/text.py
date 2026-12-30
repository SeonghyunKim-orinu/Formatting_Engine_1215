"""글자층(pdfium) — text(dict·rawdict·words·blocks·text), trace(찍은 차례), search(찾기). 모양은 PyMuPDF 출력과 같다.

글자는 쪽 개체 순서(폼 XObject 재귀)로 모은다 — pdfium 글자 쪽(textpage)은 같은 줄의 개체를 x 순으로 다시 늘어놓아
찍은 차례와 다르다. 글자 쪽에서는 글자마다 유니코드·원점·느슨한 상자·색·글꼴만 빌리고 개체로 다시 묶는다.
pdfium 이 빠뜨리는 공백(겹친 공백, 공백만 든 개체, 생성 공백으로 바뀐 실제 공백)은 같은 개체 안의 자리로 되살린다.
글자 상자는 MuPDF 식: 원점에서 진행 방향으로 글리프 폭, 수직으로 글꼴 ascent~descent 를 글자 행렬로 옮긴 사각형."""
import ctypes
import math

import pypdfium2.raw as c

from ..geom import Rect
from . import _mat, rawpdf

_FORM, _TEXT, _IMAGE = c.FPDF_PAGEOBJ_FORM, c.FPDF_PAGEOBJ_TEXT, c.FPDF_PAGEOBJ_IMAGE

# MuPDF span flags
F_SUPER, F_ITALIC, F_SERIF, F_MONO, F_BOLD = 1, 2, 4, 8, 16


def _addr(o):
    return ctypes.cast(o, ctypes.c_void_p).value


def _objects(container, out, form=None):
    """쪽 개체 순서(폼 재귀)로 (종류, 개체, 폼 행렬) — 폼 행렬은 폼 안 개체 좌표를 쪽 PDF 좌표로 옮긴다."""
    for o in _mat.children(container, form):
        t = c.FPDFPageObj_GetType(o)
        if t == _FORM:
            _objects(o, out, _mat.mul(_mat.matrix(o), form or _mat.ID))
        elif t in (_TEXT, _IMAGE):
            out.append((t, o, form or _mat.ID))
    return out


# ---- 글꼴 ----

def _sfnt_bold(data):
    """내장 sfnt 글꼴의 굵기 표시(head.macStyle 또는 OS/2 fsSelection 의 굵게 비트, FreeType 과 같은 기준 — 굵기 숫자는 보지 않는다)."""
    if len(data) < 12 or data[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        return False
    n = int.from_bytes(data[4:6], "big")
    for i in range(n):
        e = 12 + 16 * i
        if e + 16 > len(data):
            break
        tag, off = data[e:e + 4], int.from_bytes(data[e + 8:e + 12], "big")
        if tag == b"head" and off + 46 <= len(data) and int.from_bytes(data[off + 44:off + 46], "big") & 1:
            return True
        if tag == b"OS/2" and off + 64 <= len(data):
            if int.from_bytes(data[off + 62:off + 64], "big") & 0x20:
                return True
    return False


def _cff_index(b, o):
    n = int.from_bytes(b[o:o + 2], "big")
    if n == 0:
        return [], o + 2
    sz = b[o + 2]
    offs = [int.from_bytes(b[o + 3 + i * sz:o + 3 + (i + 1) * sz], "big") for i in range(n + 1)]
    base = o + 2 + (n + 1) * sz
    return [b[base + offs[i]:base + offs[i + 1]] for i in range(n)], base + offs[-1]


def _cff_operand(d, i):
    """CFF DICT 피연산자 하나 → (값 | None, 다음 위치). 실수는 값을 읽지 않고 0 으로 둔다."""
    v = d[i]
    if v == 28:
        return int.from_bytes(d[i + 1:i + 3], "big", signed=True), i + 3
    if v == 29:
        return int.from_bytes(d[i + 1:i + 5], "big", signed=True), i + 5
    if v == 30:                                 # 실수: 끝 니블(F)까지 건너뜀
        i += 1
        while d[i] & 0xF != 0xF and d[i] >> 4 != 0xF:
            i += 1
        return 0, i + 1
    if 32 <= v <= 246:
        return v - 139, i + 1
    if 247 <= v <= 250:
        return (v - 247) * 256 + d[i + 1] + 108, i + 2
    if 251 <= v <= 254:
        return -(v - 251) * 256 - d[i + 1] - 108, i + 2
    return None, i + 1


def _cff_bold(data):
    """내장 CFF 글꼴 Top DICT 의 Weight 가 Bold·Black 인가(FreeType 의 CFF 굵게 표시와 같은 기준)."""
    try:
        _, o = _cff_index(data, data[2])
        tops, o = _cff_index(data, o)
        strs, _ = _cff_index(data, o)
        d, ops, i = tops[0], [], 0
        while i < len(d):
            v = d[i]
            if v > 21:
                x, i = _cff_operand(d, i)
                if x is not None:
                    ops.append(x)
            elif v == 4 and ops:                # Weight (문자열 번호)
                sid = ops[-1]
                std = {383: "Black", 384: "Bold"}    # CFF 표준 문자열 번호
                w = std.get(sid, "") if sid < 391 else strs[sid - 391].decode("latin-1")
                return w in ("Bold", "Black")
            else:
                i, ops = i + 1 + (v == 12), []
    except (IndexError, ValueError):
        pass
    return False


class _Font:
    __slots__ = ("name", "flags", "asc", "desc", "space", "handle", "type3")

    def __init__(self, f, name_hint):
        self.handle = f
        n = c.FPDFFont_GetBaseFontName(f, None, 0)
        buf = ctypes.create_string_buffer(max(n, 1))
        c.FPDFFont_GetBaseFontName(f, buf, n)
        raw = buf.raw[:max(n - 1, 0)]
        if len(name_hint) > len(raw):          # 글꼴 이름 바이트가 잘리는 경우 글자 쪽 글꼴 정보 쪽이 길다
            raw = name_hint
        name = raw.decode("latin-1")            # MuPDF 는 이름 바이트를 그대로 글자로 낸다
        if len(name) > 7 and name[6] == "+" and name[:6].isupper():
            name = name[7:]                     # 부분 글꼴 접두어
        self.name = name
        self.type3 = not name                   # BaseFont 없는 글꼴 = Type3
        fl = c.FPDFFont_GetFlags(f)
        a, d = ctypes.c_float(), ctypes.c_float()
        c.FPDFFont_GetAscent(f, ctypes.c_float(1.0), a)
        c.FPDFFont_GetDescent(f, ctypes.c_float(1.0), d)
        self.asc, self.desc = a.value, d.value
        if self.asc - self.desc <= 0:
            self.asc, self.desc = 0.8, -0.2
        # 굵기 값(FPDFFont_GetWeight)은 쓰지 않는다 — FontWeight 없는 글꼴은 StemV 로 어림해 가는 글꼴도 700 을 넘긴다.
        # ForceBold 표시도 쓰지 않는다 — 작은 크기에서 획을 두껍게 그리라는 힌트일 뿐 굵은 서체 표시가 아니다
        bold = "bold" in name.lower()
        if not bold and c.FPDFFont_GetIsEmbedded(f):
            size = ctypes.c_size_t()
            if c.FPDFFont_GetFontData(f, None, 0, ctypes.byref(size)) and size.value:
                data = (ctypes.c_uint8 * size.value)()
                if c.FPDFFont_GetFontData(f, data, size.value, ctypes.byref(size)):
                    data = bytes(data)
                    bold = _sfnt_bold(data) or (data[:1] == b"\x01" and _cff_bold(data))
        ang = ctypes.c_int()
        italic = bool(fl & 0x40) or (c.FPDFFont_GetItalicAngle(f, ctypes.byref(ang)) and ang.value != 0)
        # Type3 은 serif 표시를 하지 않는다(MuPDF 출력에서 관찰한 규칙)
        self.flags = ((F_SERIF if (fl & (2 | 4 | 32) or not fl) and not self.type3 else 0) | (F_MONO if fl & 1 else 0)
                      | (F_ITALIC if italic else 0) | (F_BOLD if bold else 0))
        w = ctypes.c_float()
        self.space = w.value if c.FPDFFont_GetGlyphWidth(f, 32, ctypes.c_float(1.0), ctypes.byref(w)) and w.value > 0 else 0.25


def _font(page, fonts, f, hint):
    fk = _addr(f)
    if fk not in fonts:
        fonts[fk] = _Font(f, hint)
        if fonts[fk].type3:
            # Type3 은 pdfium 이 이름(/Name)을 주지 않는다 — 글꼴끼리 가를 수 있게 문서 안에서 고유한 이름을 붙인다.
            # 키는 글꼴 핸들 주소: pdfium 은 글꼴 객체를 문서가 열린 동안 붙잡고 있다. 번호는 처음 읽은 순서
            t3 = page.parent.__dict__.setdefault("_type3_names", {})
            fonts[fk].name = t3.setdefault(fk, "Type3-%d" % len(t3))
    return fonts[fk]


def _font_hint(tp, i):
    n = c.FPDFText_GetFontInfo(tp, i, None, 0, None)
    if n <= 0:
        return b""
    buf = ctypes.create_string_buffer(n)
    c.FPDFText_GetFontInfo(tp, i, buf, n, None)
    return buf.raw[:n - 1]


# ---- 글자 모으기 ----

class _Ch:
    """글자 하나: c, 원점(쪽 좌표), 진행 방향 단위 벡터 dir, 위쪽 벡터 up(크기 포함), 폭 adv, 글꼴·크기·색·개체."""
    __slots__ = ("c", "ox", "oy", "dir", "up", "adv", "font", "size", "color", "obj", "idx", "_bbox", "ink")

    def bbox(self):
        if self._bbox is None:
            f, (dx, dy) = self.font, self.dir
            # 높이 방향은 진행 방향에 수직(기울임 성분은 버린다). 높이 배율은 글꼴 ascent-descent 가 1 이상이면
            # 글자 행렬의 세로 배율, 1 보다 작으면 글자 크기(MuPDF 출력에서 관찰한 규칙)
            px, py = dy, -dx                    # 쪽 좌표에서 위쪽 단위 벡터
            span = f.asc - f.desc
            h = abs(self.up[0] * px + self.up[1] * py) if span >= 0.9995 else self.size
            # 1 보다 작으면 ascent·descent 를 합이 1 이 되게 늘린다(상자 높이 = 글자 크기)
            asc, desc = (f.asc, f.desc) if span >= 0.9995 else (f.asc / span, f.desc / span)
            ux, uy = px * h, py * h
            pts = []
            for t in (0.0, self.adv):
                for h in (asc, desc):
                    pts.append((self.ox + dx * t + ux * h, self.oy + dy * t + uy * h))
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self._bbox = (min(xs), min(ys), max(xs), max(ys))
        return self._bbox


def _collect(page):
    """쪽 글자 정보 — {"objs": [(종류, 개체, 글자들)], "traced": 같은 꼴(겹친 글자 포함), "tp": 글자 쪽, "by_idx": {글자 쪽 색인: _Ch}}. 문서 객체에 마지막 쪽 하나만 둔다."""
    last = page.parent.__dict__.get("_pdfium_chars")
    if last and last[0] == page.number:
        return last[1]
    tp = page.raw.get_textpage()
    fonts = {}
    by_obj, by_idx = _textpage_chars(page, tp.raw, fonts)
    page_objs = _objects(page.raw.raw, [])
    show_of = _apply_shows(page, page_objs, by_obj, tp.raw)
    objs = _object_chars(page, page_objs, by_obj, by_idx, show_of, fonts)
    traced = [(k, o, list(x) if k == _TEXT and x else x) for k, o, x in objs]   # 그리기 기록은 겹친 글자도 낸다(MuPDF 와 같음)
    _drop_repeats(objs, by_idx)
    res = {"objs": objs, "traced": traced, "tp": tp, "by_idx": by_idx}
    page.parent.__dict__["_pdfium_chars"] = (page.number, res)
    return res


def _code_point(raw, i, n):
    """글자 쪽 i 번째 유니코드 값. 글자 쪽은 UTF-16 단위로 내므로 대리 쌍은 한 글자로 합치고, 앞 글자와 합친 낮은 대리 단위는 None."""
    u = c.FPDFText_GetUnicode(raw, i)
    if 0xDC00 <= u < 0xE000 and i and 0xD800 <= c.FPDFText_GetUnicode(raw, i - 1) < 0xDC00:
        return None
    if 0xD800 <= u < 0xDC00 and i + 1 < n and 0xDC00 <= (lo := c.FPDFText_GetUnicode(raw, i + 1)) < 0xE000:
        return 0x10000 + ((u - 0xD800) << 10) + (lo - 0xDC00)
    return u


def _textpage_chars(page, raw, fonts):
    """글자 쪽 글자 → ({개체 주소: [_Ch]}, {글자 쪽 색인: _Ch}). 생성 글자와 개체 없는 글자는 뺀다."""
    by_obj, by_idx = {}, {}
    n = c.FPDFText_CountChars(raw)
    bufs = (ctypes.c_double(), ctypes.c_double(), c.FS_MATRIX(), c.FS_RECTF(),
            [ctypes.c_double() for _ in range(4)], [ctypes.c_uint() for _ in range(4)])
    for i in range(n):
        o = c.FPDFText_GetTextObject(raw, i)
        u = _code_point(raw, i, n)
        if u is None or not o or c.FPDFText_IsGenerated(raw, i):
            continue
        ch = _textpage_char(page, raw, i, u, o, fonts, bufs)
        by_obj.setdefault(ch.obj, []).append(ch)
        by_idx[i] = ch
    return by_obj, by_idx


def _textpage_char(page, raw, i, u, o, fonts, bufs):
    """글자 쪽 i 번째 글자(유니코드 값 u, 개체 o) → _Ch. bufs: 글자마다 다시 쓰는 ctypes 칸."""
    ox, oy, m, rf, (il, ir, ib, it), rgba = bufs
    l, t = page.crop[0], page.crop[3]
    f = c.FPDFTextObj_GetFont(o)
    font = fonts.get(_addr(f)) or _font(page, fonts, f, _font_hint(raw, i))
    c.FPDFText_GetCharOrigin(raw, i, ox, oy)
    c.FPDFText_GetMatrix(raw, i, m)
    c.FPDFText_GetLooseCharBox(raw, i, rf)
    got_ink = c.FPDFText_GetCharBox(raw, i, il, ir, ib, it)
    c.FPDFText_GetFillColor(raw, i, *rgba)
    fs = c.FPDFText_GetFontSize(raw, i)
    # 쪽 좌표(y 아래로)의 진행·위쪽 벡터: 글자 행렬 (a b c d) 에 글꼴 크기를 곱하고 y 를 뒤집는다
    ax, ay, cx, cy = m.a * fs, -m.b * fs, m.c * fs, -m.d * fs
    hn = math.hypot(ax, ay) or 1.0
    ch = _Ch()
    # 짝 없는 대리 단위(유니코드 대응 없는 글꼴의 글자 코드)와 유니코드 범위 밖 값은 글자가 아니다
    ch.c, ch.ox, ch.oy = "\ufffd" if 0xD800 <= u < 0xE000 or u > 0x10FFFF else chr(u), ox.value - l, t - oy.value
    ch.dir = (ax / hn, ay / hn)
    ch.up = (cx, cy)                        # 글자 공간의 위쪽(+y) — 쪽 좌표에서는 y 가 줄어드는 쪽
    ch.size = fs * math.sqrt(abs(m.a * m.d - m.b * m.c))
    ch.font, ch.obj, ch.idx, ch._bbox = font, _addr(o), i, None
    # 글리프 윤곽 상자. Type3 은 pdfium 이 글꼴 행렬 전체 폭을 주므로 쓰지 않는다(글자 상자로 대신)
    ch.ink = (il.value - l, t - it.value, ir.value - l, t - ib.value) if got_ink and not font.type3 else None
    ch.color = (rgba[0].value << 16) | (rgba[1].value << 8) | rgba[2].value
    # 폭: 느슨한 상자의 모서리를 진행 방향에 투영한 최댓값(글리프 진행 폭)
    bx = (rf.left - l, t - rf.top, rf.right - l, t - rf.bottom)
    adv = max((px - ch.ox) * ch.dir[0] + (py - ch.oy) * ch.dir[1] for px in (bx[0], bx[2]) for py in (bx[1], bx[3]))
    ch.adv = max(adv, 0.0)
    if font.type3:
        # BaseFont 없는 글꼴(Type3)은 느슨한 상자가 글꼴 행렬 전체 폭이라 글꼴 폭 표에서 진행 폭을 읽는다
        w = ctypes.c_float()
        if c.FPDFFont_GetGlyphWidth(f, u, ctypes.c_float(1.0), ctypes.byref(w)) and w.value > 0:
            ch.adv = w.value * math.hypot(ax, ay)
    return ch


def _apply_shows(page, page_objs, by_obj, tp):
    """원본 글자 출력 명령으로 개체 글자를 채우거나(_fill) 겹친 공백을 되살린다(_restore_spaces). {개체 주소: 명령} 을 돌려준다."""
    texts = [o for k, o, _ in page_objs if k == _TEXT]
    shows = _page_shows(page)
    if shows is not None and len(shows) != len(texts):
        shows = None                            # 명령과 개체가 하나씩 맞지 않으면 원본 글자열을 쓰지 않는다
    show_of = {_addr(o): sh for o, sh in zip(texts, shows)} if shows else {}
    for o in texts:
        chs = by_obj.get(_addr(o))
        if chs and _usable(show_of.get(_addr(o))):
            by_obj[_addr(o)] = _fill(chs, show_of[_addr(o)])
        elif chs:
            _restore_spaces([o], by_obj, tp)
    return show_of


def _usable(sh):
    """원본 글자열을 쓸 수 있는 명령인가 — 글꼴을 읽었고 가로쓰기."""
    return sh is not None and sh.font_ok and not sh.vertical


def _object_chars(page, page_objs, by_obj, by_idx, show_of, fonts):
    """쪽 개체 순서대로 [(종류, 개체, 글자들 | 그림 상자)]. 잘려 안 보이는 글자 개체는 글자 없이, 글자 쪽에 글자가 없는 개체는 되살려 넣는다."""
    objs, recent, seen = [], [], []             # recent: 글자 있는 최근 개체 (상자, 글자), seen: 앞서 나온 글자
    for kind, o, fm in page_objs:
        if kind != _TEXT:
            objs.append((kind, o, _bounds(o, fm)))
            continue
        if fm == _mat.ID and _clipped_out(o):
            for ch in by_obj.get(_addr(o)) or []:
                by_idx.pop(ch.idx, None)
            objs.append((kind, o, []))
            continue
        chs = by_obj.get(_addr(o))
        if chs is None:
            chs = _lost_object(page, o, fm, fonts, show_of.get(_addr(o)), recent, seen)
        if chs:
            seen.extend(chs)
        b = _bounds(o, fm) if chs and (not recent or recent[-1][1] is not chs) else None
        if b:
            recent.append((b, chs))
        objs.append((kind, o, chs))
    return objs


def _lost_object(page, o, fm, fonts, sh, recent, seen):
    """글자 쪽에 글자가 없는 글자 개체의 글자. 폭 0 이면 공백만 든 개체, 아니면 앞 개체 베끼기나 덮은 글자 되살리기."""
    b = _bounds(o, fm)
    if not b:
        return []
    if b[2] - b[0] <= 0.01:
        chs = _space_object(page, o, fm, fonts)
        return (_from_show(chs[0], sh) or chs) if _usable(sh) else chs  # pdfium 이 글자를 하나도 못 낸 개체: 원본 글자열로
    chs = _copy_recent(b, recent, _addr(o))
    if chs is None:
        chs = _covered_glyph(page, o, fm, fonts, b, seen)
    # 앞 개체 베끼기·덮은 글자 되살리기는 버린 개체가 앞 글자의 겹쳐 찍기라는 짐작이다.
    # 원본 글자열이 그 짐작과 다르면(겹친 자리에 찍은 다른 글자) 원본 글자열로 짓는다.
    # 공백만 든 개체(밑줄 자리 등)는 원본 공백 수만큼
    if _usable(sh) and _show_differs(sh, chs):
        chs = _from_show(_space_object(page, o, fm, fonts)[0], sh) or chs
    return chs


def _copy_recent(b, recent, obj):
    """상자 b 와 크기가 같고 겹치는 최근 개체(나중 것부터 8개)의 글자를 옮겨 베낀다. 없으면 None."""
    for bs, src in reversed(recent[-8:]):
        if (abs((bs[2] - bs[0]) - (b[2] - b[0])) < 0.01 and abs((bs[3] - bs[1]) - (b[3] - b[1])) < 0.01
                and b[0] < bs[2] and bs[0] < b[2] and b[1] < bs[3] and bs[1] < b[3]):
            return _copy_object(src, bs, b, obj)
    return None


def _show_differs(sh, chs):
    """원본 글자열이 지은 글자와 다른가 — 글이 있으면 빈칸 빼고 견주고, 공백만 든 명령이면 지은 글자가 없을 때."""
    src = "".join(u or "" for u, _, _ in sh.items)
    if src.strip():
        return src.split() != "".join(ch.c for ch in chs).split()
    return not chs and all(u and u.isspace() for u, _, _ in sh.items)


def _drop_repeats(objs, by_idx):
    """그린 차례상 바로 앞 글자와 같은 글자가 거의 같은 자리(글자 크기의 _REPEAT 배 안)에 또 오면 버린다.
    굵게·그림자 흉내로 겹쳐 찍은 글자를 MuPDF 글자 쪽도 이 경우에만 하나로 친다(사이에 다른 글자가 끼면 둘 다 낸다).
    pdfium 이 버린 개체를 되살린 글자(_copy_object)가 여기서 걸러진다."""
    prev = None
    for kind, _, chs in objs:
        if kind != _TEXT or not chs:
            continue
        keep = []
        for ch in chs:
            if (prev is not None and ch.c == prev.c and not ch.c.isspace()
                    and math.hypot(ch.ox - prev.ox, ch.oy - prev.oy) < _REPEAT * ch.size):
                by_idx.pop(ch.idx, None)
                continue
            keep.append(ch)
            prev = ch
        chs[:] = keep


_REPEAT = 0.1                                   # MuPDF 글자 쪽이 같은 글자로 치는 원점 거리(글자 크기 대비)


def _space_like(prev, x, y, adv):
    s = _Ch()
    s.c, s.ox, s.oy, s.adv = " ", x, y, adv
    s.dir, s.up, s.size, s.font, s.color, s.obj, s.idx, s._bbox = prev.dir, prev.up, prev.size, prev.font, prev.color, prev.obj, None, None
    s.ink = None
    return s


def _obj_text(o, tp):
    n = c.FPDFTextObj_GetText(o, tp, None, 0)              # 바이트 수(끝 0 포함)
    if n <= 2:
        return ""
    buf = (ctypes.c_ushort * (n // 2 + 1))()
    c.FPDFTextObj_GetText(o, tp, buf, n)
    return bytes(buf)[:n - 2].decode("utf-16-le", "replace")


def rawpdf_file(page):
    """쪽이 든 문서의 원본 읽기(rawpdf.File) — 문서마다 파일을 한 번 읽어 둔다. 못 읽으면 None."""
    d = page.parent.__dict__
    if "_rawpdf" not in d:
        d["_rawpdf"] = rawpdf.open_path(page.parent.name) if page.parent.name is not None else None
    return d["_rawpdf"]


def _page_shows(page):
    """쪽의 글자 출력 명령(rawpdf), 못 읽으면 None."""
    f = rawpdf_file(page)
    return rawpdf.page_shows(f, page.number) if f else None


_HYPHENS = "-\u00ad\u2010\u2011\u2212\uff0d"  # pdfium 이 줄 끝에서 \x02 로 바꾸는 붙임표 꼴


def _fill(chs, sh):
    """pdfium 이 빠뜨린 글자(줄인 연속 공백, 생성 공백으로 바뀐 공백, 유니코드 대응을 못 읽은 글자)를 원본 글자열로 채운다.
    원본 글자열과 pdfium 글자를 차례로 맞대고, 맞은 글자를 기준점으로 글자 공간 위치를 쪽 좌표로 옮긴다.
    맞대기가 어긋나거나 기준점 위치가 원본 폭으로 계산한 자리와 다르면 pdfium 글자를 그대로 둔다."""
    items = []                                  # (글자 | None, 글자 공간 시작 위치 | None, 진행 폭)
    x = 0.0
    for u, gap, adv in sh.items:
        x = None if x is None else x + gap
        for k, ch in enumerate(u if u else [None]):    # 코드 하나가 글자 여럿(합자)이면 폭은 첫 글자에
            items.append((ch, x if k == 0 else None if x is None or adv is None else x + adv, (adv or 0.0) if k == 0 else 0.0))
        x = None if x is None or adv is None else x + adv
    j, anchors, missing, hyph = 0, [], [], []
    for k, (u, _, _) in enumerate(items):
        if j < len(chs) and (u is None or chs[j].c == u or chs[j].c == "\ufffd" or chs[j].c == "\x02" and u in _HYPHENS):
            if chs[j].c == "\x02" and u is not None and u in _HYPHENS:
                hyph.append((chs[j], u))       # pdfium 은 줄 끝 붙임표를 \x02 로 바꾼다
            anchors.append((k, chs[j]))
            j += 1
        elif u is None:
            return chs
        elif u.isprintable() or u.isspace() and u not in "\r\n":
            missing.append(k)
    if j == len(chs):
        for ch, u in hyph:
            ch.c = u
    if j != len(chs) or not missing or any(items[k][1] is None for k in missing) or any(items[k][1] is None for k, _ in anchors):
        return chs
    (k0, a0), (k1, a1) = anchors[0], anchors[-1]
    dx, dy = a0.dir
    if items[k1][1] - items[k0][1] > 1e-6:
        s = ((a1.ox - a0.ox) * dx + (a1.oy - a0.oy) * dy) / (items[k1][1] - items[k0][1])
    else:
        s = a0.size / sh.size if sh.size else 0.0
    if s <= 0:
        return chs
    at = lambda k: (a0.ox + dx * s * (items[k][1] - items[k0][1]), a0.oy + dy * s * (items[k][1] - items[k0][1]))
    for k, ch in anchors:
        px, py = at(k)
        if math.hypot(px - ch.ox, py - ch.oy) > max(0.5, 0.05 * ch.size):
            return chs                          # 원본 폭으로 계산한 자리와 pdfium 자리가 다르다
    nxt, miss = dict(anchors), set(missing)
    out, near = [], anchors[0][1]
    for k, (u, _, adv) in enumerate(items):
        if k in nxt:
            near = nxt[k]
            out.append(near)
        elif k in miss:
            px, py = at(k)
            n = _space_like(near, px, py, max(adv * s, 0.0))
            n.c = " " if u == "\t" else u      # 원본 탭 글자는 공백으로(MuPDF 출력에서 관찰한 규칙, 아래 단계는 탭을 목차 줄 신호로 본다)
            out.append(n)
    return out


def _from_show(t, sh):
    """글자 없는 개체의 글자를 원본 글자열로 짓는다 — t: 개체 원점·글꼴·방향을 가진 본보기 글자."""
    if not sh.size or any(u is None or adv is None for u, _, adv in sh.items):
        return None
    s, x, out = t.size / sh.size, 0.0, []
    dx, dy = t.dir
    for u, gap, adv in sh.items:
        x += gap
        for k, ch in enumerate(u):                  # 코드 하나가 글자 여럿(합자)이면 폭은 첫 글자에(_fill 과 같음)
            if ch.isprintable() or ch.isspace() and ch not in "\r\n":
                w = adv if k == 0 else 0.0
                n = _space_like(t, t.ox + dx * s * (x + (adv if k else 0.0)), t.oy + dy * s * (x + (adv if k else 0.0)), w * s)
                n.c = " " if ch == "\t" else ch
                out.append(n)
        x += adv
    return out


def _restore_spaces(objs, by_obj, tp):
    """pdfium 글자 쪽이 하나로 줄인 겹친 공백을 개체 글(FPDFTextObj_GetText)과 맞대어 되살린다.
    개체 글에는 pdfium 이 끼운 생성 공백도 섞여 있어(낱말 사이 간격) 실제 공백 옆에 붙은 공백만 되살린다."""
    for o in objs:
        chs = by_obj.get(_addr(o))
        if not chs or not any(ch.c == " " for ch in chs):
            continue
        full = _obj_text(o, tp)
        if full.count(" ") <= sum(1 for ch in chs if ch.c == " "):
            continue
        out, j, pend = [], 0, 0
        for u in full:
            if j < len(chs) and u == chs[j].c:
                if pend and (chs[j].c == " " or (out and out[-1].c == " ")):
                    out += _spaces(out[-1] if out else None, chs[j], pend)
                pend = 0
                out.append(chs[j])
                j += 1
            elif u == " ":
                pend += 1
        out += chs[j:]
        if pend and out and out[-1].c == " ":
            out += _spaces(out[-1], None, pend)
        by_obj[_addr(o)] = out


def _spaces(prev, nxt, n):
    base = prev or nxt
    spw = base.adv if base.c == " " and base.adv > 0 else base.font.space * base.size
    dx, dy = base.dir
    if prev is not None:
        x0, y0 = prev.ox + dx * prev.adv, prev.oy + dy * prev.adv
    else:
        x0, y0 = nxt.ox - dx * spw * n, nxt.oy - dy * spw * n
    return [_space_like(base, x0 + dx * spw * k, y0 + dy * spw * k, spw) for k in range(n)]


def _clipped_out(o):
    """잘라내기 경로 상자 밖에 통째로 놓인(그려지지 않는) 개체 — MuPDF 글자 쪽은 이런 글을 내지 않는다.
    경로 모양 대신 상자로 본다(상자와 겹치면 남김). 폼 안 개체는 경로 좌표계가 달라 보지 않는다."""
    cp = c.FPDFPageObj_GetClipPath(o)
    if not cp:
        return False
    xs, ys = [], []
    x, y = ctypes.c_float(), ctypes.c_float()
    for i in range(c.FPDFClipPath_CountPaths(cp)):
        for j in range(c.FPDFClipPath_CountPathSegments(cp, i)):
            c.FPDFPathSegment_GetPoint(c.FPDFClipPath_GetPathSegment(cp, i, j), x, y)
            xs.append(x.value)
            ys.append(y.value)
    b = _bounds(o, _mat.ID)
    if not xs or not b or b[2] - b[0] <= 0.01:
        return False
    return b[2] <= min(xs) or b[0] >= max(xs) or b[3] <= min(ys) or b[1] >= max(ys)


def _bounds(o, fm):
    """개체 상자(쪽 PDF 좌표 l, b, r, t) — FPDFPageObj_GetBounds 는 폼 안에서 폼 좌표라 폼 행렬로 옮긴다."""
    b = _mat.bounds(o)
    if b is None or fm == _mat.ID:
        return b
    pts = _mat.corners(fm, *b)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _copy_object(src, bsrc, b, obj):
    """pdfium 이 앞 개체와 겹친다고 버린 개체(굵게 흉내 낸 겹쳐 찍기, 촘촘한 점선 글자) — 크기가 같은 앞 개체 글자를
    상자 차이만큼 옮겨 되살린다."""
    dx, dy = b[0] - bsrc[0], -(b[3] - bsrc[3])
    out = []
    for ch in src:
        n = _Ch()
        for k in _Ch.__slots__:
            setattr(n, k, getattr(ch, k))
        n.ox, n.oy, n.obj, n.idx, n._bbox = ch.ox + dx, ch.oy + dy, obj, None, None
        n.ink = ch.ink and (ch.ink[0] + dx, ch.ink[1] + dy, ch.ink[2] + dx, ch.ink[3] + dy)
        out.append(n)
    return out


def _covered_glyph(page, o, fm, fonts, b, seen):
    """pdfium 글자 쪽은 앞 글자와 같은 글자가 그 상자 안에 또 찍히면 버린다(겹쳐 찍은 굵게 흉내 걸러내기).
    크기가 다른 같은 글리프(긴 분수선 안의 짧은 윗줄)도 버려지므로, 잉크 상자를 품는 앞 글자가 같은 글꼴에 하나뿐이면
    그 글자로 되살린다(원점은 개체 행렬, 진행 폭은 잉크 폭)."""
    s = _space_object(page, o, fm, fonts)[0]
    r = page.box(*b)
    hold = [ch for ch in seen if ch.font is s.font and not ch.c.isspace()
            and ch.bbox()[0] - 0.05 <= r.x0 and r.x1 <= ch.bbox()[2] + 0.05 and ch.bbox()[1] - 0.05 <= r.y0 and r.y1 <= ch.bbox()[3] + 0.05]
    if len({ch.c for ch in hold}) != 1:
        return []
    dx, dy = s.dir
    s.c, s.color, s.ink = hold[0].c, hold[0].color, tuple(r)
    s.adv = max(max((px - s.ox) * dx + (py - s.oy) * dy for px in (r.x0, r.x1) for py in (r.y0, r.y1)), 0.0)
    return [s]


def _space_object(page, o, fm, fonts):
    """글자 쪽에 글자가 없는 글자 개체 — 상자 폭이 0 이면 공백만 든 개체로 본다(공백 하나, 원점은 개체 행렬)."""
    f = c.FPDFTextObj_GetFont(o)
    fk = _addr(f)
    _font(page, fonts, f, b"")
    fs = ctypes.c_float()
    c.FPDFTextObj_GetFontSize(o, ctypes.byref(fs))
    a, b, c_, d, e, f_ = _mat.mul(_mat.matrix(o), fm)
    s = _Ch()
    s.c = " "
    s.ox, s.oy = page.to_page(e, f_)
    sc = math.hypot(a, b) or 1.0
    s.size = fs.value * math.sqrt(abs(a * d - b * c_))
    s.dir = (a / sc, -b / sc)
    s.up = (c_ * fs.value, -d * fs.value)
    s.font, s.obj, s.idx, s._bbox, s.ink = fonts[fk], _addr(o), None, None, None
    s.adv = s.font.space * s.size
    rgba = [ctypes.c_uint() for _ in range(4)]
    c.FPDFPageObj_GetFillColor(o, *rgba)
    s.color = (rgba[0].value << 16) | (rgba[1].value << 8) | rgba[2].value
    return [s]


# ---- 줄·span·블록 ----

def _keep(ch, clip):
    if clip is None:
        return True
    # 영역 포함 기준: 잉크가 있으면 윤곽 상자가 영역과 겹칠 때, 잉크 없는 글자(공백)는 원점이 영역 안일 때
    # (MuPDF 출력을 근사한 규칙, 경계에 걸친 공백은 다를 수 있다). 윤곽 상자를 모르는 글자는 글자 상자로 본다
    b = ch.ink or ch.bbox()
    if ch.c.isspace() or b[2] <= b[0] or b[3] <= b[1]:
        return clip.x0 < ch.ox < clip.x1 and clip.y0 < ch.oy < clip.y1
    return b[0] < clip.x1 and b[2] > clip.x0 and b[1] < clip.y1 and b[3] > clip.y0


def _continues(prev, ch):
    """ch 가 prev 와 같은 줄인가 — 진행 방향이 같고, 기준선 차이가 작고, 앞 글자 끝에서 너무 멀지 않다."""
    if abs(prev.dir[0] - ch.dir[0]) > 1e-3 or abs(prev.dir[1] - ch.dir[1]) > 1e-3:
        return False
    dx, dy = prev.dir
    ex, ey = prev.ox + dx * prev.adv, prev.oy + dy * prev.adv
    vx, vy = ch.ox - ex, ch.oy - ey
    along = vx * dx + vy * dy
    across = -vx * dy + vy * dx
    sz = max(prev.size, ch.size, 1e-3)
    # 공백 뒤라고 더 멀리 잇지 않는다(MuPDF 출력에서 관찰한 규칙)
    return -0.6 * sz < along < 0.75 * sz and abs(across) < 0.85 * sz


def _rect_union(bs):
    return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))


def _span_key(ch):
    return (ch.font.name, round(ch.size, 3), ch.font.flags, ch.color)


def _make_span(chs, raw):
    f = chs[0].font
    d = {"size": chs[0].size, "flags": f.flags, "bidi": 0, "char_flags": 16, "font": f.name, "color": chs[0].color,
         "alpha": 255, "ascender": f.asc, "descender": f.desc}
    if raw:
        d["chars"] = [{"origin": (ch.ox, ch.oy), "bbox": ch.bbox(), "synthetic": False, "c": ch.c} for ch in chs]
    else:
        d["text"] = "".join(ch.c for ch in chs)
        d["_chars"] = [(ch.c, ch.bbox()) for ch in chs]      # 낱말 상자용, 내보내기 전에 뺀다
    d["origin"] = (chs[0].ox, chs[0].oy)
    d["bbox"] = _rect_union([ch.bbox() for ch in chs])
    return d


def _same_block(blk, ln):
    """새 줄이 앞 블록에 이어지는가 — 바로 아래 줄(줄 간격 이내)이고 가로로 겹친다."""
    last = blk[-1]
    a, b = last[0], ln[0]
    if a.dir != b.dir:
        return False
    sz = max(a.size, b.size, 1e-3)
    dx, dy = a.dir
    vx, vy = b.ox - a.ox, b.oy - a.oy
    down = -vx * dy + vy * dx                   # 기준선에 수직, 아래로 +
    if not (0.3 * sz < down < 1.6 * sz):        # 줄 간격이 글자 크기 1.6 배를 넘으면 새 블록
        return False
    bb = _rect_union([ch.bbox() for ch in last])
    nb = _rect_union([ch.bbox() for ch in ln])
    return min(bb[2], nb[2]) - max(bb[0], nb[0]) > -sz


def _build(page, clip, images, raw):
    """dict/rawdict 블록 목록. 영역은 쪽 영역(CropBox)으로 한정한다 — 그 밖에 놓인 글자는 내지 않는다(MuPDF 와 같음)."""
    info = _collect(page)
    area = Rect(0, 0, page.cropbox.width, page.cropbox.height)
    clip = area if clip is None else Rect(clip) & area      # 영역을 줘도 쪽 밖 글자는 내지 않는다
    blocks = []
    cur, cur_obj = None, None                   # 글 블록(줄 목록)
    for kind, o, chs in info["objs"]:
        if kind == _IMAGE:
            if not images:
                continue
            if chs is None:                     # 그림 개체는 셋째 칸에 쪽 PDF 좌표 상자를 둔다
                continue
            r = page.box(*chs)
            if clip is not None and (r.x1 <= clip.x0 or r.x0 >= clip.x1 or r.y1 <= clip.y0 or r.y0 >= clip.y1):
                continue
            blocks.append({"type": 1, "bbox": tuple(r)})
            cur = None
            continue
        chs = [ch for ch in chs if _keep(ch, clip)]
        for ch in chs:
            if cur is not None and cur[-1] and _continues(cur[-1][-1], ch):
                cur[-1].append(ch)
            elif cur is not None and _same_block(cur, [ch]):
                cur.append([ch])
            else:
                cur = [[ch]]
                blocks.append(cur)
    out = []
    for b in blocks:
        if isinstance(b, dict):
            out.append(b)
            continue
        lines = []
        for ln in b:
            spans, run = [], [ln[0]]
            for ch in ln[1:]:
                if _span_key(ch) == _span_key(run[-1]):
                    run.append(ch)
                else:
                    spans.append(_make_span(run, raw))
                    run = [ch]
            spans.append(_make_span(run, raw))
            d = ln[0].dir
            lines.append({"spans": spans, "wmode": 0, "dir": (d[0], d[1]), "bbox": _rect_union([s["bbox"] for s in spans])})
        out.append({"number": len(out), "type": 0, "bbox": _rect_union([ln["bbox"] for ln in lines]), "lines": lines})
    return out


def _line_words(chs, bn, ln_no):
    """줄 글자 [(글자, 상자)] → 낱말 [(x0, y0, x1, y1, 낱말, 블록 번호, 줄 번호, 낱말 번호)]. 빈칸에서 가른다."""
    out, cur = [], []
    for ch_c, bb in chs + [(" ", None)]:
        if not ch_c.isspace():
            cur.append((ch_c, bb))
        elif cur:
            u = _rect_union([x[1] for x in cur])
            out.append((u[0], u[1], u[2], u[3], "".join(x[0] for x in cur), bn, ln_no, len(out)))
            cur = []
    return out


def _clip(clip):
    return Rect(clip) if clip is not None else None


def text(page, kind, clip, images):
    clip = _clip(clip)
    if kind in ("dict", "rawdict"):
        r = page.cropbox                        # MuPDF 는 회전 전 크기를 낸다
        blocks = _build(page, clip, images, kind == "rawdict")
        for b in blocks:
            for ln in b.get("lines", ()):
                for sp in ln["spans"]:
                    sp.pop("_chars", None)
        return {"width": r.width, "height": r.height, "blocks": blocks}
    blocks = [b for b in _build(page, clip, False, False) if b["type"] == 0]
    if kind == "words":
        return [w for bn, b in enumerate(blocks) for ln_no, ln in enumerate(b["lines"])
                for w in _line_words([x for sp in ln["spans"] for x in sp["_chars"]], bn, ln_no)]
    if kind == "blocks":
        return [(*b["bbox"], "".join("".join(sp["text"] for sp in ln["spans"]) + "\n" for ln in b["lines"]), n, 0)
                for n, b in enumerate(blocks)]
    if kind == "text":
        return "".join("".join(sp["text"] for sp in ln["spans"]) + "\n" for b in blocks for ln in b["lines"])
    raise ValueError(f"글자층 종류 {kind!r}")


# ---- 찍은 차례 ----

# 렌더링 모드 → MuPDF 찍기 종류(0 채움, 1 테두리, 3 보이지 않음). 채움+테두리는 두 번 찍은 것으로 낸다
_TRACE_TYPES = {0: (0,), 1: (1,), 2: (0, 1), 3: (3,), 4: (0,), 5: (1,), 6: (0, 1), 7: ()}


def trace(page):
    info = _collect(page)
    out = []
    lw = ctypes.c_float()
    for seqno, (kind, o, chs) in enumerate(info["traced"]):
        if kind != _TEXT or not chs:
            continue
        mode = c.FPDFTextObj_GetTextRenderMode(o)
        f = chs[0].font
        bb = _rect_union([ch.bbox() for ch in chs])
        chars = tuple((ord(ch.c), -1, (ch.ox, ch.oy), ch.bbox()) for ch in chs)
        for t in _TRACE_TYPES.get(mode, (0,)):
            width = None
            if t == 1:
                c.FPDFPageObj_GetStrokeWidth(o, ctypes.byref(lw))
                width = lw.value
            out.append({"dir": chs[0].dir, "font": f.name, "wmode": 0, "flags": f.flags, "ascender": f.asc,
                        "descender": f.desc, "colorspace": 3,
                        "color": tuple(((chs[0].color >> s) & 255) / 255 for s in (16, 8, 0)), "size": chs[0].size,
                        "opacity": 1.0, "linewidth": width, "spacewidth": f.space * chs[0].size, "type": t,
                        "bbox": bb, "layer": "", "seqno": seqno, "chars": chars})
    return out


# ---- 찾기 ----

def search(page, s):
    """쪽 글에서 s(대소문자 무시)가 나온 자리 — 찾은 글자들의 상자를 줄마다 하나로 합친다."""
    if not s:
        return []                               # 빈 글은 pdfium 찾기가 끝나지 않는다
    info = _collect(page)
    tp, by_idx = info["tp"].raw, info["by_idx"]
    q = (ctypes.c_ushort * (len(s.encode("utf-16-le")) // 2 + 1)).from_buffer_copy(s.encode("utf-16-le") + b"\0\0")
    h = c.FPDFText_FindStart(tp, q, 0, 0)
    out = []
    try:
        while c.FPDFText_FindNext(h):
            i0, n = c.FPDFText_GetSchResultIndex(h), c.FPDFText_GetSchCount(h)
            # pdfium 이 낱말 간격에 끼운 생성 글자 자리에서 사각형을 나눈다(MuPDF 도 간격마다 따로 낸다)
            run = []
            for i in range(i0, i0 + n + 1):
                ch = by_idx.get(i) if i < i0 + n else None
                if ch is not None and (not run or _continues(run[-1], ch)):
                    run.append(ch)
                    continue
                if run:
                    out.append(Rect(_rect_union([x.bbox() for x in run])))
                run = [ch] if ch is not None else []
    finally:
        c.FPDFText_FindClose(h)
    return out


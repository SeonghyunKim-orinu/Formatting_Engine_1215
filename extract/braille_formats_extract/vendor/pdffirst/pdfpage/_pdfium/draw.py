"""선 그림·그림·그린 차례·표 (pypdfium2). 돌려주는 모양은 PyMuPDF get_drawings·get_image_info·get_bboxlog·find_tables 와 같다.

쪽 개체를 그리는 순서(폼 XObject 는 안으로 들어가며)대로 훑고, 개체 행렬과 폼 행렬을 곱해 PDF 좌표로 바꾼 뒤
쪽 좌표(회전 전 CropBox, 왼쪽 위 원점)로 옮긴다."""
import ctypes
import hashlib

import numpy as np
import pypdfium2.raw as c

from ..geom import Point, Rect
from . import _mat, rawpdf
from .text import rawpdf_file


def _objects(page):
    """그리는 순서대로 [(종류, 개체, 쪽 행렬, 폼 행렬|None)] — 폼 안 개체는 폼 행렬을 곱한다. 쪽 캐시에 둔다."""
    cache = page.cache
    if "_drawobjs" in cache:
        return cache["_drawobjs"]
    out = []

    def walk(parent, form, fm):
        for o in _mat.children(parent, form):
            t = c.FPDFPageObj_GetType(o)
            m = _mat.mul(_mat.matrix(o), fm) if fm is not None else _mat.matrix(o)
            if t == c.FPDF_PAGEOBJ_FORM:
                walk(o, True, m)
            else:
                out.append((t, o, m, fm))

    walk(page.raw.raw, False, None)
    cache["_drawobjs"] = out
    return out


def _pt(page, m, x, y):
    return page.to_page(*_mat.apply(m, x, y))


def _color(get, o):
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    if not get(o, r, g, b, a):
        return None
    return (r.value / 255, g.value / 255, b.value / 255)


def _subpaths(page, o, m):
    """경로 개체 → 하위 경로 [(점 목록[(명령, 쪽 점)], 닫힘)]. 명령은 "m"·"l"·"c"(c 는 조절점 둘·끝점 세 점이 잇달아 온다)."""
    subs, cur = [], None
    for s in range(c.FPDFPath_CountSegments(o)):
        sg = c.FPDFPath_GetPathSegment(o, s)
        x, y = ctypes.c_float(), ctypes.c_float()
        c.FPDFPathSegment_GetPoint(sg, x, y)
        t = c.FPDFPathSegment_GetType(sg)
        p = Point(_pt(page, m, x.value, y.value))
        if t == c.FPDF_SEGMENT_MOVETO or cur is None:
            cur = [[("m", p)], False]
            subs.append(cur)
        else:
            cur[0].append(("c" if t == c.FPDF_SEGMENT_BEZIERTO else "l", p))
        if c.FPDFPathSegment_GetClose(sg):
            cur[1] = True
    return subs


def _rect_item(page, m, pts, closed):
    """re 연산자 꼴 하위 경로(닫힘, 가로·세로·가로·세로 네 변, 첫 변이 PDF 좌표에서 오른쪽으로) → ("re", Rect, 방향), 아니면 None.
    pdfium 은 re 를 이동 + 선 넷으로 풀어 두므로 그 꼴을 되찾는다. 손으로 그린 같은 꼴과는 가를 수 없다."""
    if not closed or [k for k, _ in pts] != ["m", "l", "l", "l", "l"]:      # pdfium 은 re 를 점 다섯으로 푼다
        return None
    q = [p for _, p in pts]
    if abs(q[4].x - q[0].x) > 1e-3 or abs(q[4].y - q[0].y) > 1e-3:
        return None
    q = q[:4]
    e = 1e-3
    if not (abs(q[0].y - q[1].y) < e and abs(q[1].x - q[2].x) < e and abs(q[2].y - q[3].y) < e and abs(q[3].x - q[0].x) < e):
        return None
    w, h = q[1].x - q[0].x, q[0].y - q[2].y          # 쪽 좌표는 y 가 아래로 — 위로 가는 높이로 바꾼다
    if w * (1 if m[0] >= 0 else -1) <= 0:            # 내용 흐름 좌표에서 폭이 양수인 것만(행렬이 x 를 뒤집으면 부호도)
        return None
    xs, ys = [p.x for p in q], [p.y for p in q]
    return ("re", Rect(min(xs), min(ys), max(xs), max(ys)), 1 if w * h >= 0 else -1)


def _items(page, o, m):
    """경로 개체 → (items, 점 경계 Rect, 닫힘 여부). 길이 없는 선분은 뺀다."""
    items, xs, ys, closed = [], [], [], False
    for pts, cl in _subpaths(page, o, m):
        for _, p in pts:
            xs.append(p.x)
            ys.append(p.y)
        r = _rect_item(page, m, pts, cl)
        if r:
            items.append(r)
            continue
        cur, start, k = pts[0][1], pts[0][1], 1
        while k < len(pts):
            cmd, p = pts[k]
            if cmd == "c" and k + 2 < len(pts):
                items.append(("c", cur, p, pts[k + 1][1], pts[k + 2][1]))
                cur = pts[k + 2][1]
                k += 3
                continue
            if (p.x, p.y) != (cur.x, cur.y):
                items.append(("l", cur, p))
            cur = p
            k += 1
        if cl:
            closed = True
            if (cur.x, cur.y) != (start.x, start.y):
                items.append(("l", cur, start))
    if not xs:
        return [], Rect(), False
    return items, Rect(min(xs), min(ys), max(xs), max(ys)), closed


def _mode(o):
    """경로 개체의 (채움 방식, 선 그림 여부) 값 — 채움 0 은 채우지 않음."""
    fm, st = ctypes.c_int(), ctypes.c_int()
    c.FPDFPath_GetDrawMode(o, ctypes.byref(fm), ctypes.byref(st))
    return fm.value, st.value


def _stroke_width(o, m):
    """선 굵기에 행렬 배율을 곱한 값."""
    w = ctypes.c_float()
    c.FPDFPageObj_GetStrokeWidth(o, ctypes.byref(w))
    return w.value * abs(m[0] * m[3] - m[1] * m[2]) ** 0.5


def drawings(page):
    out = []
    for seq, (t, o, m, _) in enumerate(_objects(page)):
        if t != c.FPDF_PAGEOBJ_PATH:
            continue
        fm, st = _mode(o)
        fill, stroke = fm != 0, bool(st)
        if not (fill or stroke):
            continue
        items, rect, closed = _items(page, o, m)
        if not items:
            continue
        out.append({"items": items, "rect": rect, "type": "fs" if fill and stroke else "f" if fill else "s",
                    "fill": _color(c.FPDFPageObj_GetFillColor, o) if fill else None,
                    "color": _color(c.FPDFPageObj_GetStrokeColor, o) if stroke else None,
                    "even_odd": fm == c.FPDF_FILLMODE_ALTERNATE if fill else None,
                    "closePath": closed, "seqno": seq, "layer": "",
                    "width": _stroke_width(o, m) if stroke else None})
    return out


def _box(page, m, x0, y0, x1, y1):
    """PDF 사각형 (x0, y0)-(x1, y1) 에 행렬 m 을 곱한 경계 → 쪽 좌표 Rect."""
    pts = [_pt(page, m, x, y) for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
    return Rect(min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _images(page):
    """쪽에 놓인 그림 [(개체, 쪽 사각형, 행렬)] — 그리는 순서. 식별 번호는 이 목록 차례 + 1."""
    return [(o, _box(page, m, 0, 0, 1, 1), m) for t, o, m, _ in _objects(page) if t == c.FPDF_PAGEOBJ_IMAGE]


def image_info(page, xrefs):
    out = []
    for k, (o, r, _) in enumerate(_images(page)):
        w, h = ctypes.c_uint(), ctypes.c_uint()
        c.FPDFImageObj_GetImagePixelSize(o, ctypes.byref(w), ctypes.byref(h))
        d = {"number": k, "bbox": tuple(r), "width": w.value, "height": h.value}
        if xrefs:
            d["xref"] = k + 1
        out.append(d)
    return out


def _pixels(o):
    """그림 개체를 풀어 낸 화소(색 공간·Decode 반영, 마스크 빼고)의 (해시, 한 색인지). 못 풀면 (원본 자료의 해시, None)."""
    h = hashlib.sha1()
    bm = c.FPDFImageObj_GetBitmap(o)
    if bm:
        try:
            w, ht, s = c.FPDFBitmap_GetWidth(bm), c.FPDFBitmap_GetHeight(bm), c.FPDFBitmap_GetStride(bm)
            fmt = c.FPDFBitmap_GetFormat(bm)
            px = {c.FPDFBitmap_Gray: 1, c.FPDFBitmap_BGR: 3}.get(fmt, 4)
            buf = ctypes.string_at(c.FPDFBitmap_GetBuffer(bm), s * ht)
            h.update(b"%d:" % fmt + (buf if w * px == s else b"".join(buf[y * s:y * s + w * px] for y in range(ht))))   # 줄 끝 채움은 뺀다
            a = np.frombuffer(buf, np.uint8).reshape(ht, s)[:, :w * px].reshape(ht, w, px)
            a = a[..., :3] if fmt == c.FPDFBitmap_BGRx else a                       # BGRx 넷째 바이트는 쓰지 않는 칸
            return h.hexdigest(), bool(w and ht and (a == a[0, 0]).all())
        finally:
            c.FPDFBitmap_Destroy(bm)
    n = c.FPDFImageObj_GetImageDataRaw(o, None, 0)
    buf = ctypes.create_string_buffer(n)
    c.FPDFImageObj_GetImageDataRaw(o, buf, n)
    h.update(b"raw:" + buf.raw)
    return h.hexdigest(), None


def image_objects(page, keys=True):
    """쪽 그림 개체 [{bbox, width, height, size, mask, smask, flat, blank, key}] — 그리는 순서. 그림 사전은 원본 읽기(rawpdf)의 찍은 명령과 차례로 맞댄다.
    size: 그려 낼 화소 크기(SMask·Mask 가 더 크면 그 크기), mask: 그림 마스크, smask: SMask·Mask 스트림으로 모양을 냄,
    flat: (smask 그림만) 풀어 낸 화소가 모두 한 색(못 풀면 None), blank: (smask 그림만) 마스크·오려 내기(clip)를 입혀 그리면 보이는 화소가
    없음(못 그리거나 바깥 폼이 키운 그림이면 False), key: 풀어 낸 화소와 마스크의 해시(같은 그림이면 같다, keys 일 때만).
    화소를 푸는 일이 무거워 key·flat 이 필요한 개체만 푼다.
    원본을 못 읽거나 명령 수가 개체 수와 다르면 pdfium 화소 크기·화소 해시만 쓴다(마스크 모름)."""
    f = rawpdf_file(page)
    raw = rawpdf.page_images(f, page.number) if f else None
    ims = _images(page)
    if raw is not None and len(raw) != len(ims):
        raw = None
    out = []
    for k, (o, r, m) in enumerate(ims):
        w, h = ctypes.c_uint(), ctypes.c_uint()
        c.FPDFImageObj_GetImagePixelSize(o, ctypes.byref(w), ctypes.byref(h))
        sm = raw[k]["smask"] if raw else None
        s = sm or (0, 0)
        key, flat = _pixels(o) if keys or sm else (None, None)
        d = {"bbox": tuple(r), "width": w.value, "height": h.value, "size": (max(w.value, s[0]), max(h.value, s[1])),
             "mask": bool(raw and raw[k]["mask"]), "smask": sm is not None, "flat": flat if sm else None,
             "blank": sm is not None and _blank(page, o, m)}
        if keys:
            d["key"] = key + (raw[k]["maskkey"] if raw else "")
        out.append(d)
    return out


def _blank(page, o, m):
    """그린 알파가 모두 0 인지. 바깥 폼이 키운 그림은 _alpha 가 쪽에 놓인 크기(행렬 m)보다 작게 그려 보이는 화소를 놓칠 수 있어 False."""
    own = _mat.matrix(o)
    if any(np.hypot(*m[i:i + 2]) > 1.01 * np.hypot(*own[i:i + 2]) for i in (0, 2)):    # 가로·세로 변 길이, 1% 는 곱셈 오차 여유
        return False
    a = _alpha(page, o)
    return a is not None and a.size > 0 and bool(a.max() == 0)


def image_rects(page):
    return [r for _, r, _ in _images(page)]


def _rendered(page, o):
    """그림 개체를 마스크·오려 내기(clip)를 입혀 그린 BGRA 화소(높이, 너비, 4). 못 그리면 None.
    개체 자신의 행렬 크기로 그리며 바깥 폼의 행렬·오려 내기는 반영하지 않는다."""
    bm = c.FPDFImageObj_GetRenderedBitmap(page.parent.pdf.raw, page.raw.raw, o)
    if not bm:
        return None
    try:
        if c.FPDFBitmap_GetFormat(bm) != c.FPDFBitmap_BGRA:
            return None
        w, h, s = c.FPDFBitmap_GetWidth(bm), c.FPDFBitmap_GetHeight(bm), c.FPDFBitmap_GetStride(bm)
        return np.frombuffer(ctypes.string_at(c.FPDFBitmap_GetBuffer(bm), s * h), np.uint8).reshape(h, s)[:, :w * 4].reshape(h, w, 4)
    finally:
        c.FPDFBitmap_Destroy(bm)


def _alpha(page, o):
    """그림 개체를 그린 알파 화소(높이, 너비). 못 그리면 None."""
    a = _rendered(page, o)
    return None if a is None else a[..., 3]


def _ink(page, k):
    """k 번째 그림(image_rects 차례)을 그린 화소 중 흰색이 아닌 것의 가운데 (x, y) 배열(쪽 좌표). 없거나, 화소와 쪽 좌표가 맞지 않는
    그림(돌린 쪽, 폼이 크기·방향을 바꾼 그림)이거나, 못 그리면 None."""
    o, r, m = _images(page)[k]
    if page.rotation or not np.allclose(m[:4], _mat.matrix(o)[:4], rtol=0.01, atol=0.01):
        return None
    a = _rendered(page, o)
    if a is None or abs(a.shape[1] - r.width) > 1 or abs(a.shape[0] - r.height) > 1:
        return None
    ink = (a[..., 3] > 0) & (a[..., :3].min(axis=2) < 255)
    if not ink.any():
        return None
    y, x = np.nonzero(ink)
    return r.x0 + (x + 0.5) * r.width / a.shape[1], r.y0 + (y + 0.5) * r.height / a.shape[0]


def ink_span(page, k):
    """k 번째 그림에서 흰색 아닌 화소가 있는 높이 범위 (y0, y1). 모르면 None."""
    p = _ink(page, k)
    return None if p is None else (float(p[1].min()), float(p[1].max()))


def ink_within(page, k, boxes):
    """k 번째 그림의 흰색 아닌 화소가 있고 모두 boxes(쪽 좌표) 안인지. 화소 하나가 1pt 라 사방 1pt 여유를 둔다."""
    p = _ink(page, k)
    if p is None:
        return False
    x, y = p
    out = np.ones(len(x), bool)
    for b in boxes:
        out &= (x < b[0] - 1) | (x > b[2] + 1) | (y < b[1] - 1) | (y > b[3] + 1)
    return not out.any()


def opaque_image(page, xref):
    """투명 마스크로 비치는 데가 없는지 — pdfium 은 그림 사전을 내주지 않으므로 마스크를 입혀 그린 그림의 알파로 본다.
    가장자리 한 화소는 놓인 자리의 안티에일리어싱이라 뺀다."""
    ims = _images(page)
    if not 1 <= xref <= len(ims):
        return False
    a = _alpha(page, ims[xref - 1][0])
    if a is None:
        return True
    h, w = a.shape
    m = ims[xref - 1][2]
    if abs(m[1]) > 1e-6 or abs(m[2]) > 1e-6:    # 기울여 놓은 그림은 경계 상자 모서리가 비므로 가운데 절반만 본다
        a = a[h // 4:h - h // 4, w // 4:w - w // 4]
    elif w >= 3 and h >= 3:
        a = a[1:-1, 1:-1]
    return bool(a.size == 0 or a.min() == 255)


def _bounds(page, o, fm):
    """개체 경계(선 굵기 포함) → 쪽 좌표. 폼 안 개체의 경계는 폼 좌표라 폼 행렬을 곱한다."""
    b = _mat.bounds(o)
    return None if b is None else _box(page, fm or _mat.ID, *b)


def _path_log(page, o, m):
    """경로 개체의 그린 차례 — 채움은 점 경계, 선은 굵기 절반만큼 넓힌 경계."""
    fm, st = _mode(o)
    if not (fm or st):
        return []
    items, rect, _ = _items(page, o, m)
    if not items:
        return []
    out = [("fill-path", tuple(rect))] if fm else []
    if st:
        hw = _stroke_width(o, m) / 2
        out.append(("stroke-path", tuple(rect + (-hw, -hw, hw, hw))))
    return out


def paint_log(page):
    out = []
    for t, o, m, fm in _objects(page):
        if t == c.FPDF_PAGEOBJ_TEXT:
            mode = c.FPDFTextObj_GetTextRenderMode(o) % 4
            kinds = {0: ["fill-text"], 1: ["stroke-text"], 2: ["fill-text", "stroke-text"], 3: ["ignore-text"]}[mode]
            r = _bounds(page, o, fm)              # 글자 상자 경계에 사방 1pt 여유(그린 차례 기록의 글 칸 크기)
            out += [(k, tuple(r + (-1, -1, 1, 1))) for k in kinds] if r else []
        elif t == c.FPDF_PAGEOBJ_IMAGE:
            out.append(("fill-image", tuple(_box(page, m, 0, 0, 1, 1))))
        elif t == c.FPDF_PAGEOBJ_SHADING:
            r = _bounds(page, o, fm)
            out += [("fill-shade", tuple(r))] if r else []
        elif t == c.FPDF_PAGEOBJ_PATH:
            out += _path_log(page, o, m)
    return out


def _chars(page):
    """표 칸 글용 글자 [(글자, 상자)] — 같은 엔진 글자층. 칸 글을 처음 꺼낼 때 한 번 읽는다."""
    got = []

    def get():
        if not got:
            from .. import text
            got.append([(ch["c"], tuple(ch["bbox"])) for b in text(page, "rawdict")["blocks"] for ln in b.get("lines", [])
                        for sp in ln["spans"] for ch in sp["chars"]])
        return got[0]
    return get


def tables(page, clip=None):
    from .. import drawings
    from .tablefind import find
    return find(drawings(page), _chars(page), (0, 0, page.cropbox.width, page.cropbox.height),   # 선 그림과 같은 회전 전 좌표
                tuple(clip) if clip is not None else None)

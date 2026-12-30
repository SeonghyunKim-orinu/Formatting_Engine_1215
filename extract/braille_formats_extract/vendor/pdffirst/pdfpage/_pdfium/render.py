"""pdfium 쪽 그림 — 쪽·영역 그림(pixmap)과 글자 하나 본보기(glyph_pixmap).

크기·자리는 MuPDF 그림과 같게 맞춘다: 영역은 회전을 반영한 쪽 좌표(page.rect 기준)로 받아 쪽과 겹친 부분만 그리고,
배율을 곱한 영역을 바깥쪽으로 정수 화소에 맞춘다(경계가 정수에 0.001 안쪽으로 붙으면 그 정수로 본다, 단정밀도 셈).
화소 격자는 쪽 왼쪽 위를 원점으로 한 정수 격자라 같은 영역이면 화소가 같은 자리에 놓인다. 알파는 없다."""
import ctypes
import io

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as R

from . import _mat

_EPS = 0.001
_FLAGS = R.FPDF_ANNOT | R.FPDF_REVERSE_BYTE_ORDER          # 주석까지 그리고 RGB 차례로 받는다


class Pix:
    """그림 — width·height·n(채널 수)·samples(행 우선, 채널 섞임)·pixel(x, y)·save(path)(PNG)."""

    def __init__(self, arr):
        arr = np.ascontiguousarray(arr, dtype=np.uint8)
        self._a = arr if arr.ndim == 3 else arr[:, :, None]
        self.height, self.width, self.n = self._a.shape
        self.samples = self._a.tobytes()
        self.alpha = 0

    @property
    def stride(self):
        return self.width * self.n

    def pixel(self, x, y):
        return tuple(int(v) for v in self._a[y, x])

    def tobytes(self, output="png"):
        from PIL import Image
        a = self._a[:, :, 0] if self.n == 1 else self._a
        buf = io.BytesIO()
        Image.fromarray(a, "L" if self.n == 1 else "RGB").save(buf, format=output.upper())
        return buf.getvalue()

    def save(self, path):
        with open(path, "wb") as f:
            f.write(self.tobytes("png"))


_V = np.arange(256) / 255
_LIN = np.where(_V <= 0.04045, _V / 12.92, ((_V + 0.055) / 1.055) ** 2.4)     # sRGB → 선형
_W = np.array([0.2225, 0.7169, 0.0606])                                       # D50 밝기 무게(ICC 연결 공간)


def _gray(rgb):
    """RGB → 회색조. sRGB 를 선형으로 풀어 밝기 Y 를 구하고 다시 sRGB 곡선으로 싼다 — MuPDF 회색 그림(ICC 변환)과 같게 맞춘다."""
    y = _LIN[rgb] @ _W
    v = np.where(y <= 0.0031308, y * 12.92, 1.055 * np.power(y, 1 / 2.4) - 0.055)
    return np.clip(np.rint(v * 255), 0, 255).astype(np.uint8)


def _irect(rect, s):
    """배율 s 를 곱한 사각형을 바깥쪽 정수 화소로. MuPDF 처럼 단정밀도(float32)로 셈해야 경계 반올림이 같다."""
    f, s, e = np.float32, np.float32(s), np.float32(_EPS)
    x0, y0, x1, y1 = (f(v) * s for v in rect)
    return (int(np.floor(x0 + e)), int(np.floor(y0 + e)), int(np.ceil(x1 - e)), int(np.ceil(y1 - e)))


def _to_view(page):
    """PDF 좌표 → 회전 반영 쪽 좌표(왼쪽 위 원점) 함수."""
    l, b, r, t = page.crop
    W, H, rot = r - l, t - b, page.rotation % 360

    def f(x, y):
        u, v = x - l, t - y
        return {0: (u, v), 90: (H - v, u), 180: (W - u, H - v), 270: (v, W - u)}[rot]
    return f


def _objects(page):
    """쪽 개체 나무를 펼친 목록 — (개체들, 외곽 상자 float32 배열[회전 반영 쪽 좌표], 부모 번호(-1 은 쪽)). 쪽마다 한 번 셈해 쪽 캐시에 둔다."""
    cache = page.cache
    if "_render_objs" in cache:
        return cache["_render_objs"]
    view = _to_view(page)
    objs, boxes, parent = [], [], []

    def walk(items, m, up):
        for o in items:
            b = _mat.bounds(o)
            if b is None:
                continue
            pts = [view(*p) for p in _mat.corners(m, *b)]
            k = len(objs)
            objs.append(o)
            boxes.append((min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)))
            parent.append(up)
            if R.FPDFPageObj_GetType(o) == R.FPDF_PAGEOBJ_FORM:
                walk(_mat.children(o, True), _mat.mul(_mat.matrix(o), m), k)

    walk(_mat.children(page.raw.raw, False), _mat.ID, -1)
    cache["_render_objs"] = (objs, np.array(boxes, np.float32).reshape(-1, 4), np.array(parent, int))
    return cache["_render_objs"]


def _outside(page, clip):
    """영역과 겹치지 않는 쪽 개체들 — MuPDF 는 영역 그림에서 외곽 상자가 영역 밖인 개체를 아예 그리지 않는다.
    경계 화소에 걸친 이웃 그림·글자가 영역 그림에 번지지 않게 같은 개체를 꺼 둔다(겹치는 폼 개체는 안쪽까지 본다)."""
    objs, bx, up = _objects(page)
    if not objs:
        return []
    c = np.array(clip, np.float32)
    hit = (np.minimum(bx[:, 2], c[2]) > np.maximum(bx[:, 0], c[0])) & (np.minimum(bx[:, 3], c[3]) > np.maximum(bx[:, 1], c[1]))
    shown = np.ones(len(objs), bool)            # 조상이 모두 겹치는가(부모가 앞에 온다)
    for k in range(len(objs)):
        if up[k] >= 0:
            shown[k] = shown[up[k]] and hit[up[k]]
    return [objs[k] for k in np.nonzero(~hit & shown)[0]]


def _render(raw, pw, ph, clip, s, gray, off=()):
    """pdfium 쪽 raw 를 배율 s 로, 회전 반영 쪽 좌표 clip(없으면 쪽 전체) 부분만 그린다. off: 그리는 동안 꺼 둘 개체."""
    x0, y0, x1, y1 = (0.0, 0.0, pw, ph) if clip is None else tuple(float(v) for v in clip)
    x0, y0, x1, y1 = max(x0, 0.0), max(y0, 0.0), min(x1, pw), min(y1, ph)
    if x1 < x0 or y1 < y0:                     # 넓이 0 인 영역도 바깥쪽 반올림으로 1화소가 된다
        ix0 = iy0 = 0
        w = h = 0
    else:
        ix0, iy0, ix1, iy1 = _irect((x0, y0, x1, y1), s)
        w, h = ix1 - ix0, iy1 - iy0
    if w <= 0 or h <= 0:
        return Pix(np.zeros((0, 0, 1 if gray else 3), np.uint8))
    bm = R.FPDFBitmap_CreateEx(w, h, R.FPDFBitmap_BGR, None, 0)
    if not bm:
        raise MemoryError(f"pdfium 그림 {w}x{h} 을 만들지 못함")
    done = []
    try:
        for o in off:
            R.FPDFPageObj_SetIsActive(o, False)
            done.append(o)
        R.FPDFBitmap_FillRect(bm, 0, 0, w, h, 0xFFFFFFFF)
        # 기본 표시 행렬(회전 반영, 왼쪽 위 원점, pt) 뒤에 배율과 영역 이동을 곱한다
        m = R.FS_MATRIX(s, 0, 0, s, -ix0, -iy0)
        c = R.FS_RECTF(0, 0, w, h)
        R.FPDF_RenderPageBitmapWithMatrix(bm, raw, ctypes.byref(m), ctypes.byref(c), _FLAGS)
        stride = R.FPDFBitmap_GetStride(bm)
        buf = ctypes.cast(R.FPDFBitmap_GetBuffer(bm), ctypes.POINTER(ctypes.c_uint8 * (stride * h))).contents
        a = np.frombuffer(buf, np.uint8).reshape(h, stride)[:, :w * 3].reshape(h, w, 3).copy()
    finally:
        R.FPDFBitmap_Destroy(bm)
        for o in done:
            R.FPDFPageObj_SetIsActive(o, True)
    return Pix(_gray(a) if gray else a)


def pixmap(page, clip, dpi, scale, gray):
    s = scale if scale is not None else (dpi / 72 if dpi is not None else 1.0)
    off = _outside(page, tuple(float(v) for v in clip)) if clip is not None else ()
    return _render(page.raw.raw, page.rect.width, page.rect.height, clip, float(s), gray, off)


_STD = {"helv": "Helvetica", "tiro": "Times-Roman", "cour": "Courier", "symb": "Symbol", "zadb": "ZapfDingbats"}


def glyph_pixmap(ch, fontsize, fontname, fontfile, size, origin, dpi):
    """새 쪽(size pt)에 글자 ch 를 기준점 origin(왼쪽 위 원점)에 넣어 회색조로 그린다 — 쪽 전체."""
    w, h = size
    doc = pdfium.PdfDocument.new()
    try:
        page = doc.new_page(w, h)
        if fontfile:
            with open(fontfile, "rb") as f:
                data = f.read()
            cid = 1 if any(ord(c) > 0xFF for c in ch) else 0
            font = R.FPDFText_LoadFont(doc.raw, (ctypes.c_ubyte * len(data)).from_buffer_copy(data), len(data), R.FPDF_FONT_TRUETYPE, cid)
        else:
            font = R.FPDFText_LoadStandardFont(doc.raw, _STD.get((fontname or "helv").lower(), fontname or "Helvetica").encode())
        if not font:
            page.close()
            raise ValueError(f"글꼴을 읽지 못함: {fontfile or fontname}")
        try:
            obj = R.FPDFPageObj_CreateTextObj(doc.raw, font, float(fontsize))
            txt = (ch + "\0").encode("utf-16-le")
            R.FPDFText_SetText(obj, ctypes.cast(ctypes.c_char_p(txt), ctypes.POINTER(R.FPDF_WCHAR)))
            R.FPDFPageObj_SetFillColor(obj, 0, 0, 0, 255)
            R.FPDFPageObj_Transform(obj, 1, 0, 0, 1, float(origin[0]), float(h - origin[1]))
            R.FPDFPage_InsertObject(page.raw, obj)
            R.FPDFPage_GenerateContent(page.raw)
            return _render(page.raw, float(w), float(h), None, dpi / 72, True)
        finally:
            R.FPDFFont_Close(font)
            page.close()
    finally:
        doc.close()

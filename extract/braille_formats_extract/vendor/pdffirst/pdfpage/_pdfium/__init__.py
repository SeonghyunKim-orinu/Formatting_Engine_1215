"""pypdfium2 엔진(배포 기본, PDFium BSD·pypdfium2 Apache/BSD). 돌려주는 모양은 비교용 fitz 엔진(harness/pdfpage_fitz.py)과 같다.

좌표: 쪽 정보는 모두 회전 전 CropBox 기준, 왼쪽 위 원점(pt)으로 낸다 — PDF 좌표 (x, y) → (x - crop.left, crop.top - y).
몫: text.py(글자층·찍은 차례·찾기), draw.py(선 그림·그림·그린 차례·표), render.py(쪽 그림·글리프 본보기)."""
import pypdfium2 as pdfium

from ..geom import Rect

ENGINE = "pdfium"


class Doc:
    """문서 — len, [n], 반복, with. 쪽 객체는 doc[n] 마다 새로 만들되 pdfium 쪽 핸들은 문서에 두고 다시 쓴다."""
    ENGINE = ENGINE

    def __init__(self, path):
        self.pdf = pdfium.PdfDocument(path) if path is not None else pdfium.PdfDocument.new()   # path: 파일 경로나 bytes
        self.name = path
        self._raw = {}

    def __len__(self):
        return len(self.pdf)

    @property
    def page_count(self):
        return len(self.pdf)

    def __getitem__(self, n):
        if n < 0:
            n += len(self)
        if not 0 <= n < len(self):
            raise IndexError(n)
        return Page(self, n)

    def __iter__(self):
        return (self[n] for n in range(len(self)))

    def slot(self, n):
        """쪽 n 의 (pdfium 쪽 핸들, 개체 핸들 캐시). 최근 쪽만 붙잡는다. 캐시는 Page 가 핸들과 함께 받아 들고 있어,
        밀려난 뒤에도 그 Page 의 핸들과 캐시는 어긋나지 않는다(개체 핸들은 제 쪽 핸들이 살아 있을 때만 유효)."""
        if n not in self._raw:
            if len(self._raw) >= 8:
                self._raw.pop(next(iter(self._raw)))
            self._raw[n] = (self.pdf[n], {})
        return self._raw[n]

    def close(self):
        for p, _ in self._raw.values():
            p.close()
        self._raw.clear()
        self.pdf.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Page:
    """쪽 — rect(회전 반영 크기), cropbox(회전 전, 너비·높이), rotation, number, parent, raw(pdfium 쪽)."""
    ENGINE = ENGINE

    def __init__(self, doc, n):
        self.parent, self.number = doc, n
        self.raw, self.cache = doc.slot(n)
        ml, mb, mr, mt = self.raw.get_mediabox()
        l, b, r, t = self.raw.get_cropbox()
        l, b, r, t = max(l, ml), max(b, mb), min(r, mr), min(t, mt)   # 실제 쪽 영역은 CropBox ∩ MediaBox (렌더도 이 영역)
        self.crop = (l, b, r, t)
        self.cropbox = Rect(l - ml, mt - t, r - ml, mt - b)
        self.rotation = self.raw.get_rotation()
        w, h = r - l, t - b
        self.rect = Rect(0, 0, h, w) if self.rotation in (90, 270) else Rect(0, 0, w, h)

    def to_page(self, x, y):
        """PDF 좌표 → 쪽 좌표(회전 전 CropBox, 왼쪽 위 원점)."""
        return x - self.crop[0], self.crop[3] - y

    def box(self, l, b, r, t):
        """PDF 사각형(왼쪽, 아래, 오른쪽, 위) → 쪽 좌표 Rect."""
        return Rect(l - self.crop[0], self.crop[3] - t, r - self.crop[0], self.crop[3] - b)


def open(path):
    return Doc(path)


def _todo(name):
    def f(*a, **k):
        raise NotImplementedError(f"pdfium 엔진 {name} 아직 없음")
    return f


try:
    from .text import text, trace, search
except ImportError:
    text, trace, search = _todo("text"), _todo("trace"), _todo("search")
try:
    from .draw import drawings, image_info, image_objects, image_rects, ink_span, ink_within, opaque_image, paint_log, tables
except ImportError:
    drawings, image_info, image_objects, image_rects, ink_span, ink_within, opaque_image, paint_log, tables = (_todo(n) for n in
        ("drawings", "image_info", "image_objects", "image_rects", "ink_span", "ink_within", "opaque_image", "paint_log", "tables"))
try:
    from .render import pixmap, glyph_pixmap
except ImportError:
    pixmap, glyph_pixmap = _todo("pixmap"), _todo("glyph_pixmap")

"""쪽 정보 층 — PDF 를 여는 일과 쪽에서 글자·선·그림·화소를 꺼내는 일을 한 곳에 모은다.
다른 모듈은 PDF 엔진을 모르고 여기 함수만 부른다. 엔진은 PDFPAGE_ENGINE(기본 pdfium)으로 고르고, fitz 는 비교용이다.

돌려주는 모양은 지금까지 써 온 것(MuPDF dict·rawdict·drawings 등)과 같다. 쪽 객체는 rect(회전 반영 크기)·cropbox(회전 전)·
number·parent 를 가진다. 같은 쪽·영역 결과는 문서 객체에 두고 다시 쓴다(쪽 객체는 doc[n] 마다 새로 생긴다)."""
import os
import sys

from .geom import Point, Rect

ENGINE = os.environ.get("PDFPAGE_ENGINE", "pdfium")


def _engine(name=None):
    name = name or ENGINE
    if name == "fitz":                          # 비교용 PyMuPDF 엔진은 배포본 밖 harness/pdfpage_fitz.py 에 둔다
        h = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "harness")
        if h not in sys.path:
            sys.path.insert(0, h)
        import pdfpage_fitz as e
    elif name == "pdfium":
        from . import _pdfium as e
    else:
        raise ValueError(f"PDF 엔진 이름 {name!r}")
    return e


def _of(page):
    return _engine(getattr(page, "ENGINE", "fitz"))         # fitz 엔진 쪽은 PyMuPDF 쪽 객체 그대로라 표시가 없다


def open(path=None, engine=None):
    """문서 열기 — len(doc), doc[n], 반복, with 를 쓴다."""
    return _engine(engine).open(path)


def text(page, kind="dict", clip=None, images=True):
    """글자층. kind: dict·rawdict(blocks/lines/spans[/chars]), words(x0,y0,x1,y1,낱말,…), blocks(x0,y0,x1,y1,글,…), text(평문).
    images=False 면 그림 블록을 빼고 뽑는다(빠르다)."""
    return _of(page).text(page, kind, clip, images)


def blocks(page, kind="dict", clip=None):
    """text(page, kind, clip, images=False)["blocks"] (읽기 전용). clip 마다 쪽을 다시 해석하므로 같은 쪽·영역 결과는 문서 객체에 둔다.
    쪽 전체 rawdict 는 글자마다 정보가 붙어 커서(긴 문서는 수백 MB) 두지 않는다 — 쪽마다 한 번씩만 쓰인다."""
    if kind == "rawdict" and clip is None:
        return text(page, kind, None, images=False)["blocks"]
    cache = page.parent.__dict__.setdefault("_textblocks", {})
    k = (page.number, kind, tuple(Rect(clip)) if clip is not None else None)
    if k not in cache:
        cache[k] = text(page, kind, clip, images=False)["blocks"]
    return cache[k]


def trace(page):
    """찍은 차례대로 글자 묶음 [{type(렌더링 모드), linewidth, font, size, chars[(코드, 글리프, 원점, 상자)]}]."""
    return _of(page).trace(page)


def drawings(page):
    """선 그림 [{rect, type(f·s·fs), fill, color, width, items[("l", p1, p2) | ("re", rect, …) | …]}].
    같은 쪽을 이어 부르면 다시 읽지 않는다 — 선 그림이 많은 문서도 메모리가 늘지 않게 마지막 쪽 하나만 둔다."""
    last = page.parent.__dict__.get("_drawings")
    if not last or last[0] != page.number:
        last = page.parent.__dict__["_drawings"] = (page.number, _of(page).drawings(page))
    return last[1]


def pixmap(page, clip=None, dpi=None, scale=None, gray=False):
    """쪽 그림 — width·height·n·samples(bytes)·pixel(x, y)·save(path)."""
    return _of(page).pixmap(page, clip, dpi, scale, gray)


def image_info(page, xrefs=False):
    """쪽에 놓인 그림 [{bbox, xref?}]."""
    return _of(page).image_info(page, xrefs)


def image_objects(page, keys=True):
    """쪽 그림 개체 [{bbox, width, height, size, mask, smask, flat, blank, key}] (그리는 순서) — size 그려 낼 화소 크기, mask 그림 마스크,
    smask SMask·Mask 로 모양을 냄, flat (smask 그림만) 화소가 한 색, blank (smask 그림만) 그리면 보이는 화소 없음, key 내용 해시(keys 일 때만)."""
    return _of(page).image_objects(page, keys)


def image_rects(page):
    """그림이 놓인 사각형 목록(그림마다 놓인 자리 모두)."""
    return _of(page).image_rects(page)


def picture_rects(page):
    """image_rects 에서 글자층에 이미 있는 글을 찍은 그림(글자 밑에 깔린 낱말 그림)을 뺀 것 — 흰 바탕 아닌 화소가 모두 글자 상자 안인 그림.
    글자는 가운데가 그림 안인 것만, 풀지 못한 글자(U+FFFD)는 빼고 본다: 글자 밖으로 선·면이 남거나 글자층에 글이 없으면 그림으로 둔다.
    흰 여백이 본문 줄을 덮은 그림은 그 줄 앞까지로 줄인다."""
    cache = page.parent.__dict__.setdefault("_pictures", {})
    if page.number not in cache:
        rects = image_rects(page)
        if not hasattr(_of(page), "ink_within"):    # 화소를 못 읽는 엔진(비교용 fitz)은 그림을 그대로 둔다
            cache[page.number] = rects
            return rects
        boxes = [ch["bbox"] for b in blocks(page, "rawdict") for ln in b.get("lines", []) for s in ln["spans"]
                 for ch in s["chars"] if ch["c"].strip() and ch["c"] != "\ufffd"] if rects else []
        hangul = [ch["bbox"] for b in (blocks(page, "rawdict") if rects else []) for ln in b.get("lines", []) for s in ln["spans"]
                  for ch in s["chars"] if "가" <= ch["c"] <= "힣"]
        out = []
        for k, r in enumerate(rects):
            on = [b for b in boxes if r[0] < (b[0] + b[2]) / 2 < r[2] and r[1] < (b[1] + b[3]) / 2 < r[3]]
            if on and _of(page).ink_within(page, k, on):
                continue
            body = [b for b in hangul if r[0] < (b[0] + b[2]) / 2 < r[2] and r[1] < (b[1] + b[3]) / 2 < r[3]]
            body = [b for b in body if sum(abs(b[1] - d[1]) < 3 for d in body) >= 8]      # 한글 여덟 자 넘는 줄 — 그림 속 라벨이 아닌 본문
            ink = _of(page).ink_span(page, k) if body else None
            if ink:                             # 그림의 흰 여백이 덮은 본문 줄은 그림 밖이다
                top = max((b[3] for b in body if b[3] <= ink[0] + 1), default=r[1])
                bot = min((b[1] for b in body if b[1] >= ink[1] - 1), default=r[3])
                r = type(r)(r[0], max(r[1], top), r[2], min(r[3], bot))
            out.append(r)
        cache[page.number] = out
    return cache[page.number]


def opaque_image(page, xref):
    """그림에 투명 마스크(SMask)가 없는지."""
    return _of(page).opaque_image(page, xref)


def paint_log(page):
    """그린 차례대로 [(종류, 사각형)] — 종류는 "fill-text"·"fill-image"·"fill-path" 등."""
    return _of(page).paint_log(page)


def search(page, s):
    """쪽 글에서 s 가 나온 사각형 목록."""
    return _of(page).search(page, s)


def tables(page, clip=None):
    """괘선 표 [표{bbox, row_count, col_count, rows[{cells[사각형|None]}], extract()}]."""
    return _of(page).tables(page, clip)


def glyph_pixmap(ch, fontsize, fontname=None, fontfile=None, size=(60, 60), origin=(10, 45), dpi=144):
    """글자 하나를 그린 회색조 그림(숫자 본보기용). fontname: 기본 글꼴 이름(helv·tiro), fontfile: 글꼴 파일."""
    return _engine().glyph_pixmap(ch, fontsize, fontname, fontfile, size, origin, dpi)


__all__ = ["Point", "Rect", "open", "text", "blocks", "trace", "drawings", "pixmap", "image_info", "image_objects", "image_rects",
           "picture_rects", "opaque_image", "paint_log", "search", "tables", "glyph_pixmap"]

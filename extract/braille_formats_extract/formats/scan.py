"""글자층 없는 스캔본 PDF 와 png·jpg 그림의 추출 — 쪽 그림을 주 OCR(PaddleVL)로 읽어 pdf.extract 와 같은 추출 결과
{meta, items, notes} 로 낸다(meta.source="ocr"). pdf 의 하이브리드 표 후보도 같은 그림 해상도(OCR_DPI)를 쓴다.
"""
import io
import math

from ..common import tally
from ..equations.mathtex import escape_dollar
from ..parsing import file_title

OCR_DPI = 200  # ponytail: 고정 해상도 — 인식률 문제가 나오면 올린다

# PaddleVL 라벨 → build_body 개요 수준 — 스캔본 전용 (크기를 모르므로 라벨이 유일한 제목 신호)
_OCR_HEADING = {"doc_title": 1, "paragraph_title": 3}


def _crop(png: bytes, box) -> bytes:
    """PNG 의 화소 영역 (x0, y0, x1, y1) 을 잘라낸 PNG."""
    from PIL import Image
    buf = io.BytesIO()
    Image.open(io.BytesIO(png)).crop(tuple(round(v) for v in box)).save(buf, format="PNG")
    return buf.getvalue()


# 지침 밖 판단: 그림 해상도 정보로 믿는 범위 — 72dpi(쪽 좌표 단위, 화면 해상도) ~ 1200dpi(사무용 스캐너 광학 해상도 위끝).
# 밖의 값(1dpi 같은 잘못 적힌 정보)은 쪽 크기를 수십 배로 부풀리거나 줄이므로 정보 없음(96dpi)으로 본다
_DPI_RANGE = (72, 1200)


def image_page(path) -> bytes:
    """png·jpg → 쪽 그림(PNG). 그림 한 장을 한 쪽으로 보고 해상도 정보(없거나 _DPI_RANGE 밖이면 96dpi)로 잰 쪽 크기를
    OCR_DPI 로 그린다. 사진기가 적은 방향(EXIF)대로 돌리고 투명한 곳은 흰 바탕으로 둔다."""
    from PIL import Image, ImageOps
    im = Image.open(path)
    dpi = (im.info.get("dpi") or (96, 96))[0]
    dpi = dpi if _DPI_RANGE[0] <= dpi <= _DPI_RANGE[1] else 96
    k = OCR_DPI / dpi
    im.load()   # 깨진 그림은 여기서 실패한다 — 아래에서 반만 풀린 그림으로 넘어가지 않게
    try:
        im = ImageOps.exif_transpose(im)
    except Exception:   # 방향 정보가 깨짐 — 적힌 그대로 읽는다
        pass
    if im.mode.startswith("I"):   # 16비트 흑백 — Pillow 는 255 를 넘는 값을 흰색으로 자르므로 위 8비트만 남긴다
        import numpy as np
        gray = np.asarray(im)
        im = Image.fromarray(np.where(gray == im.info.get("transparency", -1), 255, gray >> 8).astype("uint8"))
    if "A" in im.getbands() or "transparency" in im.info:
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    im = im.convert("RGB").resize((math.ceil(im.width * k - 1e-6), math.ceil(im.height * k - 1e-6)), Image.BILINEAR)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def extract_scanned(pngs, path):
    """글자층 없는 스캔본·그림 — 쪽 그림(PNG, 차례대로 하나씩 받는다)마다 주 OCR(PaddleVL) → 추출 항목.

    본문이 OCR 산출이므로 meta.source="ocr"로 표시(ir.load가 전체 점역자 주 자동).
    엔진은 주 OCR 단독 — 교차검증으로 얻는 이득이 작아 속도·구조 산출을 택한다.
    잔여 오류는 전체 점역자 주가 고지한다."""
    from . import ocr

    items, notes = [], {}
    scale = 72.0 / OCR_DPI  # OCR bbox(렌더 픽셀) → 쪽 좌표(pt)
    for pno, png in enumerate(pngs):
        items.append(("page", pno + 1, None))
        for b in ocr.parse(png, f"p{pno + 1}.png"):
            label, c = b["label"], b["content"]
            if label == "table":
                rows = ocr.html_table_rows(c)
                if rows:
                    items.append(("table", [[escape_dollar(x) for x in r] for r in rows], None))
            elif label in ocr.IMAGE_LABELS:
                x, y, w, h = b["bbox"] or (0, 0, 0, 0)
                info = {"w": w * scale, "h": h * scale, "desc": None, "name": label}
                if w <= 0 or h <= 0:   # OCR 이 자리를 주지 않음 — 자를 것이 없다
                    tally(notes, "그림 바이트 — 그림 위치 없음")
                else:
                    try:  # 그림 조각 바이트 — ko images 가 그림 노드에 싣는다
                        info["data"], info["mime"] = _crop(png, (x, y, x + w, y + h)), "image/png"
                    except Exception:   # 잘라내지 못하면 크기·이름만 남긴다
                        tally(notes, "그림 바이트 — 그림 조각을 잘라내지 못함")
                items.append(("image", info, None))
            elif c:
                items.append(("text", (escape_dollar(c), 10.0), _OCR_HEADING.get(label)))
    return {"meta": {"title": file_title(path), "source": "ocr"}, "items": items, "notes": notes}

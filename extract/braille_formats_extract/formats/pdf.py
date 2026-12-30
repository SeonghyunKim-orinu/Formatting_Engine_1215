"""PDF·그림 파서 — PDF 우선 엔진(pdffirst, 공문서 경로)이 낸 칸 목록을 추출 항목(items)으로 옮긴다.

글자층이 있는 PDF: kordoc 이 칸(종류·쪽·위치·읽는 순서)과 글을 내고 pdffirst.segment 가 PDF 글자층으로 다듬는다
(쪽 번호·숨은 글 빼기, 괘선 표 다시 짓기, 칸 나누기·잇기, 제목 판정, 쪽 넘김 문단 잇기, 기호 되살림).
한 열 표·1쪽 머리 띠 표는 글로 풀지 않고 표로 받는다(unbox=False) — hwp·hwpx 와 같이 틀·제목 상자·글상자·보도시점 가름은
엔진 표 규칙이 맡는다.
이 모듈은 칸 목록(segment.blocks 설명) → 추출 결과 {meta, items, notes} 변환만 한다 (칸 하나를 항목으로 옮기는 조각은
시험지 경로와 같이 쓰는 pdfitems):

  칸 종류                     → 항목
  heading                     → text (글, 크기, False, False, 제목 추정) — 판정은 build_body 가 길이·문장 끝까지 보고
  paragraph · list            → text (글, 크기) — 칸 글은 번호·글머리 줄 앞에서 문단을 나눈다(_text_items)
  table                       → table {rows, spans, vcont[, pics, subs]} — 칸 안 그림은 pics, 칸 안 표(blocks)는 subs(자리 anchor)
  image                       → image {w, h, desc, name[, data, mime, content]} — content 는 그림 속 QR 웹 주소
  separator                   → 없음 (가로줄)
  missing                     → 없음 (글자를 그림으로 찍어 글자층에 없는 글 자리, notes 에 셈만)
  쪽이 바뀌는 자리            → page (쪽 번호) — 쪽마다 하나, 빈 쪽도
  글 안 밑줄(underline)       → 강조 표지 (parsing.EMPHASIS_OPEN·CLOSE, 표 칸은 싣지 않음)
  수식 칸의 \\( … \\)          → $…$ (mathtex 약속, 글의 $ 는 \\$)

싣지 않는 것: level(kordoc 제목 단계 — 개요 수준이 아니라 크기 추정이라 확정 신호로 넘기지 않는다), marker(build_body 가
글머리를 다시 가른다), links(글은 칸 글에 들어 있다), parts·breaks(쪽 넘김 문단의
쪽 바뀐 자리 — 변경선은 문단 뒤에 둔다).

글자층이 없는 스캔본과 png·jpg 는 쪽 그림을 OCR 해 같은 꼴로 낸다(meta.source="ocr", scan).
"""
import collections

from ..common import parse_errors, tally
from ..parsing import EMPHASIS_CLOSE, EMPHASIS_OPEN, content_kind, file_title, plain_result
from .pdfitems import PROFILE_LOCK, TEXT_TYPES, cells_table, image_item, tex, text_pieces, turn
from .scan import OCR_DPI, extract_scanned, image_page

_BOLD_BOOST = 1.15  # 굵은 글은 크기를 이만큼 크게 취급 — 같은 크기 제목과 본문을 가른다


def _underlined(t: str, spans) -> str:
    """글 자리 [[시작, 끝]] 의 밑줄 구간을 강조 표지로 감싼다 (뒤에서부터 — 앞 자리가 밀리지 않게)."""
    for a, b in sorted(spans or [], reverse=True):
        if 0 <= a < b <= len(t) and t[a:b].strip():
            t = t[:a] + EMPHASIS_OPEN["underline"] + t[a:b] + EMPHASIS_CLOSE["underline"] + t[b:]
    return t


def _size(doc, b) -> float:
    """칸 글자 크기 — 글자 수로 가중한 최빈값, 굵은 글(글자 절반 이상)은 _BOLD_BOOST 배. 위치를 모르면 10."""
    from ..pdffirst_api import bold, size
    if not b.get("bbox") or not b.get("page"):
        return 10.0
    page = doc[b["page"] - 1]
    m = size(page, b["bbox"]).most_common(1)
    raw = m[0][0] if m else 10.0
    return raw * (_BOLD_BOOST if bold(page, b["bbox"]) >= 0.5 else 1.0)


def _text_items(doc, b) -> list:
    """글 칸 → 글 조각들. 칸 글의 줄바꿈은 표 칸 글과 같게 번호·글머리로 시작하는 줄 앞에서만 문단을 나누고 나머지는
    빈칸으로 잇는다 — kordoc 은 인쇄 줄마다 줄바꿈을 두어 줄 꺾임과 문단 경계가 갈리지 않는다(차례 줄 「1. 모집절차 2」)."""
    return text_pieces(tex(_underlined(b["text"], b.get("underline")).replace("\t", " ")), _size(doc, b),
                       b["type"] == "heading")


def _pieces(doc, b, files, notes) -> list:
    """칸 하나 → [(종류, 내용)…]."""
    if b["type"] in TEXT_TYPES:
        return _text_items(doc, b) if (b.get("text") or "").strip() else []
    if b["type"] == "table":
        return [("table", cells_table(b.get("table") or [], files, notes, packed=b.get("source") == "pdf"))]
    if b["type"] == "image":
        return [image_item(b, files, notes)]
    tally(notes, f"「{b['type']}」 칸 뺌")
    return []


def items_of(doc, blocks, files=None, notes=None) -> list:
    """칸 목록(segment.blocks) → 추출 항목. doc: pdfpage 문서(글자 크기를 잰다), files: kordoc 그림 {파일 이름: 그림}."""
    items, page, files = [], 0, files or {}
    for b in blocks:
        page = turn(items, page, b.get("page") or page)
        items.extend(p + (None,) for p in _pieces(doc, b, files, notes))
    turn(items, page, len(doc))
    return items


def _table_hints(doc, blocks):
    """하이브리드: OCR 레이아웃이 표로 본 영역 가운데 PDF 표가 덮지 않은 여러 열 표 → 표 후보 (게이트 Ask 「표로 바꿀까」).
    글·순서·문단은 kordoc 이 정하므로 OCR 은 이 후보에만 쓴다. 한 열짜리는 글상자 속 목록이라 뺀다(엔진이 1열 표를 글상자로 다룬다)."""
    from . import ocr
    from ..pdffirst_api import pdfpage
    trects = collections.defaultdict(list)
    for b in blocks:
        if b["type"] == "table" and b.get("bbox") and b.get("page"):
            trects[b["page"]].append(b["bbox"])
    hints, sc = [], 72.0 / OCR_DPI
    for pno in range(len(doc)):
        png = pdfpage.pixmap(doc[pno], dpi=OCR_DPI).tobytes("png")
        for o in ocr.parse(png, "hyb.png"):
            if o["label"] != "table" or not o.get("bbox"):
                continue
            x, y, w, h = [v * sc for v in o["bbox"]]
            if any(min(y + h, t[3]) - max(y, t[1]) > 0.5 * (t[3] - t[1]) for t in trects[pno + 1]):
                continue
            rows = ocr.html_table_rows(o["content"])
            if rows and any(len(r) > 1 for r in rows):
                hints.append({"rows": rows, "head": " ".join(c for r in rows[:1] for c in r if c)[:40], "page": pno + 1})
    return hints


@parse_errors("PDF")
@plain_result()
def extract(path, hybrid=False):
    """PDF 파일 → 추출 결과 {meta, items, notes} (parsing 「추출 결과」). 글자층이 없으면 OCR 폴백.

    png/jpg 도 받는다 — 그림 한 장을 글자층 없는 한 쪽으로 보고 같은 OCR 경로를 탄다
    (해상도는 입력 화질이 전부이므로 저화질 주의). hybrid: OCR 레이아웃으로 PDF 표가 놓친 표 후보(meta.table_hints)."""
    from ..pdffirst_api import pdfpage, segment, kordoc   # pdfpage, segment, kordoc_io 차례로 연다

    if content_kind(str(path)) in ("png", "jpg"):
        return extract_scanned([image_page(path)], path)
    with pdfpage.open(str(path)) as doc:
        if len(doc) and not any(pdfpage.text(page, "text").strip() for page in doc):
            return extract_scanned((pdfpage.pixmap(page, dpi=OCR_DPI).tobytes("png") for page in doc), path)
        kd = kordoc(str(path))
        stats = collections.Counter()
        with PROFILE_LOCK:   # 칸 나누기의 글 짓기가 교과 프로파일 전역을 읽는다 — 시험지 빌드 중에는 기다린다
            blocks = segment.blocks(str(path), kd=kd, stats=stats, unbox=False)
        notes = {k: v for k, v in stats.items() if v > 0}
        items = items_of(doc, blocks, {f.get("filename"): f for f in kd.get("images") or []}, notes)
        meta = {"title": file_title(path)}
        if hybrid:
            hints = _table_hints(doc, blocks)
            if hints:
                meta["table_hints"] = hints
    return {"meta": meta, "items": items, "notes": notes}


def raw_counts(path) -> dict:
    """원본 쪽 수와 지면에 놓인 그림 객체 수(폼 안 포함) {page, image} — 단계 검사의 「원본」 행.
    리소스에만 있는 그림은 파서 출력과 대조되지 않아 세지 않는다. png·jpg 는 extract 와 같이 내용으로 가려
    쪽 하나, 그림 객체 없음. 읽지 못하면 예외를 그대로 낸다."""
    if content_kind(str(path)) in ("png", "jpg"):
        return {"page": 1, "image": 0}
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c
    d = pdfium.PdfDocument(path)
    try:
        return {"page": len(d),
                "image": sum(1 for pg in d for _ in pg.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=15))}
    finally:
        d.close()

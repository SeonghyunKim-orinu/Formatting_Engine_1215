"""쪽 글자층 측정 — 보이는 영역, 글자 크기, 굵기. 정리·보정 모듈이 함께 쓴다."""
import collections

from .. import pdfpage
from ..pdfpage import Point, Rect

textblocks = pdfpage.blocks                     # 옛 이름 (refine·cleanup·pagebreak·symbols·eqtext 가 부른다)


def visible(page):
    return Rect(0, 0, page.cropbox.width, page.cropbox.height)   # 회전 전 좌표 틀


def size(page, r=None):
    """영역(없으면 쪽) 글자 크기 — 글자 수로 가중한 최빈값."""
    c = collections.Counter()
    for b in textblocks(page, "dict", clip=Rect(r) if r else None):
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                c[round(sp["size"], 1)] += len(sp["text"].strip())
    return c


def per_page(page, name, f):
    """쪽마다 한 번 잰 값 f(page) — 문서 객체에 둔다(id 는 닫힌 문서 뒤 다시 쓰일 수 있음)."""
    cache = page.parent.__dict__.setdefault(name, {})
    if page.number not in cache:
        cache[page.number] = f(page)
    return cache[page.number]


def stroked(page):
    """획을 덧그린 글자(텍스트 렌더링 모드 1·2, 선 굵기 > 0) 가운데 점 — 굵은 글꼴 없이 굵게 찍은 글(한글 「진하게」)."""
    return per_page(page, "_stroked", lambda p: [Point((c[3][0] + c[3][2]) / 2, (c[3][1] + c[3][3]) / 2)
                                                 for tr in pdfpage.trace(p) if tr["type"] in (1, 2) and (tr.get("linewidth") or 0) > 0
                                                 for c in tr["chars"] if chr(c[0]).strip()])


def weights(page, r):
    """영역 글자(빈칸 빼고) [(글자, 굵은가)] — 굵은 글꼴이거나 획을 덧그린 글자. 굵기를 알 수 없는 글꼴(Type3)은 None."""
    out = []
    pts = [q for q in stroked(page) if Rect(r).contains(q)]
    for bl in textblocks(page, "rawdict", clip=Rect(r)):
        for ln in bl.get("lines", []):
            for sp in ln["spans"]:
                heavy = bool(sp["flags"] & 16) or "bold" in sp["font"].lower()
                for c in sp["chars"]:
                    if not c["c"].strip():
                        continue
                    m = Point((c["bbox"][0] + c["bbox"][2]) / 2, (c["bbox"][1] + c["bbox"][3]) / 2)
                    over = heavy or any(abs(m.x - q.x) < 1 and abs(m.y - q.y) < 1 for q in pts)
                    out.append((c["c"], over or (None if sp["font"].startswith("Type3-") else False)))
    return out


def bold(page, r):
    """영역 글자 가운데 굵은 글자 비율."""
    ws = weights(page, r)
    return sum(bool(b) for _, b in ws) / len(ws) if ws else 0


def face(page, r=None):
    """영역(없으면 쪽) 글자의 (글꼴, 색) 최빈값 — 글자 수 가중. 같은 크기 제목을 다른 글꼴(굵은 서체)·색으로 드러낸 경우를 본다."""
    c = collections.Counter()
    for b in textblocks(page, "dict", clip=Rect(r) if r else None):
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                c[(sp["font"].split("+")[-1], sp["color"])] += len(sp["text"].strip())
    return c.most_common(1)[0][0] if c else None


def char_lines(page):
    """쪽 PDF 줄 [[(글자, 상자, 크기, 기준선 y)]] (빈칸 글자 포함, 줄 차례) — 문서 객체에 마지막 쪽 하나만 둔다(칸은 쪽 차례로 온다)."""
    last = page.parent.__dict__.get("_char_lines")
    if not last or last[0] != page.number:
        last = (page.number, [[(c["c"], c["bbox"], sp["size"], c["origin"][1]) for sp in ln["spans"] for c in sp["chars"]]
                              for b in textblocks(page, "rawdict") for ln in b["lines"]])
        page.parent.__dict__["_char_lines"] = last
    return last[1]

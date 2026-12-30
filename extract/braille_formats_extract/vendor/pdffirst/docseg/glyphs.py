"""글자 값 없는 번호 글리프 — 한글 문단 번호(검은 네모 숫자)가 PDF 에 U+F000 으로 찍히면 글자층에는 코드만 남고(kordoc 은 지운다)
모양은 글꼴 서브셋 윤곽에만 있다. 그 자리를 그려 검은 상자 안 흰 획을 숫자 본보기와 맞춰 ❶~❿ 로 되살린다
(kordoc 은 흰 네모 숫자를 ① 로 낸다 — 같은 대응으로 검은 것은 ❶)."""
import collections
import os
from collections import deque

from .. import pdfpage
from ..pdfpage import Point, Rect
import numpy as np

from .common import TEXT_TYPES

FILLED = 0.5                                     # 글자 상자 안 어두운 비율이 이 이상이면 검은 바탕 기호
MIN_SCORE, MIN_GAP = 0.35, 0.08                  # 본보기 겹침 문턱, 1·2등 차이 문턱 (못 미치면 손대지 않음)
FONTS = [os.path.expanduser(f"~/.fonts/{n}.ttf") for n in ("HCRBatang", "HCRDotum")]
_T = {}


def _gray(page, r, dpi):
    pm = pdfpage.pixmap(page, clip=r, dpi=dpi, gray=True)
    return np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width)


def _norm(m, w=20, h=28):
    ys, xs = np.nonzero(m)
    if not len(ys):
        return None
    m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return m[(np.arange(h) * m.shape[0] // h)][:, (np.arange(w) * m.shape[1] // w)]


def templates():
    """숫자 0~9 본보기 — 기본 글꼴 둘 + 있으면 함초롬 글꼴."""
    if not _T:
        faces = [("helv", None), ("tiro", None)] + [(os.path.basename(f), f) for f in FONTS if os.path.exists(f)]
        for g in "0123456789":
            for name, path in faces:
                pm = pdfpage.glyph_pixmap(g, 40, fontname=name, fontfile=path)
                a = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width)
                _T.setdefault(g, []).append(_norm(a < 128))
    return _T


def holes(a):
    """밝은 칸 가운데 그림 테두리와 이어지지 않은 것 = 검은 바탕 안 흰 획."""
    light = a > 128
    h, w = light.shape
    seen = np.zeros_like(light)
    q = deque([(y, x) for y in range(h) for x in (0, w - 1)] + [(y, x) for x in range(w) for y in (0, h - 1)])
    while q:
        y, x = q.popleft()
        if 0 <= y < h and 0 <= x < w and light[y, x] and not seen[y, x]:
            seen[y, x] = True
            q.extend([(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)])
    return light & ~seen


def digits(m):
    """흰 획 → 숫자 글 — 세로로 끊긴 덩어리마다 본보기와 견준다. 못 가리면 None."""
    cols = np.nonzero(m.any(axis=0))[0]
    if not len(cols):
        return None
    runs, start = [], cols[0]
    for a, b in zip(cols, cols[1:]):
        if b > a + 1:
            runs.append((start, a))
            start = b
    runs.append((start, cols[-1]))
    out = ""
    for a, b in runs:
        n = _norm(m[:, a:b + 1])
        score = sorted(((max((n & t).sum() / max(1, (n | t).sum()) for t in ts), g) for g, ts in templates().items()), reverse=True)
        if score[0][0] < MIN_SCORE or score[0][0] - score[1][0] < MIN_GAP:
            return None
        out += score[0][1]
    return out


def read(page, r):
    """글자 상자 r 의 검은 바탕 숫자 기호 → ❶~❿, 아니면 None."""
    a = _gray(page, r, 600)
    if (a < 128).mean() < FILLED:
        return None
    k = digits(holes(a))
    return chr(0x2775 + int(k)) if k and 1 <= int(k) <= 10 else None


def restore(doc, out, stats):
    """kordoc 이 지운 U+F000 검은 번호 기호를 그 글자가 놓인 글 칸 첫머리에 되살린다(칸 글이 빈칸으로 시작할 때만)."""
    found = collections.defaultdict(list)
    for n, page in enumerate(doc, 1):
        for tr in pdfpage.trace(page):
            for c in tr["chars"]:
                r = Rect(c[3])
                if c[0] == 0xF000 and not r.is_empty:
                    s = read(page, r)
                    if s:
                        found[n].append((r, s))
    for x in out:
        if x["type"] not in TEXT_TYPES or not x.get("bbox") or not (x.get("text") or "")[:1].isspace():
            continue
        box = Rect(x["bbox"]) + (-3, -3, 3, 3)
        hit = [(r, s) for r, s in found.get(x["page"], []) if box.contains(Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))]
        if hit:
            r, s = min(hit, key=lambda h: (h[0].y0, h[0].x0))
            x["text"] = s + x["text"]
            for a in x.get("underline", []):
                a[0] += 1
                a[1] += 1
            for ln in x.get("links", []):
                ln["at"] = [ln["at"][0] + 1, ln["at"][1] + 1]
            if x.get("breaks"):
                x["breaks"] = [k + 1 for k in x["breaks"]]
            stats["검은 번호 기호 되살림"] += 1
    return out

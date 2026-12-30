"""그림으로 찍은 기호 판독 — 작은 화살표·원 기호를 렌더해 글자로."""
import math

from .. import pdfpage
from ..pdfpage import Rect

from ..textlayer.eq_tokens import is_eq, page_drawings


def arrow_dir(page, bbox):
    """작은 화살표 그림 → '←'·'→'·None. 화살촉 밑변(어두운 점이 위아래로 가장 넓게 퍼진 세로줄)이 가운데보다 어느 쪽인가."""
    pm = pdfpage.pixmap(page, clip=Rect(bbox), dpi=400, gray=True)
    w, h, px = pm.width, pm.height, pm.samples
    span = []
    for x in range(w):
        ys = [y for y in range(h) if px[y * w + x] < 128]
        span.append(max(ys) - min(ys) if ys else 0)
    ink = [v for v in span if v]
    if w < 6 or not ink:
        return None
    shaft = sorted(ink)[len(ink) // 2]          # 화살대 굵기(가장 흔한 폭)
    head = max(range(w), key=lambda x: span[x])  # 화살촉 밑변 — 가장 넓게 퍼진 세로줄
    if span[head] < 2 * shaft:
        return None
    xs = [x for x in range(w) if span[x]]
    return "←" if head < (xs[0] + xs[-1]) / 2 else "→"


def _arrow_img(bb):
    """화살표 기호 그림 꼴 — 줄 높이 안에서 가로로 길쭉한 작은 그림."""
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    return h <= 12 and 4 <= w <= 30 and w >= 1.5 * h


def _circ_imgs(bb):
    """원 기호 그림(자기장 방향 ⊙·⊗) 꼴이면 기호 수, 아니면 0 — 줄 높이 정사각형, 범례는 여럿을 세로로 이어 한 장."""
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    n = round(h / w) if 6 <= w <= 14 else 0
    return n if 1 <= n <= 4 and abs(h - n * w) <= 0.25 * w * n + 2 else 0


def inline_symbols(page, lines):
    """글 줄 안에 그림으로 끼운 작은 기호를 글자로 넣는다 — 화살표 그림 → 「←」「→」, 회색으로 칠한 작은 네모 → 「□」.
    줄 높이 안에 들고 줄의 글자와 가로로 이웃한 것만."""
    cand = [(im["bbox"], "img") for im in pdfpage.image_info(page) if _arrow_img(im["bbox"])]
    cand += [(tuple(d["rect"]), "box") for d in page_drawings(page) if d.get("type") == "f" and len(d["items"]) == 1
             and d["items"][0][0] == "re" and 6 <= d["rect"].height <= 14 and 10 <= d["rect"].width <= 40
             and d.get("fill") and 0.5 < min(d["fill"]) and max(d["fill"]) < 0.9]
    for im in pdfpage.image_info(page):
        x0, y0, x1, y1 = im["bbox"]
        n = _circ_imgs(im["bbox"])
        cand += [((x0, y0 + k * (y1 - y0) / n, x1, y0 + (k + 1) * (y1 - y0) / n), "circ") for k in range(n)]
    if not cand:
        return lines
    out = [list(ln) for ln in lines]
    for bb, kind in cand:
        cy = (bb[1] + bb[3]) / 2
        for ln in out:
            ch = [c for c in ln if c[0].strip()]
            if not ch or not (min(c[3][1] for c in ch) <= cy <= max(c[3][3] for c in ch)):
                continue
            if any(c[3][0] < bb[2] - 1 and c[3][2] > bb[0] + 1 for c in ch):
                continue                        # 글자와 겹치면 기호가 아니다
            if not any(abs(c[3][0] - bb[2]) < 6 or abs(c[3][2] - bb[0]) < 6 for c in ch):
                continue                        # 줄 글자에 바로 붙어 있어야 한다
            sym = arrow_dir(page, bb) if kind == "img" else circled_sym(page, bb) if kind == "circ" else "□"
            if sym:
                body = [c for c in ch if not is_eq(c[1])] or ch    # 글꼴은 이웃 본문 글자 것 (수식 구간에 섞이지 않게)
                ref = min(body, key=lambda c: abs(c[3][0] - bb[0]))
                font = ref[1] if not is_eq(ref[1]) else "Batang"
                pad = (bb[2] - bb[0]) * 0.15 if kind == "circ" else 0   # 원 기호 그림은 둘레에 여백이 있다 — 잉크 폭으로
                ln.append((sym, font, ref[2], (bb[0] + pad, ref[3][1], bb[2] - pad, ref[3][3])))
                ln.sort(key=lambda c: c[3][0])
            break
    return out


def circled_sym(page, bb):
    """정사각형 그림 하나 → 「⊙」(원 + 가운데 점)·「⊗」(원 + 엇갈린 대각선), 아니면 None. 그린 화소로만 판정한다
    (칠한 화소의 테두리 상자를 원의 외접 사각형으로 본다)."""
    pix = pdfpage.pixmap(page, clip=Rect(bb), scale=8, gray=True)
    ink = [(x, y) for y in range(pix.height) for x in range(pix.width) if pix.pixel(x, y)[0] < 200]
    if len(ink) < 30:
        return None
    X0, Y0 = min(x for x, _ in ink), min(y for _, y in ink)
    W, H = max(x for x, _ in ink) - X0 + 1, max(y for _, y in ink) - Y0 + 1
    if W < 24 or not 0.8 < H / W < 1.25:
        return None
    S = set(ink)
    dark = lambda fx, fy: any((int(X0 + fx * W) + dx, int(Y0 + fy * H) + dy) in S for dx in (-2, 0, 2) for dy in (-2, 0, 2))
    ring = sum(any(dark(.5 + r * math.cos(a), .5 + r * math.sin(a)) for r in (.44, .47, .5))
               for a in [k * math.pi / 8 for k in range(16)])
    if ring < 15:                               # 원 둘레가 16 방향 거의 다를 지난다
        return None
    diag = [dark(.5 + sx * t, .5 + sy * t) for sx in (-1, 1) for sy in (-1, 1) for t in (.15, .22)]
    cross = [dark(.5, .5 + d) or dark(.5 + d, .5) for d in (-.3, .3)]   # 십자(⊕)는 가로세로 중간이 칠해진다
    if all(diag) and not any(cross):
        return "⊗"
    if dark(.5, .5) and not any(diag[1::2]) and not any(cross):
        return "⊙"
    return None

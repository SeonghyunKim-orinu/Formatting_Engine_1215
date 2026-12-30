"""괘선 표 찾기 — 선 그림의 가로·세로 선분을 모아(스냅·잇기) 교차점을 구하고, 교차점으로 칸을, 칸을 이어 표를 짓는다.

pdfplumber 의 TableFinder 「lines」 전략(table.py, utils/clustering.py, utils/geometry.py 일부)을 옮겨 줄였다.
입력을 이 꾸러미의 선 그림(drawings)·글자(rawdict)로 바꾸고, 쓰지 않는 전략(text·explicit)은 뺐다.
더한 것: 선 그림 무리의 경계 사각형을 선분으로 보탬, 쪽 밖으로 나간 선 그림 제외, 열 하나·글자 없는 표 제외, 겹쳐 찍은 글자 하나로.

출처: pdfplumber 0.11.11 (https://github.com/jsvine/pdfplumber), MIT License

The MIT License (MIT)

Copyright (c) 2015, Jeremy Singer-Vine

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
import itertools
from operator import itemgetter

SNAP = 3            # 이 거리 안의 평행 선분은 평균 자리로 모은다
JOIN = 3            # 같은 직선 위 이 거리 안의 선분은 하나로 잇는다
MIN_LEN_PRE = 1     # 모으기 전 버리는 짧은 선분
MIN_LEN = 3         # 모은 뒤 버리는 짧은 선분
ISECT = 3           # 교차로 보는 거리
AXIS_EPS = 1e-3     # 가로·세로 판정 허용 오차(좌표 변환의 부동소수 오차)


# ── 선분 ─────────────────────────────────────────────────────────────
# 선분은 [x0, top, x1, bottom, 방향("h"|"v")] 목록이다.

def _edge(x0, y0, x1, y1):
    if abs(y0 - y1) <= AXIS_EPS:
        y = (y0 + y1) / 2
        return [min(x0, x1), y, max(x0, x1), y, "h"]
    if abs(x0 - x1) <= AXIS_EPS:
        x = (x0 + x1) / 2
        return [x, min(y0, y1), x, max(y0, y1), "v"]
    return None


def edges_from_drawings(drawings, clip=None):
    """선 그림의 직선·사각형 → 가로·세로 선분. 곡선은 쓰지 않는다. clip 이 있으면 그 안으로 자른다."""
    out = []
    for d in drawings:
        for it in d["items"]:
            if it[0] == "l":
                segs = [(it[1].x, it[1].y, it[2].x, it[2].y)]
            elif it[0] == "re":
                r = it[1]
                segs = [(r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1), (r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1)]
            else:
                continue
            for s in segs:
                e = _edge(*s)
                if e is not None:
                    out.append(e)
    if clip is not None:
        cx0, cy0, cx1, cy1 = clip
        kept = []
        for x0, t, x1, b, o in out:
            if o == "h" and cy0 <= t <= cy1 and x1 >= cx0 and x0 <= cx1:
                kept.append([max(x0, cx0), t, min(x1, cx1), b, o])
            elif o == "v" and cx0 <= x0 <= cx1 and b >= cy0 and t <= cy1:
                kept.append([x0, max(t, cy0), x1, min(b, cy1), o])
        out = kept
    return out


def _length(e):
    return e[2] - e[0] if e[4] == "h" else e[3] - e[1]


def _cluster_list(xs, tol):
    if tol == 0 or len(xs) < 2:
        return [[x] for x in sorted(xs)]
    groups, xs = [], sorted(xs)
    cur, last = [xs[0]], xs[0]
    for x in xs[1:]:
        if x <= last + tol:
            cur.append(x)
        else:
            groups.append(cur)
            cur = [x]
        last = x
    groups.append(cur)
    return groups


def _cluster_objects(xs, key, tol):
    cd = {v: i for i, grp in enumerate(_cluster_list(list(set(map(key, xs))), tol)) for v in grp}
    tuples = sorted(((x, cd[key(x)]) for x in xs), key=itemgetter(1))
    return [[x for x, _ in g] for _, g in itertools.groupby(tuples, key=itemgetter(1))]


def _snap(edges, tol):
    """평행 선분 무리를 평균 자리로 옮긴다(가로는 y, 세로는 x)."""
    out = []
    for o, k in (("v", 0), ("h", 1)):
        grp = [e for e in edges if e[4] == o]
        for cl in _cluster_objects(grp, itemgetter(k), tol):
            avg = sum(e[k] for e in cl) / len(cl)
            for e in cl:
                e = list(e)
                e[k] = e[k + 2] = avg
                out.append(e)
    return out


def _join(edges, o, tol):
    """같은 직선 위 선분을 tol 안이면 잇는다."""
    lo, hi = (0, 2) if o == "h" else (1, 3)
    s = sorted(edges, key=itemgetter(lo))
    joined = [list(s[0])]
    for e in s[1:]:
        last = joined[-1]
        if e[lo] <= last[hi] + tol:
            if e[hi] > last[hi]:
                last[hi] = e[hi]
        else:
            joined.append(list(e))
    return joined


def merge_edges(edges, snap=SNAP, join=JOIN):
    if snap > 0:
        edges = _snap(edges, snap)
    key = lambda e: (e[4], e[1] if e[4] == "h" else e[0])
    out = []
    for k, grp in itertools.groupby(sorted(edges, key=key), key=key):
        out += _join(list(grp), k[0], join)
    return out


# ── 교차점·칸·표 ─────────────────────────────────────────────────────

def edges_to_intersections(edges, tol=ISECT):
    """교차점 {(x, y): {"v": [선분 상자], "h": [선분 상자]}}."""
    out = {}
    vs = sorted((e for e in edges if e[4] == "v"), key=itemgetter(0, 1))
    hs = sorted((e for e in edges if e[4] == "h"), key=itemgetter(1, 0))
    for v in vs:
        for h in hs:
            if v[1] <= h[1] + tol and v[3] >= h[1] - tol and v[0] >= h[0] - tol and v[0] <= h[2] + tol:
                d = out.setdefault((v[0], h[1]), {"v": set(), "h": set()})
                d["v"].add(tuple(v[:4]))
                d["h"].add(tuple(h[:4]))
    return out


def intersections_to_cells(isect):
    """교차점으로 가장 작은 칸들을 찾는다 — 왼쪽 위 점에서 아래·오른쪽 점이 같은 선분으로 이어지고 오른쪽 아래 점도 이어질 때."""
    def connects(p1, p2):
        if p1[0] == p2[0] and isect[p1]["v"] & isect[p2]["v"]:
            return True
        return p1[1] == p2[1] and bool(isect[p1]["h"] & isect[p2]["h"])

    points = sorted(isect)
    cells = []
    by_x = {}
    by_y = {}
    for i, p in enumerate(points):
        by_x.setdefault(p[0], []).append(i)
        by_y.setdefault(p[1], []).append(i)
    for i, pt in enumerate(points[:-1]):
        below = [points[j] for j in by_x[pt[0]] if j > i]
        right = [points[j] for j in by_y[pt[1]] if j > i]
        found = None
        for bp in below:
            if not connects(pt, bp):
                continue
            for rp in right:
                if not connects(pt, rp):
                    continue
                br = (rp[0], bp[1])
                if br in isect and connects(br, rp) and connects(br, bp):
                    found = (pt[0], pt[1], br[0], br[1])
                    break
            if found:
                break
        if found:
            cells.append(found)
    return cells


def cells_to_tables(cells):
    """모서리를 함께 쓰는 칸끼리 한 표로 묶는다. 칸 하나뿐인 묶음은 버린다. 위→왼쪽 차례."""
    def corners(b):
        x0, t, x1, bt = b
        return ((x0, t), (x0, bt), (x1, t), (x1, bt))

    remaining = list(cells)
    cur_corners, cur, tables = set(), [], []
    while remaining:
        n0 = len(cur)
        for cell in list(remaining):
            cc = corners(cell)
            if not cur or any(c in cur_corners for c in cc):
                cur_corners |= set(cc)
                cur.append(cell)
                remaining.remove(cell)
        if len(cur) == n0:
            tables.append(list(cur))
            cur_corners.clear()
            cur.clear()
    if cur:
        tables.append(list(cur))
    tables.sort(key=lambda t: min((c[1], c[0]) for c in t))
    return [t for t in tables if len(t) > 1]


class Row:
    def __init__(self, cells):
        self.cells = cells
        real = [c for c in cells if c]
        self.bbox = (min(c[0] for c in real), min(c[1] for c in real), max(c[2] for c in real), max(c[3] for c in real))


class Table:
    """표 — bbox, cells, rows[Row(cells: 칸 상자|None)], row_count, col_count, extract()."""

    def __init__(self, cells, chars):
        self.cells = cells
        self._chars = chars
        self.bbox = (min(c[0] for c in cells), min(c[1] for c in cells), max(c[2] for c in cells), max(c[3] for c in cells))
        xs = sorted(set(c[0] for c in cells))
        rows = []
        for _, rc in itertools.groupby(sorted(cells, key=itemgetter(1, 0)), itemgetter(1)):
            d = {c[0]: c for c in rc}
            rows.append(Row([d.get(x) for x in xs]))
        self.rows = rows
        self.row_count = len(rows)
        self.col_count = len(xs)

    def extract(self):
        chars = self._chars()
        out = []
        for row in self.rows:
            rch = [ch for ch in chars if _inside(ch, row.bbox)]
            out.append([None if cell is None else _text([ch for ch in rch if _inside(ch, cell)]) for cell in row.cells])
        return out


def _inside(ch, b):
    x0, t, x1, bt = ch[1]
    h, v = (x0 + x1) / 2, (t + bt) / 2
    return b[0] <= h < b[2] and b[1] <= v < b[3]


def _text(chars, x_tol=3, y_tol=3):
    """칸 글자 → 글. 윗변이 가까운 글자를 한 줄로 모아 왼쪽부터 놓고, 빈칸 글자나 x_tol 넘는 틈에서 낱말을 끊는다.
    낱말은 빈칸 하나로, 줄은 줄바꿈으로 잇는다(pdfplumber extract_text 기본 동작). 1pt 안에 겹친 같은 글자는 하나만 쓴다."""
    if not chars:
        return ""
    words = []
    for ln in _cluster_objects(chars, lambda ch: ch[1][1], y_tol):
        cur, last = [], None
        for ch in sorted(ln, key=lambda ch: ch[1][0]):
            if last and ch[0] == last[0] and abs(ch[1][0] - last[1][0]) <= 1 and abs(ch[1][1] - last[1][1]) <= 1:
                continue                        # 겹쳐 찍은 같은 글자(가짜 굵게)는 하나로
            last = ch
            if ch[0].isspace():
                if cur:
                    words.append(cur)
                cur = []
                continue
            if cur:
                p = cur[-1][1]
                b = ch[1]
                if b[0] < p[0] or b[0] > p[2] + x_tol or abs(b[1] - p[1]) > y_tol:
                    words.append(cur)
                    cur = []
            cur.append(ch)
        if cur:
            words.append(cur)
    words = [("".join(ch[0] for ch in w), min(ch[1][1] for ch in w)) for w in words]
    return "\n".join(" ".join(t for t, _ in ln) for ln in _cluster_objects(words, itemgetter(1), y_tol))


def clusters(drawings, area, tol=3):
    """서로 tol 안에 닿는 선 그림을 묶은 경계 사각형들 — area 안에 온전히 든 선 그림만 쓰고, 가로·세로 모두 tol 보다 큰 것만.
    선이 빠진 표 바깥 테두리를 이 경계로 채운다."""
    ax0, ay0, ax1, ay1 = area
    out = []
    for d in drawings:
        r = tuple(d["rect"])
        if not (r[0] >= ax0 and r[1] >= ay0 and r[2] <= ax1 and r[3] <= ay1):
            continue
        merged = True
        while merged:
            merged = False
            for k, o in enumerate(out):
                if o[0] - tol <= r[2] and r[0] <= o[2] + tol and o[1] - tol <= r[3] and r[1] <= o[3] + tol:
                    del out[k]
                    r = (min(r[0], o[0]), min(r[1], o[1]), max(r[2], o[2]), max(r[3], o[3]))
                    merged = True
                    break
        out.append(r)
    return [r for r in out if r[2] - r[0] > tol and r[3] - r[1] > tol]


class _Box:
    """clusters 결과를 사각형 선분으로 넘길 때 쓰는 꼴."""
    __slots__ = ("x0", "y0", "x1", "y1")

    def __init__(self, r):
        self.x0, self.y0, self.x1, self.y1 = r


def find(drawings, chars, area, clip=None):
    """선 그림·글자(처음 쓸 때 읽는 함수, [(글자, (x0, y0, x1, y1))])로 표 목록을 찾는다.
    area: 쪽 사각형 — 쪽 밖으로 조금이라도 나간 선 그림(쪽 바탕 등)은 쓰지 않는다. 열이 하나뿐인 표(세로로 쌓인 상자)와 글자가 하나도 없는 표는 버린다."""
    ax0, ay0, ax1, ay1 = area
    drawings = [d for d in drawings if d["rect"][0] >= ax0 and d["rect"][1] >= ay0 and d["rect"][2] <= ax1 and d["rect"][3] <= ay1]
    boxes = clusters(drawings, clip if clip is not None else area)
    extra = [{"items": [("re", _Box(b))]} for b in boxes]
    edges = [e for e in edges_from_drawings(drawings + extra, clip) if _length(e) >= MIN_LEN_PRE]
    edges = [e for e in merge_edges(edges) if _length(e) >= MIN_LEN]
    cells = intersections_to_cells(edges_to_intersections(edges))
    tables = [t for t in (Table(c, chars) for c in cells_to_tables(cells)) if t.col_count > 1]
    if tables:
        cs = [ch for ch in chars() if ch[0].strip()]
        tables = [t for t in tables if any(_inside(ch, t.bbox) for ch in cs)]
    return tables

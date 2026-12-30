"""표와 그은 상자 — 선으로 칸을 나눠 표를 짓고, 그림 칸·선택지 표·〈보기〉 상자를 찾는다."""
import collections
import itertools
import re

from .. import pdfpage
from ..pdfpage import Rect

from ..textlayer.eq_tokens import BAND_REACH, BAR, CELL_GAP, CIRCLED, EQMAP, RAD, inside, is_eq, page_drawings, page_fracs, line_segments
from ..textlayer.eq_decode import mark_units, run_plain
from ..textlayer.eq_geo import BAR_DESC, bar_mates, geo, geo_form


ARROWS = set("←→↑↓↔⇐⇒⇔")                          # 표 칸에서 옆 띄어쓰기를 빈칸 글자로만 정하는 화살표
SCRIPT_RATIO = 0.75                                # 첨자 크기 상한 (바탕 글자 대비) — 첨자는 0.7배 안팎, 수식 속 본문 크기 글은 0.8배 넘는다


def span_html(rows):
    """병합 칸 표 → HTML <table>. rows: 행마다 [(rowspan, colspan, 칸 글)], 병합 칸은 시작하는 행에만."""
    td = lambda rs, cs, t: ("<td" + (f' rowspan="{rs}"' if rs > 1 else "")
                            + (f' colspan="{cs}"' if cs > 1 else "") + f">{t}</td>")
    return "\n".join(["<table>"] + ["<tr>" + "".join(td(*c) for c in r) + "</tr>" for r in rows] + ["</table>"])


def _rule_segs(page, rects):
    """표 영역 안에 그은 선 조각 → (가로 [(y, x 시작, x 끝)], 세로 [(x, y 시작, y 끝)])."""
    x0, y0, x1, y1 = rects[0][0], min(r[1] for r in rects), rects[0][2], max(r[3] for r in rects)
    hs, vs = [], []
    for d in page_drawings(page):
        if d.get("type") == "f":
            continue                            # 칠하기만 한 면(회색 바탕 칸)은 선이 아니다
        for it in d["items"]:
            segs = [(it[1].x, it[1].y, it[2].x, it[2].y)] if it[0] == "l" else \
                [(it[1].x0, it[1].y0, it[1].x1, it[1].y0), (it[1].x0, it[1].y1, it[1].x1, it[1].y1),
                 (it[1].x0, it[1].y0, it[1].x0, it[1].y1), (it[1].x1, it[1].y0, it[1].x1, it[1].y1)] if it[0] == "re" else []
            for a, b, c, e in segs:
                if abs(b - e) < 0.5 and abs(c - a) > 2 and y0 - 3 <= b <= y1 + 3 and min(a, c) < x1 and max(a, c) > x0:
                    hs.append((b, min(a, c), max(a, c)))
                elif abs(a - c) < 0.5 and abs(e - b) > 2 and x0 - 3 <= a <= x1 + 3 and min(b, e) < y1 and max(b, e) > y0:
                    vs.append((a, min(b, e), max(b, e)))
    fr = [k for k, _ in page_fracs(page)] if hs else []        # 칸 글의 분수선은 칸 선이 아니다
    return [h for h in hs if not any(abs(h[0] - y) < 1 and abs(h[1] - a) < 1 and abs(h[2] - b) < 1 for y, a, b in fr)], vs


def _cover(iv, lo=-1e9, hi=1e9):
    """구간 목록이 [lo, hi] 를 덮은 길이 (겹친 조각은 한 번만)."""
    cov, cur = 0.0, None
    for a, b in sorted((max(a, lo), min(b, hi)) for a, b in iv):
        if b <= a:
            continue
        if cur is None or a > cur[1]:
            cov += (cur[1] - cur[0]) if cur else 0
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    return cov + ((cur[1] - cur[0]) if cur else 0)


def _rule_lines(segs, extent, ratio=0.3):
    """같은 자리(2pt 안) 선 조각을 모은 선 [(자리, [(시작, 끝)])] — 덮은 길이가 표 너비(높이) extent 의 ratio 넘는 것만."""
    out = []
    for pos, lo, hi in sorted(segs):
        if out and pos - out[-1][0] <= 2:
            out[-1][1].append((lo, hi))
        else:
            out.append([pos, [(lo, hi)]])
    return [(pos, iv) for pos, iv in out if _cover(iv) > ratio * extent]


def table_rules(page, rects):
    """표 영역 안에 그은 선 → (가로선 y 목록, 세로선 x 목록, 병합 칸 있음). 안쪽 선이 표 너비·높이의 90% 에
    못 미치면(선이 칸 사이에서 끊김) 병합 칸이 있는 표다. 격자(세로선이 있거나 가로선이 둘 이상)가 아니면 선이
    없는 표로 본다 — 가로선 하나뿐인 것은 행 경계가 아니라 열 제목 밑줄이다."""
    x0, y0, x1, y1 = rects[0][0], min(r[1] for r in rects), rects[0][2], max(r[3] for r in rects)
    hs, vs = _rule_segs(page, rects)
    W, Ht = x1 - x0, y1 - y0
    H = [(y, _cover(iv)) for y, iv in _rule_lines(hs, W)]
    V = [(x, _cover(iv)) for x, iv in _rule_lines(vs, Ht)]
    inner_h = [c for y, c in H if y0 + 3 < y < y1 - 3]
    inner_v = [c for x, c in V if x0 + 3 < x < x1 - 3]
    if not (V or len(H) >= 2):
        return [], [], False
    merged = any(c < 0.9 * W for c in inner_h) or any(c < 0.9 * Ht for c in inner_v)
    return [y for y, _ in H], [x for x, _ in V], merged


def table_pictures(page, rects, figs=()):
    """표 영역 안 그림 단위 사각형(위→아래, 왼→오른). figs: 문항의 그림 요소 사각형 — 표 안에 든 것은 그대로 한 단위,
    어느 그림 요소에도 들지 않은 놓인 그림·선 그림은 맞닿은 것끼리 한 단위. 기호 꼴 그림(화살표·원 기호)도 그림이다.
    직선 하나·사각형만 그린 것(칸 테두리·바탕·대각선)은 그림이 아니다."""
    box = lambda b: any((Rect(r) + (-3, -3, 3, 3)).contains(b) for r in rects)
    own = [tuple(f) for f in figs if box(f)]
    raw = [tuple(r) for r in pdfpage.picture_rects(page) if box(r)]
    raw += [tuple(d["rect"]) for d in page_drawings(page) if d["rect"].width > 2 and d["rect"].height > 2
            and box(tuple(d["rect"])) and _drawn_picture(d)]
    units = [r for r in raw if not any((Rect(f) + (-2, -2, 2, 2)).contains(r) for f in own)]
    touch = lambda a, b: a[0] - 2.5 <= b[2] and b[0] - 2.5 <= a[2] and a[1] - 2.5 <= b[3] and b[1] - 2.5 <= a[3]
    while (pair := next(((a, b) for a, b in itertools.combinations(units, 2) if touch(a, b)), None)):
        units = [u for u in units if u not in pair] + [tuple(f(v) for f, v in zip((min, min, max, max), zip(*pair)))]
    return sorted(own + units, key=lambda r: (r[1], r[0]))


def _drawn_picture(d):
    """선 그림 경로가 그림인가 — 곡선이 있거나, 칠한 다각형 중 축에 맞는 사각형이 아닌 것(화살표 머리 등).
    직선만 그은 경로(칸 테두리·대각선 머리칸·빗금)와 사각형만으로 된 경로(re, 또는 선분 꼭짓점이 모두 경로
    사각형의 네 귀퉁이 — 칸 바탕)는 그림이 아니다."""
    kinds = {it[0] for it in d["items"]}
    if kinds - {"l", "re"}:
        return True
    r = d["rect"]
    corner = lambda p: min(abs(p.x - r.x0), abs(p.x - r.x1)) < 0.5 and min(abs(p.y - r.y0), abs(p.y - r.y1)) < 0.5
    box = all(corner(it[1]) and corner(it[2]) for it in d["items"] if it[0] == "l")
    return "f" in d.get("type", "") and "l" in kinds and not box


def _fig_cell(pics, cell):
    """칸 사각형 안에 통째로 든 그림 단위의 표식 「(그림#차례)」 (차례 = pics 안 자리)."""
    return " ".join(f"(그림#{j})" for j, p in enumerate(pics) if Rect(cell).contains(p))


def eq_word_gap(a, b):
    """잇닿은 수식 글자 a, b 가 두 낱말인가(「xM A(aq)」) — 연산 기호 없이 같은 줄의 글자 둘 사이가 벌어졌을 때.
    기울인 글자(사설 영역 글리프) 뒤는 붙여 써도 벌어지므로(「yM」) a 가 곧은 글자일 때만."""
    return (a[0].isalpha() and EQMAP.get(b[0], b[0]).isalpha() and abs(a[3][3] - b[3][3]) < 2
            and b[3][0] - a[3][2] > 0.36 * b[2])


def _cell_fracs(col, spaces):
    """칸 안 분수 → [(분수선 높이, [분수선·분자·분모 글자])]. 분자·분모는 막대 폭 안에서 막대에 가장 가까운 위·아래 한 줄씩 —
    그 아래 줄(「(상댓값)」)은 분수가 아니다. 근호 윗줄은 뺀다."""
    cx = lambda c: (c[3][0] + c[3][2]) / 2
    cy = lambda c: (c[3][1] + c[3][3]) / 2
    _, over = bar_mates([(c[0], c[2], c[3]) for c in col])
    mates = {b[2] for b in over.values()}
    out = []
    for b in col:
        if b[0] != BAR or b[3] in mates:
            continue
        h = b[3][3] - b[3][1]
        kids = [c for c in col if c[0] not in (BAR, RAD) and b[3][0] - 1 <= cx(c) <= b[3][2] + 1 and abs(cy(c) - cy(b)) < h * 0.9 + 6]
        top, rows = max((c[2] for c in kids), default=0), []
        for c in sorted((c for c in kids if c[2] >= 0.85 * top), key=lambda c: (cy(c), c[3][0])):
            if rows and cy(c) - cy(rows[-1][0]) < 4:
                rows[-1].append(c)
            else:
                rows.append([c])
        oy = b[3][3] - BAR_DESC * h         # 막대 원점은 분모 줄 글자 상자 안에 든다
        k = next((i for i, w in enumerate(rows) if any(c[3][1] <= oy <= c[3][3] for c in w) and cy(w[0]) > cy(b)), 0)
        if k:
            near = lambda c: min(range(len(rows)), key=lambda i: abs(cy(rows[i][0]) - cy(c)))
            kids = [c for c in kids if near(c) in (k - 1, k)]
            gaps = [s for s in spaces for w in (rows[k - 1], rows[k])       # 분자·분모 속 빈칸 글자는 조립(geo)이 띄어쓰기로 쓴다
                    if min(map(cx, w)) < cx(s) < max(map(cx, w)) and s[3][1] < cy(w[0]) < s[3][3]]
            gaps += [s for s in spaces if s[3] == b[3]]             # 그은 선 분수 표시(ruled_objects)
            out.append(((cy(rows[k - 1][0]) + cy(rows[k][0])) / 2, [b] + kids + gaps))
    return out


def _cell_kit(cs, spaces=()):
    """표 글자 → (작은 글자 판정, 칸 글자 → 칸 조각 [글 | 수식 글자 목록]). 칸 안 줄은 큰 글자로 나누고,
    분수·근호가 있는 칸은 수식 글자를 빼고 나눠 가까운 줄에 한 수식으로 붙인다.
    spaces: 표 영역의 빈칸 글자 — 화살표 옆 띄어쓰기는 이것으로만 정한다(화살표 글리프는 양옆 여백이 넓어
    시각 간격으로는 띄운 것과 붙인 것이 갈리지 않는다)."""
    cy = lambda c: (c[3][1] + c[3][3]) / 2
    arrow = lambda c: c[0] in ARROWS
    cx = lambda c: (c[3][0] + c[3][2]) / 2
    typed = lambda a, b: any(cx(a) < cx(s) < cx(b) and s[3][1] < cy(b) < s[3][3] for s in spaces)   # 좁은 자간이면 빈칸이 글자와 겹친다
    big = max((c[2] for c in cs if EQMAP.get(c[0], c[0]).isalnum()), default=max(c[2] for c in cs))   # 윗줄·근호 조각은 크기에서 뺀다
    small = lambda c: c[2] < 0.85 * big
    hangul = lambda c: "가" <= c[0] <= "힣"
    # 수식 글꼴로 쓴 한글은 글로(「에너지(eV)」·「a에 연결」) — 다만 바로 앞 바탕 글자의 첨자 크기이고 밑변이 그보다
    # 내려앉은 한글은 아래첨자(「E최대」). 첨자는 바탕의 0.7배 안팎, 수식 속 글은 본문 크기라 0.8배 넘는다
    script = lambda c, ref: ref is not None and c[2] <= SCRIPT_RATIO * ref[2]
    lowered = lambda c, ref: script(c, ref) and c[3][3] > ref[3][3]
    eqc = lambda c, ref=None: is_eq(c[1]) and (not hangul(c) or lowered(c, ref))

    def parts(col):
        frs = _cell_fracs(col, spaces)
        infr = {id(c) for _, cs_ in frs for c in cs_}       # 분자·분모는 한글·본문 글꼴이어도 수식 글자다
        struct = any(c[0] in (BAR, RAD) for c in col)
        base = [c for c in col if not small(c) and id(c) not in infr and not (struct and is_eq(c[1]))] or ([] if infr else [col[0]])
        lns = []                                # 칸 안 줄: 큰 글자의 가운데 높이로
        for c in sorted(base, key=cy):
            if lns and abs(cy(c) - lns[-1][0]) < 4:
                lns[-1][1].append(c)
            else:
                lns.append([cy(c), [c]])
        for y, cs_ in frs:                      # 분수는 같은 높이 줄에 통째로, 없으면 제 줄
            ln = min(lns, key=lambda l: abs(l[0] - y), default=None)
            if ln is None or abs(ln[0] - y) > 8:
                lns.append(ln := [y, []])
            ln[1].extend(c for c in cs_ if not any(c is x for _, w in lns for x in w))
        lns.sort(key=lambda l: l[0])
        for c in col:
            if c not in base and id(c) not in infr:
                min(lns, key=lambda l: abs(l[0] - cy(c)))[1].append(c)
        cell = []
        for _, lc in lns:
            if cell:
                cell.append(" ")
            prev, ref, pe = None, None, False   # pe: 앞 글자가 수식 글자인가, ref: 바로 앞 바탕 글자 (첨자가 아닌 글자)
            for c in sorted(lc, key=lambda c: (c[3][0], c[3][1])):
                e = id(c) in infr or eqc(c, ref)
                if prev is not None and (eq_word_gap(prev, c) and not pe and id(c) not in infr if e and (pe or eqc(prev)) else
                                         typed(prev, c) if arrow(prev) or arrow(c) else c[3][0] - prev[3][2] > 2.0
                                         or typed(prev, c) and not (prev[0].isdigit() and c[0].isascii() and c[0].isalpha())):
                    cell.append(" ")
                if e and cell and isinstance(cell[-1], list):
                    cell[-1].append((c[0], c[2], c[3]))
                else:
                    cell.append([(c[0], c[2], c[3])] if e else c[0])
                prev, pe = c, id(c) in infr
                if not script(c, ref):
                    ref = c
        return cell
    return small, parts


def _cell_str(cell):
    """칸 조각 → 칸 글. 수식을 못 읽으면 None."""
    out = []
    for p in cell:
        if isinstance(p, list) and len([c for c, _, _ in p if c.strip()]) >= 2 \
                and all(c.isascii() and c.isalpha() for c, _, _ in p if c.strip()):
            out.append("".join(c for c, _, _ in p))   # 칸 속 로마자 낱말(「LED」「kg」)은 글
        elif isinstance(p, list):
            g = geo(p)
            if g is None:
                return None
            plain = run_plain(p, g) if "_{" not in g else None    # 본문과 같은 판정(한 글자 변수·「수+단위」는 글)
            if plain is not None and not re.search(r"(?<![A-Za-z])(?:III|II|IV|I)(?![A-Za-z])", plain):   # 로마 숫자 글자(「I」「2I」)는 roman_numerals 가 바꾸지 않게 수식
                out.append(plain)
            else:
                out.append(f"\\( {mark_units(g, [p])} \\)")
        else:
            out.append(p)
    return re.sub(r" +", " ", "".join(out)).strip()


def pdf_table(lines, rects, rules=None, pics=()):
    """표 영역 PDF 글자 → 칸 격자 [[칸 글]]. 행은 그은 가로선 사이(rules, 없으면 가운데 높이), 칸은 CELL_GAP 넘는
    가로 간격으로 나눈다. 한 칸 안 여러 줄(「B의 / 운동 방향」)은 이어 쓰고, 첨자처럼 작은 글자는 가까운 줄에 붙인다.
    첫 줄(머리)만 왼쪽 위 빈칸 하나가 모자랄 수 있다. 칸 수가 어긋나거나(병합) 수식을 못 읽으면 None.
    pics: 표 안 그림 단위(table_pictures) — 그은 선으로 둘러싸인 칸에 통째로 든 그림은 칸 글 뒤에 「(그림#차례)」."""
    cy = lambda c: (c[3][1] + c[3][3]) / 2
    cs = sorted((c for ln in lines for c in ln if inside(c[3], rects) and c[0].strip()), key=cy)
    if not cs:
        return None
    small, parts = _cell_kit(cs, [c for ln in lines for c in ln if inside(c[3], rects) and not c[0].strip()])
    rows, spans = [], []                        # spans: 행마다 위아래 가로선 (가로선으로 나눈 행만)
    hrule, vrule, merged = rules or ([], [], False)
    if merged:
        return None                             # 병합 칸 표는 마크다운으로 못 담는다 — span_table(HTML rowspan·colspan)
    inner = [y for y in hrule if cs[0][3][1] < y < cs[-1][3][3]]
    vin = [x for x in vrule if min(c[3][0] for c in cs) < x < max(c[3][2] for c in cs)]
    if inner:                                   # 가로선 사이가 한 행
        bounds = [-1e9] + inner + [1e9]
        for k in range(len(bounds) - 1):
            ch = [c for c in cs if bounds[k] <= cy(c) < bounds[k + 1]]
            if ch:
                rows.append(ch)
                spans.append(bounds[k:k + 2])
    else:
        for c in cs:
            if rows and abs(cy(c) - cy(rows[-1][0])) < 4:
                rows[-1].append(c)
            else:
                rows.append([c])
        joined = []                             # 작은 글자만 든 줄(첨자 줄)은 가까운 위 줄에 붙인다
        for r in rows:
            if joined and all(small(c) for c in r):
                joined[-1] += r
            else:
                joined.append(r)
        rows = joined
    grid = []
    X0, Y0, X1, Y1 = min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects)
    for i, ch in enumerate(rows):
        cols = []                               # 칸: 세로선 사이, 세로선이 없으면 x 로 이어진 글자 묶음
        if vin:
            vb = [-1e9] + vin + [1e9]
            cx = lambda c: (c[3][0] + c[3][2]) / 2
            cols = [[c for c in ch if vb[k] <= cx(c) < vb[k + 1]] for k in range(len(vb) - 1)]
            if spans:                           # 칸에 통째로 든 그림은 칸 글 뒤 표식 — 그림만 든 칸도 칸이다
                cell = lambda k: (max(vb[k], X0) - 2, max(spans[i][0], Y0) - 2, min(vb[k + 1], X1) + 2, min(spans[i][1], Y1) + 2)
                cols = [(c, _fig_cell(pics, cell(k))) for k, c in enumerate(cols)]
            cols = [c for c in cols if c and (not isinstance(c, tuple) or any(c))]
        else:
            for c in sorted(ch, key=lambda c: c[3][0]):
                if cols and c[3][0] - max(d[3][2] for d in cols[-1]) <= CELL_GAP:
                    cols[-1].append(c)
                else:
                    cols.append([c])
        cols = [col if isinstance(col, tuple) else (col, "") for col in cols]
        cells = [parts(col) if col else [] for col, _ in cols]
        row = [_cell_str(cell) for cell in cells]
        if None in row:
            return None
        row = [" ".join(x for x in (t, m) if x) for t, (_, m) in zip(row, cols)]
        grid.append(row)
    if len(grid) < 2:
        return None
    n = max(len(r) for r in grid)
    if len(grid[0]) == n - 1:
        grid[0] = [""] + grid[0]
    return grid if all(len(r) == n for r in grid) and n >= 2 else None


def span_table(page, lines, rects, pics=()):
    """그은 선으로 칸을 나눈 표 → 묶인 칸이 있으면 HTML <table> (rowspan·colspan, span_html), 없으면 마크다운. span_grid 참고."""
    g = span_grid(page, lines, rects, pics=pics)
    if g is None:
        return None
    nr, spans = g[0], g[1]
    rows = [[(rs, ks, s) for _, _, rs, ks, s, _ in sorted(x for x in spans if x[0] == i)] for i in range(nr)]
    if all(rs == ks == 1 for r in rows for rs, ks, _ in r):
        return md_table([[s for _, _, s in r] for r in rows])       # 묶인 칸이 없으면(빈칸만 있는 표) 마크다운
    if not all(rows):
        return None                             # 행 전체가 위 칸에 묶이면 행 수가 어긋난다
    return span_html(rows)


def _grid_lines(page, rects):
    """표 격자 → (세로 경계 X, 가로 경계 Y, 가로선 {y: 구간}, 세로선 {x: 구간}). 표 틀은 맨 위·아래 가로선과 가로선 양 끝.
    격자를 못 세우면 None."""
    x0, y0, x1, y1 = rects[0][0], min(r[1] for r in rects), rects[0][2], max(r[3] for r in rects)
    hs, vs = _rule_segs(page, rects)
    H, V = _rule_lines(hs, x1 - x0), _rule_lines(vs, y1 - y0)
    if len(H) < 2:
        return None
    left = min(lo for _, iv in H for lo, _ in iv)
    right = max(hi for _, iv in H for _, hi in iv)
    X = [left] + [x for x, _ in V if left + 3 < x < right - 3] + [right]
    if len(X) < 3:
        return None                             # 안쪽 세로선이 없으면 열을 선으로 못 가른다
    # 칸 경계는 끝이 격자선에 닿는다 — 짧아도 양 끝이 닿으면 경계(머리칸 하나를 나눈 선)고, 길어도 어느 끝도 닿지 않으면
    # 아니다(칸 글의 밑줄, 분수선, 네모 「㉡」)
    near = lambda v, P: any(abs(v - p) <= 2 for p in P)
    touch = lambda iv, P, f: f(near(v, P) for lo_hi in iv for v in lo_hi)
    H = [(y, iv) for y, iv in _rule_lines(hs, x1 - x0, 0)
         if touch(iv, X, any) and _cover(iv) > 0.3 * (x1 - x0) or any(touch([p], X, all) for p in iv)]
    Y = [y for y, _ in H]
    if len(Y) < 2:
        return None
    V = [(x, iv) for x, iv in _rule_lines(vs, y1 - y0, 0) if left + 3 < x < right - 3 and
         (touch(iv, Y, any) and _cover(iv) > 0.3 * (y1 - y0) or any(touch([p], Y, all) for p in iv))]
    X = [left] + [x for x, _ in V] + [right]
    if len(X) < 3:
        return None
    return X, Y, dict(H), dict(V)


def _merged_cells(X, Y, hl, vl):
    """기본 칸 묶음 {대표 칸: [기본 칸]} — 이웃 기본 칸 사이 경계에 선이 절반 넘게 그어지지 않았으면 한 칸."""
    nr, nc = len(Y) - 1, len(X) - 1
    vline = lambda i, j: X[j + 1] in vl and _cover(vl[X[j + 1]], Y[i], Y[i + 1]) > 0.5 * (Y[i + 1] - Y[i])
    hline = lambda i, j: _cover(hl[Y[i + 1]], X[j], X[j + 1]) > 0.5 * (X[j + 1] - X[j])
    root = {(i, j): (i, j) for i in range(nr) for j in range(nc)}

    def find(k):
        while root[k] != k:
            k = root[k]
        return k
    for i in range(nr):
        for j in range(nc):
            if j + 1 < nc and not vline(i, j):
                root[find((i, j + 1))] = find((i, j))
            if i + 1 < nr and not hline(i, j):
                root[find((i + 1, j))] = find((i, j))
    groups = collections.defaultdict(list)
    for k in root:
        groups[find(k)].append(k)
    return groups


def span_grid(page, lines, rects, text=True, pics=()):
    """병합 칸 표 → (행 수, [(r0, c0, rowspan, colspan, 글, 칸 사각형)]). text=False 면 칸 글을 짓지 않는다(글 None,
    수식을 못 읽어도 칸 모양은 낸다). 그은 가로선 y·세로선 x 로 기본 칸을 잡고,
    이웃 기본 칸 사이 경계의 절반 넘게 선이 없으면 한 칸으로 묶는다. 표 틀은 맨 위·아래 가로선과 가로선 양 끝
    (바깥 세로선이 없는 표). 묶음이 직사각형이 아니거나, 빈 행·열이 생기거나(칸 선이 아닌 밑줄 등),
    표 글자가 틀 밖에 있거나, 수식을 못 읽으면 None. pics: pdf_table 과 같은 그림 단위 — 칸에 통째로 든 그림은 칸 글 뒤 표식."""
    grid = _grid_lines(page, rects)
    if grid is None:
        return None
    X, Y, hl, vl = grid
    left, right = X[0], X[-1]
    cx = lambda c: (c[3][0] + c[3][2]) / 2
    cy = lambda c: (c[3][1] + c[3][3]) / 2
    cs = [c for ln in lines for c in ln if inside(c[3], rects) and c[0].strip()]
    if not cs or any(not (left < cx(c) < right and Y[0] < cy(c) < Y[-1]) for c in cs):
        return None
    nr, nc = len(Y) - 1, len(X) - 1
    band = lambda v, B: next(k for k in range(len(B) - 1) if v < B[k + 1])
    at = collections.defaultdict(list)          # 기본 칸 → 글자
    for c in cs:
        at[band(cy(c), Y), band(cx(c), X)].append(c)
    held = set(at) | {(band((p[1] + p[3]) / 2, Y), band((p[0] + p[2]) / 2, X)) for p in pics
                      if left < (p[0] + p[2]) / 2 < right and Y[0] < (p[1] + p[3]) / 2 < Y[-1]}     # 그림만 든 칸도 빈 행·열이 아니다
    if any(not any((i, j) in held for j in range(nc)) for i in range(nr)) or \
            any(not any((i, j) in held for i in range(nr)) for j in range(nc)):
        return None
    groups = _merged_cells(X, Y, hl, vl)
    _, parts = _cell_kit(cs, [c for ln in lines for c in ln if inside(c[3], rects) and not c[0].strip()])
    spans = []
    for g in groups.values():
        r0, r1 = min(i for i, _ in g), max(i for i, _ in g)
        c0, c1 = min(j for _, j in g), max(j for _, j in g)
        if len(g) != (r1 - r0 + 1) * (c1 - c0 + 1):
            return None
        col = [c for k in g for c in at.get(k, [])]
        cell = parts(col) if col else []
        s = _cell_str(cell) if text else None
        if s is None and text:
            return None
        if text:
            s = " ".join(x for x in (s, _fig_cell(pics, (X[c0] - 2, Y[r0] - 2, X[c1 + 1] + 2, Y[r1 + 1] + 2))) if x)
        spans.append((r0, c0, r1 - r0 + 1, c1 - c0 + 1, s, (X[c0], Y[r0], X[c1 + 1], Y[r1 + 1])))
    return nr, spans


def choice_table(lines, R, head_out=None):
    """열 제목이 있는 표 꼴 선택지 → 격자 [["", 제목…], [번호, 칸…]]. 행은 원문자 번호 줄(분수는 BAND_REACH 안),
    한 줄에 번호가 여럿이면 번호 x 로 단을 나눈다. 제목은 첫 번호 줄 위(요소 위 한 줄까지)에서 단마다 같아야 하고,
    칸은 가장 가까운 제목 열로. 꼴이 맞지 않거나 수식을 못 읽으면 None.
    head_out: 표로 만들면 제목 글자 상자를 덧붙인다 — 요소 밖 제목 줄을 발문에서 빼는 데 쓴다."""
    x0, y0, x1, y1 = R[0][0] - 3, min(r[1] for r in R), R[0][2] + 3, max(r[3] for r in R) + 3
    cy = lambda c: (c[3][1] + c[3][3]) / 2
    cs = [c for ln in lines for c in ln if c[0].strip() and x0 <= c[3][0] <= x1 and c[3][3] <= y1]   # 글자 시작이 요소 안(끝 글자가 상자 밖으로 조금 나가도)
    nums = sorted([c for c in cs if CIRCLED.fullmatch(c[0]) and c[3][1] >= y0 - 3], key=lambda c: c[0])
    if len(nums) < 3 or len({c[0] for c in nums}) != len(nums):
        return None
    top = min(cy(c) for c in nums)
    first = min(c[3][1] for c in nums)
    cs = [c for c in cs if top - 3 * c[2] < cy(c)                # 첫 번호 줄 위 세 글자 높이까지 (제목 줄)
          and not (c[0] == BAR and c[3][3] - BAR_DESC * (c[3][3] - c[3][1]) < first + 1)]     # 제목 밑줄은 글이 아니다
    starts = sorted({round(c[3][0]) for c in nums})
    starts = [x for i, x in enumerate(starts) if i == 0 or x - starts[i - 1] > 20]
    seg = lambda c: max(i for i, x in enumerate(starts) if c[3][0] >= x - 3) if c[3][0] >= starts[0] - 3 else 0

    def clusters(ch):                           # x 간격 CELL_GAP 넘는 곳에서 칸을 나눈다 → [[글자]]
        out = []
        for c in sorted(ch, key=lambda c: c[3][0]):
            if out and c[3][0] - max(d[3][2] for d in out[-1]) <= CELL_GAP:
                out[-1].append(c)
            else:
                out.append([c])
        return out

    def text(ch):                               # 칸 글 — 수식 글자는 이어진 구간마다 조립
        parts, run, prev = [], [], None
        for c in sorted(ch, key=lambda c: c[3][0]) + [None]:
            if run and (c is None or not is_eq(c[1]) or eq_word_gap(prev, c)):
                g = geo(run)
                if g is None:
                    raise ValueError
                parts.append(geo_form(run, g))
                run = []
            if c is None:
                break
            if prev is not None and c[3][0] - prev[3][2] > 2.0 and not (is_eq(c[1]) and run):
                parts.append(" ")
            if is_eq(c[1]):
                run.append((c[0], c[2], c[3]))
            else:
                parts.append(c[0])
            prev = c
        return "".join(parts).strip()
    own = {}                                    # 글자 → 번호 (가까운 줄, 같은 단)
    for c in cs:
        n = min(nums, key=lambda n: (round(abs(cy(n) - cy(c))), seg(n) != seg(c)))
        if c not in nums and abs(cy(n) - cy(c)) <= BAND_REACH:
            own[id(c)] = n
    head = [c for c in cs if c not in nums and id(c) not in own and cy(c) < top]
    if len(own) + len(head) + len(nums) != len(cs):
        return None
    line_of = {id(c): ln for ln in lines for c in ln}
    if any(d[0].strip() and not (x0 <= d[3][0] <= x1) for h in head for d in line_of.get(id(h), [])):
        return None                             # 제목 줄이 요소 밖으로 이어진다 — 열 제목이 아니라 발문 줄
    heads = [[h for h in clusters([c for c in head if seg(c) == i])] for i in range(len(starts))]
    try:
        names = [[text(h) for h in hs] for hs in heads]
        if len(names[0]) < 1 or any(n != names[0] for n in names):
            return None
        if any(re.search(r"(?:\?|[가-힣]\.)\)?\s*$", n) for n in names[0]):
            return None                         # 열 제목이 아니라 발문 끝 줄(「…옳은 것은?」)이 번호 줄 바로 위에 있는 문장형 선택지
        grid = [[""] + names[0]]
        for n in nums:
            i = seg(n)
            hx = [(min(c[3][0] for c in h) + max(c[3][2] for c in h)) / 2 for h in heads[i]]
            row = [[] for _ in hx]
            for cl in clusters([c for c in cs if own.get(id(c)) is n]):
                mx = (min(c[3][0] for c in cl) + max(c[3][2] for c in cl)) / 2
                row[min(range(len(hx)), key=lambda k: abs(hx[k] - mx))] += cl
            if not all(row):
                return None
            grid.append([n[0]] + [text(cl) for cl in row])
    except ValueError:
        return None
    if head_out is not None:
        head_out += [list(c[3]) for c in head]
    return grid


def drawn_boxes(page):
    """쪽에 그은 상자 [x0, y0, x1, y1] — 위아래 끝이 같은 세로선 둘 이상(바깥 둘이 좌우 변)과, 그 x 범위를 절반 넘게
    덮는 위·아래 가로선(〈보기〉 제목 자리에서 끊긴 조각 포함)."""
    segs = line_segments(page)
    vs = collections.defaultdict(set)
    for x0, y0, x1, y1 in segs:
        if abs(x0 - x1) < 0.5 and abs(y1 - y0) > 10:
            vs[(round(min(y0, y1), 1), round(max(y0, y1), 1))].add(round(x0, 1))
    hs = [(min(x0, x1), max(x0, x1), (y0 + y1) / 2) for x0, y0, x1, y1 in segs if abs(y0 - y1) < 0.5 and abs(x1 - x0) > 3]

    def edge(y, a, b):
        cover = sum(max(0, min(b, h1) - max(a, h0)) for h0, h1, hy in set(hs) if abs(hy - y) < 1.5)
        return cover > 0.5 * (b - a)
    out = []
    for (y0, y1), xs in vs.items():
        a, b = min(xs), max(xs)
        if b - a > 10 and edge(y0, a, b) and edge(y1, a, b):
            out.append([a, y0, b, y1])
    return out


def box_title(lines, box):
    """상자 윗변에 걸친 〈보기〉 제목의 윗변 y (본문 글자 「보」「기」가 윗변 높이·상자 폭 안). 없으면 None."""
    ch = [c for ln in lines for c in ln if c[0] in "보기" and box[0] < c[3][0] < box[2] and c[3][1] - 8 < box[1] < c[3][3] + 8]
    return min(c[3][1] for c in ch) if {"보", "기"} <= {c[0] for c in ch} else None


def md_table(grid):
    """격자 → 마크다운 표. 칸 글에 「|」(절댓값)가 있으면 칸이 갈리므로 HTML 표."""
    if any("|" in s for r in grid for s in r):
        return span_html([[(1, 1, s) for s in r] for r in grid])
    out = ["| " + " | ".join(r) + " |" for r in grid]
    return "\n".join(out[:1] + ["| " + " | ".join(["---"] * len(grid[0])) + " |"] + out[1:])

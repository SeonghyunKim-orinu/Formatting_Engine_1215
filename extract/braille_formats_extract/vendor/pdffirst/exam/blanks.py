"""네모 빈칸 — 그은 상자 안 빈칸 글을 찾아 글 속 자리에 표식으로."""
import collections
import re

from .. import pdfpage
from ..pdfpage import Rect

from ..textlayer.eq_tokens import ARROW, BAR, BRACE, EQ_FONTS, EQMAP, LABEL, MATH, OPS, RAD, TEXT_CLASSES, line_segments


BLANK = re.compile(r"[㉠-㉻A-Z]|\(" + LABEL + r"\)")     # 네모 빈칸 글 — 한 글자(㉠·A)나 표지 「(가)」
SPAN_GLYPHS = {BAR, RAD, ARROW} | set(OPS) | BRACE           # 글리프 상자가 잉크보다 큰 수식 구조 글자 (분수선·근호·Σ·중괄호)


def blank_boxes(page, lines=None):
    """글 줄 속 네모 빈칸 [(x0, y0, x1, y1, 글)] (한글 점자 제73항 [붙임] 네모 빈칸) — 위아래 끝이 같은 이웃한 세로선 둘과
    그 사이를 덮는 위·아래 가로선으로 만든 사각형이 빈칸 글(BLANK)만 둘러싼 것. 상자 높이는 안 글자 크기의 1~2배
    (폭은 보지 않는다 — 답을 적을 빈칸은 길다), 변에 걸친 글자 없음(수식 구조 글자는 글리프 상자가 커서
    빼고 본다), 변이 상자 밖으로 이어지지 않음(표 칸은 이웃 칸과 변을 함께 쓴다). 한 줄에 상자가 여럿이어도 상자마다
    따로 잡는다(drawn_boxes 는 같은 높이 세로선을 하나로 묶는다)."""
    if lines is None:                           # 한 글자 빈칸(mark_blanks) — 세로로 쌓인 글자도 보도록 rawdict 그대로
        chars = [(EQMAP.get(c["c"], c["c"]), sp["size"], Rect(c["bbox"])) for b in pdfpage.text(page, "rawdict")["blocks"]
                 for l in b.get("lines", []) for sp in l["spans"] for c in sp["chars"] if c["c"].strip() and c["c"] not in SPAN_GLYPHS]
    else:
        chars = [(EQMAP.get(c[0], c[0]), c[2], Rect(c[3])) for ln in lines for c in ln if c[0].strip() and c[0] not in SPAN_GLYPHS]
    segs = line_segments(page, stroked=True)            # 빈칸 상자는 그은 테두리 — 칠한 면은 테두리가 아니다
    vs = collections.defaultdict(set)
    for x0, y0, x1, y1 in segs:
        if abs(x0 - x1) < 0.5 and abs(y1 - y0) > 3:
            vs[(round(min(y0, y1), 1), round(max(y0, y1), 1))].add(round(x0, 1))
    hs = set((min(x0, x1), max(x0, x1), (y0 + y1) / 2) for x0, y0, x1, y1 in segs if abs(y0 - y1) < 0.5 and abs(x1 - x0) > 3)
    vl = set((min(y0, y1), max(y0, y1), x0) for x0, y0, x1, y1 in segs if abs(x0 - x1) < 0.5)
    edge = lambda y, a, b: sum(max(0, min(b, h1) - max(a, h0)) for h0, h1, hy in hs if abs(hy - y) < 1.5) > 0.9 * (b - a)
    # 변의 연장 — 변과 같은 직선 위 선분이 변에 닿으면서 상자 모서리 밖으로 나간다
    runs_on = lambda ls, v, a, b: any(abs(w - v) < 1 and p <= b + 1 and q >= a - 1 and (p < a - 1.5 or q > b + 1.5) for p, q, w in ls)
    out = []
    for (y0, y1), xs in vs.items():
        xs = sorted(xs)
        for a, b in zip(xs, xs[1:]):            # 이웃한 세로선 짝 — 위아래 변이 이어져 있어야 상자
            if not (edge(y0, a, b) and edge(y1, a, b)):
                continue
            ins = sorted((c for c in chars if a < (c[2].x0 + c[2].x1) / 2 < b and y0 < (c[2].y0 + c[2].y1) / 2 < y1),
                         key=lambda c: c[2].x0)
            txt = "".join(c[0] for c in ins)
            if not ins or not BLANK.fullmatch(txt):
                continue
            size = max(c[1] for c in ins)
            cross = any(min(b, c[2].x1) - max(a, c[2].x0) > 1 and min(y1, c[2].y1) - max(y0, c[2].y0) > 1 for c in chars
                        if not any(c is x for x in ins))
            if not size <= y1 - y0 <= 2 * size or cross \
                    or runs_on(hs, y0, a, b) or runs_on(hs, y1, a, b) or runs_on(vl, a, y0, y1) or runs_on(vl, b, y0, y1):
                continue
            out.append((a, y0, b, y1, txt))
    return out


def blank_atoms(page, lines):
    """표지 네모 빈칸 「(가)」을 수식 글자 하나 「\\boxed{(가)}」로 — 상자 안 글자를 빼고 상자 자리에 넣는다. 수식 글꼴이라
    이웃 수식 글자와 한 수식이 되고(「x=\\boxed{(가)}」, 분모·첨자 자리도), 홀로면 「\\( \\boxed{(가)} \\)」 —
    검증 정규화가 OCR 표기와 같게 보는 꼴이라 검증 전에 둔다. 한 글자 빈칸(㉠)은 mark_blanks 몫. 상자에 바로 붙은 그은 가로선은
    분수선 글자로 — 상자가 분자·분모에 든 분수는 분수선을 글리프가 아닌 선으로 그린다."""
    boxes = [b for b in blank_boxes(page, lines) if len(b[4]) > 1]
    if not boxes:
        return lines
    inbox = lambda c, x: c[0].strip() and c[0] not in SPAN_GLYPHS and x[0] < (c[3][0] + c[3][2]) / 2 < x[2] \
        and x[1] < (c[3][1] + c[3][3]) / 2 < x[3]
    out = [list(ln) for ln in lines]
    segs = line_segments(page, stroked=True)
    for x0, y0, x1, y1, txt in boxes:
        hit = [(i, c) for i, ln in enumerate(out) for c in ln if inbox(c, (x0, y0, x1, y1))]
        if not hit:
            continue
        size = max(c[2] for _, c in hit)
        k = collections.Counter(i for i, _ in hit).most_common(1)[0][0]
        out = [[c for c in ln if not inbox(c, (x0, y0, x1, y1))] for ln in out]
        out[k].append((f"\\boxed{{{txt}}}", EQ_FONTS[0], size, (x0, y0, x1, y1)))
        for a, ya, b, yb in segs:               # 분수선: 상자 폭을 덮고 위나 아래 변에 글자 크기 0.3배 안으로 붙은 가로선
            gap = min(abs(ya - y0), abs(ya - y1))
            if abs(ya - yb) < 0.5 and min(a, b) <= x0 + 0.5 and max(a, b) >= x1 - 0.5 and 0.5 < gap <= 0.3 * size \
                    and not any(c[0] == BAR and abs(c[3][0] - min(a, b)) < 1 and c[3][1] < ya < c[3][3] for ln in out for c in ln):
                out[k].append((BAR, EQ_FONTS[0], size, (min(a, b), ya - size / 2, max(a, b), ya + size / 2)))
        out[k].sort(key=lambda c: c[3][0])
    return out


def mark_blanks(page, out):
    """네모 빈칸 안 글자를 \\( \\boxed{㉠} \\) 로 — 상자가 든 글 요소에서 그 글자가 PDF 에 나온 차례(줄 위→아래, 왼→오른)와
    글의 차례를 맞대 몇 번째가 상자 안인지 정한다. 개수가 다르면 그 글자는 두지 않는다."""
    boxes = [b for b in blank_boxes(page) if len(b[4]) == 1]
    if not boxes:
        return out
    rect = lambda bb: bb if bb and isinstance(bb[0], (list, tuple)) else [bb]
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    elems = [(gi, k, r) for gi, (c, items) in enumerate(out) if c in TEXT_CLASSES for k, (bb, t) in enumerate(items)
             if isinstance(t, str) for r in rect(bb) if r]
    # 표·그림 요소 영역 안 글자는 세지 않는다 — 글상자 영역이 안쪽 표(「[실험 결과]」 머리의 ㉠)까지 덮는다
    other = [r for c, items in out if c not in TEXT_CLASSES for bb, _ in items for r in rect(bb) if r]
    inside = lambda r, a: a[0] <= (r.x0 + r.x1) / 2 <= a[2] and a[1] <= (r.y0 + r.y1) / 2 <= a[3]
    chars = [(EQMAP.get(c["c"], c["c"]), Rect(c["bbox"])) for b in pdfpage.text(page, "rawdict")["blocks"]
             for l in b.get("lines", []) for sp in l["spans"] for c in sp["chars"] if c["c"].strip()]
    chars = [(c, r) for c, r in chars if not any(inside(r, a) for a in other)]
    todo = collections.defaultdict(lambda: collections.defaultdict(set))    # (gi, k) → 글자 → 상자 안 차례
    for x0, y0, x1, y1, ch in boxes:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        own = sorted((e for e in elems if e[2][0] <= cx <= e[2][2] and e[2][1] <= cy <= e[2][3]), key=lambda e: area(e[2]))
        if not own:
            continue
        gi, k, _ = own[0]
        rs = [r for g2, k2, r in elems if (g2, k2) == (gi, k)]
        seen = _reading_order(r for c, r in chars if c == ch and any(a[0] <= (r.x0 + r.x1) / 2 <= a[2] and a[1] <= (r.y0 + r.y1) / 2 <= a[3]
                                                                for a in rs))
        idx = [i for i, r in enumerate(seen) if x0 < (r.x0 + r.x1) / 2 < x1 and y0 < (r.y0 + r.y1) / 2 < y1]
        if idx:
            todo[(gi, k)][ch].add((idx[0], len(seen)))
    out = [(c, list(items)) for c, items in out]
    for (gi, k), per in todo.items():
        bb, t = out[gi][1][k]
        for ch, marks in per.items():
            n = {m[1] for m in marks}
            occ = list(_glyph_occ(t, ch))
            if len(n) != 1 or len(occ) != n.pop():
                continue                        # 글과 PDF 의 글자 수가 다르다 — 어느 것인지 모른다
            for i in sorted((m[0] for m in marks), reverse=True):
                a, b, whole = occ[i]
                if whole:
                    t = t[:a] + f"\\( \\boxed{{{ch}}} \\)" + t[b:]
        out[gi][1][k] = (bb, t)
    return out


def _reading_order(rs):
    """글자 사각형 → 줄 위→아래, 줄 안 왼→오른. 가운데 높이가 줄 첫 글자와 반 글자 높이 안이면 같은 줄."""
    lines = []
    for r in sorted(rs, key=lambda r: (r.y0 + r.y1) / 2):
        cy = (r.y0 + r.y1) / 2
        if lines and cy - lines[-1][0] < (r.y1 - r.y0) / 2:
            lines[-1][1].append(r)
        else:
            lines.append((cy, [r]))
    return [r for _, ln in lines for r in sorted(ln, key=lambda r: r.x0)]


def _glyph_occ(t, ch):
    """글 t 에서 글자 ch 가 나온 자리 (시작, 끝, 바꿀 수 있는지) — 홀로 선 글자이거나 그 글자만 든 수식이면 바꿀 수 있다.
    다른 수식·낱말 속(「m_{A}」「AB」)도 차례를 세려고 함께 낸다."""
    pos = 0
    for m in list(MATH.finditer(t)) + [None]:
        seg_end = m.start() if m else len(t)
        for g in re.finditer(re.escape(ch), t[pos:seg_end]):
            a = pos + g.start()
            lone = not (a > 0 and re.match(r"[A-Za-z0-9]", t[a - 1])) and not re.match(r"[A-Za-z0-9]", t[a + 1:a + 2])
            yield a, a + 1, lone
        if m:
            inner = re.sub(r"^\\[(\[]\s*|\s*\\[)\]]$", "", m[0])
            for _ in re.finditer(re.escape(ch), inner):
                yield m.start(), m.end(), inner.strip() == ch
            pos = m.end()

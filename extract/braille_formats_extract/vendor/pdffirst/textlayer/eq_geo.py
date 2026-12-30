"""수식 2차원 조립 — 글자 좌표로 분수·첨자·근호·연립식을 짓고, 쪽의 수식 개체를 찾는다."""
import collections
import itertools
import functools
import re

from .. import pdfpage

from ..textlayer.eq_tokens import ARROW, BAR, BRACE, EQ_FONTS, EQMAP, HANGUL_EQ_GAP, HANGUL_GAP, JOIN_HEAD, OPS, PIECES, RAD, char_key, is_eq, page_fracs, line_segments, math_text_on
from ..textlayer.eq_decode import decode, mark_units, run_base, run_plain


def _cx(b):
    return (b[0] + b[2]) / 2


def _cy(b):
    return (b[1] + b[3]) / 2


def eq_objects(page):
    """수식 개체 — 한컴 PDF 는 수식 하나의 글자를 출력 순서에서 잇달아 찍는다. 본문 글자 사이의 수식 글꼴 글자 묶음 하나가
    개체 하나다. → (objs {(글자, bbox): 개체 번호}, anchors {개체 번호: (앞 본문 글자, 뒤 본문 글자)}) — 키는 page_lines 글자와
    같은 (c, bbox). 개체는 요소 상자 경계(분자 위첨자·lim 아래첨자가 상자 밖)나 높이 띠로 쪼개지 않는다."""
    at, size = _rawdict_chars(page)
    flat = [(k, is_eq(sp["font"])) for sp in pdfpage.trace(page) for ch in sp["chars"]
            if (k := at.get((chr(ch[0]), round(ch[2][0], 1), round(ch[2][1], 1)))) is not None]
    objs, anchors, seqs, n = _group_objects(flat, size)
    _split_rows(page, objs, anchors, seqs, n)
    return objs, anchors


def _rawdict_chars(page):
    """쪽 글자 → (at {(c, 원점 x, 원점 y): (c, bbox)}, size {(c, bbox): 글자 크기}). texttrace 와 rawdict 는 bbox 가 달라 원점으로 맞춘다."""
    at, size = {}, {}
    for b in pdfpage.text(page, "rawdict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                for c in s["chars"]:
                    at[(c["c"], round(c["origin"][0], 1), round(c["origin"][1], 1))] = (c["c"], c["bbox"])
                    size[(c["c"], c["bbox"])] = s["size"]
    return at, size


def _ahead(flat, i):
    """i 뒤 첫 수식 글자까지 낀 본문 글자, 그 수식 글자(없으면 None)."""
    j = next((j for j in range(i + 1, len(flat)) if flat[j][1] and flat[j][0][0].strip()), len(flat))
    return [k for k, _ in flat[i + 1:j] if k[0].strip()], flat[j][0] if j < len(flat) else None


def _union(box, bb):
    """두 상자를 덮는 상자."""
    return [min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3])]


def _group_objects(flat, size):
    """찍힌 차례 글자 [(key, 수식 글꼴인가)] → (objs, anchors, seqs {개체: 찍힌 차례의 글자·빈칸 ((c, bbox), 크기)}, 마지막 개체 번호)."""
    objs, anchors, cur, prev, n, box = {}, {}, None, None, 0, None
    seqs = collections.defaultdict(list)
    for i, (k, eq) in enumerate(flat):
        if eq:
            bb = k[1]
            # 본문 글자 없이 이어 찍힌 수식이라도 멀리 떨어지면 다른 개체 (표 칸 수식 → 다음 줄 첫 수식)
            # 상자 사이 간격으로 잰다 — 분수선 글리프는 폭이 넓어 가운데로 재면 바로 옆 lim 과도 멀어 보인다
            if cur is not None and k[0].strip() and not (max(0, bb[0] - box[2], box[0] - bb[2]) <= 25
                                                         and max(0, bb[1] - box[3], box[1] - bb[3]) <= 20):
                cur = None
            if cur is None:
                n += 1
                cur, box = n, list(bb)
                anchors[cur] = [prev, None]
            elif k[0].strip():
                box = _union(box, bb)
            objs[k] = cur
            seqs[cur].append((k, size[k]))
        elif k[0] == "′" and cur is not None:
            pass                                # 본문 글꼴 프라임은 sub_marks 가 앞 수식 글자에 붙인다 — 개체를 끊지 않는다
        elif k[0].strip() and cur is not None and (in_slot(k, own := [g for g, _ in seqs[cur]])
                                                   or in_brackets(k, own, *_ahead(flat, i))):
            box = _union(box, k[1])             # 분수 자리·열린 괄호 안 본문 글꼴 글자(수식 속 한글) — 개체 글자다
            objs[k] = cur
            seqs[cur].append((k, size[k]))
        elif k[0].strip():
            if cur is not None:
                anchors[cur][1] = k
            cur, prev = None, k
        elif cur is not None and (k[1][1] >= box[3] or k[1][3] <= box[1]):
            cur = None                          # 개체 밖 줄의 본문 빈칸(다음 줄 들여쓰기) — 본문 흐름이 줄을 넘겼으니 개체가 끝났다
    return objs, anchors, seqs, n


def _split_rows(page, objs, anchors, seqs, n):
    """한 개체에 여러 행(맞춤식 「A=B / =C」)이 들면 행마다 따로 개체로 — objs·anchors 를 고친다.
    앞 본문 글자는 행마다, 뒤 본문 글자는 마지막 행이 갖는다."""
    rules = functools.cache(lambda: _hrules(page))
    for o in list(seqs):
        heads = eq_row_heads(seqs[o], rules)
        if not heads:
            continue
        nxt, row = anchors[o][1], o
        for i, (k, _) in enumerate(seqs[o]):
            if i in heads:
                n += 1
                anchors[row][1], row = None, n
                anchors[row] = [anchors[o][0], None]
            objs[k] = row
        anchors[row][1] = nxt


def ruled_objects(page, lines, eqo):
    """그은 선 분수(ruled_fracs)를 수식 개체로 — 분수선 글리프를 선 자리에 넣고 분자·분모 글자를 한 개체로 묶는다. 바로 옆에 붙은 수식
    개체(「=」 등)는 한 식이다. → 분수선 줄을 덧붙인 lines (eqo 갱신)."""
    objs, anchors = eqo
    lines = list(lines)
    body = [c for ln in lines for c in ln if c[0].strip()]
    ver = [(s[0], min(s[1], s[3]), max(s[1], s[3])) for s in line_segments(page) if abs(s[0] - s[2]) < 0.5]
    bars = []
    for (y, a, b), cs in page_fracs(page):
        size = max(c[2] for c in cs)
        keys = {char_key(c) for c in cs}
        wall = [x for x, t, u in ver if t < y < u]                                      # 표·상자 세로선 너머는 이웃이 아니다
        here = [c for c in body if c[3][1] < y < c[3][3] and char_key(c) not in keys
                and not any(min(c[3][2], b) <= x <= max(c[3][0], a) for x in wall)]     # 분수 옆 같은 줄 글자
        left = max((c for c in here if c[3][2] <= a + 1 and a - c[3][2] < 40), key=lambda c: c[3][2], default=None)
        right = min((c for c in here if c[3][0] >= b - 1 and c[3][0] - b < 40), key=lambda c: c[3][0], default=None)
        bar = (BAR, EQ_FONTS[0], size, (a, y - 0.75 * size, b, y + size))        # 글리프 상자 꼴 — 원점이 분모 글자 상자 안
        o = max(anchors, default=0) + 1
        anchors[o] = [char_key(left) if left and not is_eq(left[1]) else None, char_key(right) if right and not is_eq(right[1]) else None]
        mine = {objs[k] for k in keys if k in objs}
        for n, c in ((0, left), (1, right)):
            q = objs.get(char_key(c)) if c else None
            if q and (a - c[3][2] if n == 0 else c[3][0] - b) < 6:
                mine.add(q)
                anchors[o][n] = anchors[q][n]
        for k, q in objs.items():
            if q in mine:
                objs[k] = o
        objs.update({k: o for k in keys | {char_key(bar)}})
        bars.append([bar, (" ", *bar[1:])])              # 분수선 자리 빈칸 — 빈칸 글자가 없는 분수도 본문처럼 띄어쓰기를 잰다
        x0, y0, x1, y1 = (f(v) for f, v in zip((min, min, max, max), zip(*(c[3] for c in cs))))
        gap = lambda c: not c[0].strip() and x0 < (c[3][0] + c[3][2]) / 2 < x1 and y0 < (c[3][1] + c[3][3]) / 2 < y1
        lines = [[(c[0], EQ_FONTS[0], *c[2:]) if gap(c) else c for c in ln] for ln in lines]     # 분자·분모 속 빈칸이 수식 구간을 끊지 않게
    return lines + bars


def in_slot(k, own):
    """본문 글꼴 글자 k (c, bbox) 가 지금 개체 글자 own [(c, bbox)] 의 분수선 글리프 자리(분자·분모) 안인가 — 막대 폭·글리프
    상자 안 글자로 분자·분모를 갈라(frac_parts: 분수선에서 세로로 이어진 글자) 거기 들면. 한컴 수식은 분수선을 분자·분모보다
    먼저 찍으니 개체에 이미 든 막대만 본다 — 뒤에 찍힐 막대의 상자는 윗줄 본문까지 덮는다. 근호 윗줄·벡터 줄기는 분수선이 아니다.
    사용자 영역(PUA)·대체 글자는 제 글꼴에서만 뜻이 있어 수식 글자로 읽지 못하니 넣지 않는다. 그은 선 분수선은 표 가로줄과 모양으로
    가르지 못해 보지 않는다."""
    if _opaque(k[0]):
        return False
    # 가로는 글자 가운데가 막대 폭 안(geo 와 같게), 세로는 막대 상자와 겹치면 (분모 첨자는 상자 아래로 나간다)
    under = lambda b, x: b[0] - 0.5 <= (x[0] + x[2]) / 2 <= b[2] + 0.5 and x[1] < b[3] and x[3] > b[1]
    vec, over = bar_mates(own)
    taken = set(vec.values()) | {id(b) for b in over.values()}
    for g in own:
        c, b = g
        if c == BAR and id(g) not in taken and under(b, k[1]):
            kids = [(m, 0, x) for m, x in own if m.strip() and m != BAR and under(b, x)] + [(k[0], 0, k[1])]
            num, den = frac_parts((c, 0, b), kids)
            if any(x[2] is k[1] for x in num + den):
                return True
    return False


def _opaque(c):
    """사용자 영역(PUA)·대체 글자 — 제 글꼴에서만 뜻이 있어 본문 글꼴이면 수식 글자로 읽지 못한다."""
    return "\ue000" <= c <= "\uf8ff" or c == "\ufffd"


def in_brackets(k, own, skip, close):
    """본문 글꼴 글자 k (c, bbox) 가 지금 개체 글자 own [(c, bbox)] 의 열린 괄호 안인가 — 한컴 수식은 수식 속 낱말을 본문 글꼴로
    찍는다(「(A의 넓이)」「(k는 자연수)」). own 의 짝 없는 마지막 여는 괄호 뒤에 수식 글자가 있고, k 와 뒤 본문 글자 skip 다음에
    찍힐 첫 수식 글자 close 가 그 괄호를 닫으며, k·skip·close 가 여는 괄호와 같은 줄일 때. 괄호 바로 뒤가 본문 글이면 본문 괄호를
    수식 글꼴로 찍은 것(「(가)」「(단, …)」)이고, 닫기 전에 수식 글자가 끼면(「(n이 a_n의 …)」) 괄호를 닫는 낱말이 아니라 보지 않는다."""
    if close is None or any(_opaque(c) for c, _ in [k] + skip):
        return False
    pair, st = {"(": ")", "[": "]"}, []
    for n, (c, _) in enumerate(own):
        c = EQMAP.get(c, c)
        if c in pair:
            st.append(n)
        elif c in pair.values() and st:
            st.pop()
    if not st or not "".join(c for c, _ in own[st[-1] + 1:]).strip():
        return False
    n = st[-1]
    if EQMAP.get(close[0], close[0]) != pair[EQMAP.get(own[n][0], own[n][0])]:
        return False
    ob = own[n][1]
    return all(min(ob[3], b[3]) - max(ob[1], b[1]) > 0.5 * (ob[3] - ob[1]) for _, b in [k] + skip + [close])


def _hrules(page):
    """쪽의 가로 선분 [(y, x 왼쪽, x 오른쪽)] — 선으로 그은 분수선·표 가로줄."""
    return [(y0, min(x0, x1), max(x0, x1)) for x0, y0, x1, y1 in line_segments(page) if abs(y1 - y0) < 0.5]


def eq_row_heads(seq, rules):
    """수식 개체 글자(찍힌 차례 [((c, bbox), 크기)]) → 새 행 첫 글자의 차례 번호 집합 (빈칸은 앞 글자의 행). 지금 행 상자 아래로 완전히 내려가
    왼쪽으로 되돌아온 글자가 새 행 머리다. 다만 위 글자에 딸린 자리는 같은 행 — 첨자 크기 글자(큰 연산자·lim 끝값, 첨자),
    늘인 괄호 조각(연립식 중괄호 조각이 행 상자를 넓혀 오른쪽 행들을 덮는다), 분수선 아래(분수선 글리프가 덮거나 행 아래 빈 띠에 그은
    가로선 — 표 가로줄도 같이 본다). rules: 가로 선분을 돌려주는 함수 (필요할 때만 쪽 그림을 읽는다)."""
    run = [(k[0], s, k[1]) for k, s in seq]
    glyphs = [g for g in run if g[0].strip()]
    if not glyphs:
        return set()
    base = run_base(glyphs)
    bars = [bb for c, _, bb in glyphs if c == BAR]
    heads, box = set(), None
    for i, (c, s, bb) in enumerate(run):
        cx = (bb[0] + bb[2]) / 2
        if not c.strip():
            continue                            # 빈칸은 행을 열지도 넓히지도 않는다 — 놓인 행을 따른다
        if box is None:
            box = list(bb)
        elif bb[1] >= box[3] and bb[0] < box[2] and not (
                s < 0.85 * base or c in PIECES
                or any(b[0] <= cx <= b[2] and b[1] < bb[1] < b[3] for b in bars)
                or any(box[3] - 1 <= y <= bb[1] + 0.5 and x0 < bb[2] and x1 > bb[0] for y, x0, x1 in rules())):
            heads.add(i)
            box = list(bb)
        else:
            box = _union(box, bb)
    return heads
PARENS = (("\ue07c\ue07d\ue07e", "\ue044"), ("\ue07f\ue080\ue081", "\ue045"))      # 큰 소괄호 조각(위·이음·아래) → 괄호 글자
SCRIPT_SHIFT = 0.12                                # 첨자는 바탕 글자보다 글자 크기의 0.2배 넘게 오르내린다 — 그 절반 남짓 안이면 같은 높이


BAR_DESC = 0.2       # 수식 글꼴 막대 글리프의 원점(바탕선)은 상자 아래에서 상자 높이의 이만큼 위 (글꼴 descender)
CHAIN_GAP = 1.5      # 분자·분모 글자 상자끼리 세로 틈 상한 — 한 식의 글자 상자는 서로 겹치거나 맞닿는다


def frac_parts(k, kids):
    """분수선 k 아래위 후보 글자 → (분자, 분모). 늘인 분수선 글리프는 상자가 위아래 이웃 줄까지 덮고 잉크는 상자 가운데에서 크게
    비켜 있다 — 잉크는 글리프 원점(바탕선, 상자 아래에서 높이 BAR_DESC 배) 바로 위라 원점은 첫 분모 줄 글자 상자 안에 든다. 선
    높이는 그 줄 바로 위 글자 사이 빈 띠, 원점이 글자 상자 밖이면 원점, 위에 빈 띠가 없으면(분자·분모 상자가 맞닿음) 상자 가운데.
    분자·분모는 선에서 가장 가까운 글자부터 세로로 이어진(틈 CHAIN_GAP 이하) 글자만 — 옆 분수의 분자(∫ 아래 끝값)를 끌어오지 않는다."""
    merged = []
    for a, b in sorted((c[2][1], c[2][3]) for c in kids if c[0] != BAR):     # 막대 글리프 상자는 잉크 자리와 달라 뺀다
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    oy = k[2][3] - BAR_DESC * (k[2][3] - k[2][1])
    row = next((i for i, (a, b) in enumerate(merged) if a < oy < b), None)
    band = (merged[row - 1][1] + merged[row][0]) / 2 if row else None
    ym = oy if row is None else band if band is not None and k[2][1] <= band else _cy(k[2])

    def chain(side, down):
        out, edge = [], None
        for c in sorted(side, key=(lambda c: c[2][1]) if down else (lambda c: -c[2][3])):
            if edge is not None and (c[2][1] - edge if down else edge - c[2][3]) > CHAIN_GAP:
                continue
            out.append(c)
            near = c[2][3] if down else c[2][1]          # 선에서 먼 쪽 변
            edge = near if edge is None else max(edge, near) if down else min(edge, near)
        return [c for c in side if any(c is x for x in out)]     # 글자 차례는 원래대로 (같은 x 에 쌓인 첨자 순서)
    return chain([c for c in kids if _cy(c[2]) < ym], False), chain([c for c in kids if _cy(c[2]) >= ym], True)


def lone_brace(cs, base):
    """늘인 여는 중괄호 글리프 하나(조각이 아닌 「{」)로 찍은 연립식의 그 글리프 — 오른쪽에 닫는 「}」가 없을 때만. 없으면 None."""
    br = next((c for c in cs if EQMAP.get(c[0]) == "\\{" and c[1] > 1.5 * base), None)
    if br is None or any(EQMAP.get(c[0]) == "\\}" and c[2][0] > br[2][0] for c in cs):
        return None
    return br


def merge_scripts(t):
    """이어 붙은 같은 종류 첨자 「^{A}^{B}」 → 「^{AB}」 — 안에 중괄호가 든 첨자(「^{\\sqrt{2}}^{+1}」)도."""
    i = 0
    while True:
        m = re.compile(r"[_^]\{").search(t, i)
        if not m:
            return t
        depth, j = 0, m.end() - 1
        while j < len(t):
            depth += {"{": 1, "}": -1}.get(t[j], 0)
            if depth == 0:
                break
            j += 1
        if j < len(t) and t[j + 1:j + 3] == m[0]:
            t = t[:j] + t[j + 3:]               # 닫는 「}」와 다음 「^{」를 지워 한 묶음으로 — 같은 자리에서 다시 본다
            i = m.start()
        else:
            i = m.end()


def bar_mates(cs):
    """막대 글리프의 짝 — (vec {id(화살촉): id(벡터 막대)}, over {id(근호): 윗줄 막대}). 화살촉과 오른쪽 끝이 맞닿은 막대는 벡터
    줄기, 근호 오른쪽 끝에 붙은 막대(가장 위, 근호 안 분수선 아님)는 근호 윗줄이다. 짝 없는 화살촉·근호는 빠진다. cs: 글자 튜플
    (글자가 0번, 상자가 끝)."""
    bars = [c for c in cs if c[0] == BAR]
    vec, over = {}, {}
    for a in [c for c in cs if c[0] == ARROW]:
        b = next((b for b in bars if id(b) not in vec.values() and abs(b[-1][2] - a[-1][2]) < 4
                  and b[-1][1] < a[-1][3] and b[-1][3] > a[-1][1]), None)
        if b is not None:
            vec[id(a)] = id(b)
    for r in [c for c in cs if c[0] == RAD]:
        cand = [b for b in bars if id(b) not in vec.values() and abs(b[-1][0] - r[-1][2]) < 3
                and b[-1][1] < r[-1][3] and b[-1][3] > r[-1][1]]
        if cand:
            over[id(r)] = min(cand, key=lambda b: (round(abs(b[-1][0] - r[-1][2])), b[-1][1]))
    return vec, over


def join_parens(cs):
    """조각으로 찍은 큰 소괄호(위·이음·아래) → 괄호 글자 하나. 같은 x 에 쌓인 조각이 한 괄호다."""
    out = []
    for c in cs:
        kind = next((k for k in PARENS if c[0] in k[0]), None)
        if kind is None or not any(x[0] == kind[0][0] and abs(x[2][0] - c[2][0]) < 2 for x in cs):
            out.append(c)                       # 위 조각이 없으면 못 읽은 글자로 남는다
        elif c[0] == kind[0][0]:
            g = [x for x in cs if x[0] in kind[0] and abs(x[2][0] - c[2][0]) < 2]
            out.append((kind[1], c[1], (c[2][0], min(x[2][1] for x in g), c[2][2], max(x[2][3] for x in g))))
    return out


def geo(run, base=None, hgap=None, blanks=None):
    """수식 구간 → LaTeX. 화살촉과 끝이 맞닿은 막대 = 벡터(아래 글자), 근호 오른쪽 막대 = 제곱근(아래 글자),
    그 밖 막대 = 분수선(위 분자·아래 분모, 넓은 것부터). 남은 글자는 x 순으로 decode. 조립 못 하면 None.
    blanks: 개체에 든 빈칸 글자(그은 선 분수의 본문 줄) — 한글이 든 줄의 띄어쓰기는 이것을 따른다."""
    cs = join_parens([c for c in run if c[0].strip()])
    blanks = [c for c in run if not c[0].strip()] if blanks is None else blanks
    if not cs:
        return ""
    if any(c[0] in BRACE for c in cs):
        return cases(cs) if math_text_on() else None
    base = run_base(cs) if base is None else base    # 개체 전체 기준 — 분수가 본문 크기 글자를 다 가져가도 끝값·첨자 판정이 서도록
    # 한글 글자 사이 — 분자·분모는 줄마다 자간이 다르므로 그 줄에서, 한글이 두 자뿐이라 낱말 안 간격을 모르면 개체 전체에서 잰다
    hgap = hangul_gap(cs) if hgap is None or sum(is_hangul(c[0]) for c in cs) > 2 else hgap
    lone = lone_brace(cs, base) if math_text_on() else None
    if lone is not None:                             # 늘인 「{」 하나로 찍은 연립식 — 행으로 못 가르면 보통 식으로 읽는다
        t = cases(cs, lone)
        if t is not None:
            return t
    ybase_all = max((c[2][3] for c in cs if abs(c[1] - base) < 0.1 and EQMAP.get(c[0], c[0]).isalnum()), default=None)
    placed = _structures(cs, base, hgap, blanks)
    if placed is None or not _add_big_ops(cs, *placed, base):
        return None
    items, used = placed
    rest = [c for c in cs if id(c) not in used]
    if any(c[0] in (BAR, RAD, ARROW) for c in rest):
        return None
    seq = [v for _, v in sorted(items + [(c[2][0], c) for c in rest], key=lambda t: t[0])]
    seq, tail = _hangul_words(seq, rest, blanks, base, hgap)
    _script_brackets(seq, rest, base)
    _script_levels(seq, tail, base)
    return _decode_seq(seq, base, ybase_all)


def _structures(cs, base, hgap, blanks):
    """분수·근호·벡터를 차지하는 넓이가 큰 것부터 조립 — 바깥 구조가 안쪽 구조를 통째로 자식으로 가져가 재귀로 푼다.
    → (items [(x, LaTeX)], used {쓴 글자 id}), 조립 못 하면 None."""
    mids = sorted((c[2][1] + c[2][3]) / 2 for c in cs if abs(c[1] - base) < 0.1)
    line_mid = mids[len(mids) // 2] if mids else None       # 본문 크기 글자 줄 가운데
    bars = [c for c in cs if c[0] == BAR]
    items, used = [], set()
    vec, over = bar_mates(cs)
    if len(vec) + len(over) < sum(c[0] in (ARROW, RAD) for c in cs):
        return None
    byid = {id(c): c for c in cs}
    taken = set(vec.values()) | {id(b) for b in over.values()}
    sts = _struct_order(cs, bars, vec, over, byid, taken)
    mate = {id(over[id(r)]): r for r in cs if r[0] == RAD} | {vec[id(a)]: a for a in cs if a[0] == ARROW}   # 짝 막대 → 근호·화살촉
    free = [f for f in bars if id(f) not in taken]
    try:
        for _, kind, k, b in sorted(sts, key=lambda t: -t[0]):
            if id(k) in used:
                continue
            if kind == "vec":
                _nest(items, used, _vec_kids(cs, used, k, b), b[2][0], lambda t: "\\overrightarrow{" + t + "}", (k, b), hgap, blanks)
            elif kind == "sqrt":
                _sqrt(cs, used, items, free, k, b, base, line_mid, hgap, blanks)
            else:
                _frac(cs, used, items, byid, mate, k, base, line_mid, hgap, blanks)
    except (StopIteration, ValueError):
        return None
    return items, used


def _struct_order(cs, bars, vec, over, byid, taken):
    """구조 후보 [(넓이, 종류, 글자, 짝 막대)] — 분수선·근호·화살촉."""
    sts = [((b[2][2] - b[2][0]) * 2 * ((b[2][3] - b[2][1]) * 0.9 + 6), "frac", b, None) for b in bars if id(b) not in taken]
    sts += [((over[id(r)][2][2] - r[2][0]) * (r[2][3] - r[2][1]), "sqrt", r, over[id(r)]) for r in cs if r[0] == RAD]
    sts += [((byid[vec[id(a)]][2][2] - byid[vec[id(a)]][2][0]) * 11, "vec", a, byid[vec[id(a)]]) for a in cs if a[0] == ARROW]
    # 근호 윗줄이 덮은 분수는 근호 안 — 늘인 분수선은 글자 크기가 커 넓이 값이 근호보다 클 수 있다
    return [(max([a] + [a2 + 1 for a2, kind2, k2, _ in sts if kind2 == "frac" and b[2][0] - 0.5 <= k2[2][0]
                        and k2[2][2] <= b[2][2] + 0.5 and min(k[2][1], b[2][1]) <= _cy(k2[2]) <= k[2][3]])
             if kind == "sqrt" else a, kind, k, b) for a, kind, k, b in sts]


def _nest(items, used, kids, x, wrap, own, hgap, blanks):
    """자식 글자를 재귀로 조립해 wrap 으로 감싸 items 에 더한다. 자식이 없거나 조립 못 하면 ValueError."""
    if not kids:
        raise ValueError
    used.update(id(c) for c in kids + list(own))
    inner = geo(kids, hgap=hgap, blanks=blanks)
    if inner is None:
        raise ValueError
    items.append((x, wrap(inner)))


def _vec_kids(cs, used, k, b):
    """벡터 막대 b 바로 아래 글자 (그 아래 분모는 아니다)와 막대 밖으로 나온 그 첨자."""
    kids = [c for c in cs if id(c) not in used and c is not k and c is not b and b[2][0] - 0.5 <= _cx(c[2]) <= b[2][2] + 0.5
            and _cy(c[2]) > _cy(b[2]) and c[2][1] < b[2][3] + 2]
    for c in sorted(cs, key=lambda c: c[2][0]):
        if kids and id(c) not in used and all(c is not x for x in kids) and c[0] not in (BAR, RAD, ARROW) \
                and c[1] < 0.85 * max(x[1] for x in kids) \
                and _cx(c[2]) > b[2][2] + 0.5 and c[2][0] <= max(x[2][2] for x in kids) + 1.5 \
                and c[2][1] < max(x[2][3] for x in kids):
            kids.append(c)
    return kids


def _sqrt(cs, used, items, free, k, b, base, line_mid, hgap, blanks):
    """근호 k 와 윗줄 막대 b — 윗줄 막대 폭·근호 높이 안 글자를 근호 안으로, 왼쪽 위 작은 글자를 지수로."""
    # 근호 지수 「∛」: 근호 글리프 왼쪽 위의 작은 글자 (근호 안 글자보다 왼쪽, 근호 가운데보다 위)
    w = k[2][2] - k[2][0]
    # 근호 가운데보다 왼쪽에서 끝나는 분수선 위아래 글자는 지수가 아니라 앞 분수(∫ 위 끝값 「π/2」)다
    left_fr = [f for f in free if id(f) not in used and f[2][2] < _cx(k[2])]
    idx = [c for c in cs if id(c) not in used and c is not k and c is not b and c[1] < 0.85 * base
           and k[2][0] - 6 <= _cx(c[2]) <= k[2][0] + 0.6 * w and _cy(c[2]) < _cy(k[2])
           and not any(f[2][0] - 0.5 <= _cx(c[2]) <= f[2][2] + 0.5
                       and abs(_cy(c[2]) - _cy(f[2])) < (f[2][3] - f[2][1]) * 0.9 + 6 for f in left_fr)]
    ix = decode(sorted(idx, key=lambda c: c[2][0])) if idx else ""        # 지수는 제 크기가 기준
    if ix is None:
        raise ValueError
    used.update(id(c) for c in idx)
    # 위쪽 경계는 근호 글리프와 윗줄 막대 중 높은 쪽 — 근호 안 분수의 분자는 근호 글리프 상자 위로 나간다 「√(l/g)」
    inside = [c for c in cs if id(c) not in used and c is not k and c is not b and b[2][0] - 0.5 <= _cx(c[2]) <= b[2][2] + 0.5
              and min(k[2][1], b[2][1]) <= _cy(c[2]) <= k[2][3]]
    # 본문보다 작은 근호 = 첨자 자리 「\\log_{\\sqrt{3}}」 (작은 분수와 같은 규칙)
    small = inside and max(c[1] for c in inside) < 0.85 * base and line_mid is not None
    pre, post = (("^{" if _cy(k[2]) < line_mid else "_{"), "}") if small else ("", "")
    _nest(items, used, inside, k[2][0], lambda t: pre + "\\sqrt" + (f"[{ix}]" if ix else "") + "{" + t + "}" + post, (k, b), hgap, blanks)


def _frac(cs, used, items, byid, mate, k, base, line_mid, hgap, blanks):
    """막대 k — 분수선이면 분수, 아래에만 선분 이름이 있으면 윗줄, 분자·분모를 다 못 찾으면 그대로 둔다."""
    ym, h = _cy(k[2]), k[2][3] - k[2][1]
    kids = [c for c in cs if c is not k and id(c) not in used and k[2][0] - 0.5 <= _cx(c[2]) <= k[2][2] + 0.5
            and abs(_cy(c[2]) - ym) < h * 0.9 + 6 and id(c) not in mate]
    num, den = frac_parts(k, kids)
    seg = all(re.fullmatch(r"[A-Z′']", EQMAP.get(c[0], c[0])) or c[1] < 0.85 * base for c in den)
    # 윗줄 「\\overline{AB}」: 아래에만 글자이고 그 글자가 선분 이름(대문자·프라임·첨자)이거나, 막대 왼쪽 끝이 글자
    # 왼쪽 끝과 맞고 오른쪽도 넘지 않을 때(표본평균 「x̄」). 분수선은 분자·분모보다 양옆으로 1pt 넘게 길다 —
    # 그 밖은 분자를 놓친 분수일 수 있어 조립하지 않는다
    # 막대와 변수 하나뿐인 식도 — 분수라면 식 안에 분자가 있다. 분수선은 글자 왼쪽에 붙어 치우치고 윗줄은 글자 가운데에 놓인다
    lone_bar = len(cs) == 2 and len(den) == 1 and EQMAP.get(den[0][0], "").isalpha() and abs(_cx(den[0][2]) - _cx(k[2])) <= 0.3
    flush = den and abs(min(c[2][0] for c in den) - k[2][0]) <= 0.5 and k[2][2] - max(c[2][2] for c in den) <= 0.6
    if den and not num and (seg or flush or lone_bar) and min(c[2][1] for c in den) - k[2][1] < h:
        _nest(items, used, den, k[2][0], lambda t: "\\overline{" + t + "}", (k,), hgap, blanks)
        return
    if not num or not den:
        return
    # 자식 안 구조의 짝(벡터 화살촉·근호 윗줄)은 짝 글자 쪽으로 함께 넘긴다
    num += [byid[i] for i, g in mate.items() if any(g is c for c in num)]
    den += [byid[i] for i, g in mate.items() if any(g is c for c in den)]
    used.update([id(k)] + [id(c) for c in num + den])
    n, d = (geo(g, hgap=hgap, blanks=blanks) for g in (num, den))
    if n is None or d is None:
        raise ValueError
    tex = "\\frac{" + n + "}{" + d + "}"
    fs = max((c[1] for c in num + den if c[0] not in (BAR, RAD, ARROW)), default=base)
    if fs < 0.85 * base and line_mid is not None:    # 본문보다 작은 분수 = 지수·첨자 자리 (「2^{\\frac{5}{3}}」)
        tex = ("^{" if ym < line_mid else "_{") + tex + "}"
    items.append((k[2][0], tex))


def _add_big_ops(cs, items, used, base):
    """구조에 안 쓰인 글자의 lim·Σ·∫ 를 끝값과 함께 items 에 더한다. 끝값을 못 읽으면 False."""
    for x0, tex, own, sub, sup in big_ops([c for c in cs if id(c) not in used], base):
        used.update(id(c) for c in own + sub + sup)
        lo, hi = (decode(sorted(g, key=lambda c: c[2][0]), base * 0.7) if g else "" for g in (sub, sup))   # 끝값은 첨자 크기가 기준
        if lo is None or hi is None:
            return False
        if tex == "\\lim":                     # 한쪽 극한 「x→1+」의 끝 부호는 위첨자 — PDF 에선 크기·높이 차이가 0.4pt 라 좌표로 못 가른다
            lo = re.sub(r"(?<=[0-9A-Za-zα-ω∞)])([+\-])$", r"^{\1}", lo)
        items.append((x0, tex + (f"_{{{lo}}}" if lo else "") + (f"^{{{hi}}}" if hi else "") + " "))
    return True


def _apart(a, b, words, typed, base):
    """이웃한 두 글자가 띄어 쓴 자리인가 — 늘 붙는 자리(연산 기호·단위·첨자), 원본 빈칸 글자, 벌어진 폭 차례로 본다. 글꼴이 바뀌는 자리에는 빈칸 글자
    없이 벌어지기만 한 곳이 있는데, 붙여 쓴 자리와 폭이 겹쳐 폭은 마지막에 쓴다."""
    if not words or isinstance(a, str) or isinstance(b, str):
        return False
    p, q = (EQMAP.get(c[0], c[0]) for c in (a, b))
    ha, hb = is_hangul(a[0]), is_hangul(b[0])
    if p in OPERATORS and abs(_cy(a[2]) - _cy(b[2])) < SCRIPT_SHIFT * base or q in OPERATORS \
            or p.isdigit() and q.isascii() and q.isalpha() \
            or not (ha or hb) and (p == "(" or q in "()") or not (ha or hb) and b[1] < 0.85 * base:
        return False                                 # 연산 기호 옆, 수와 단위, 수식 괄호 안팎, 첨자 앞은 붙여 쓴다
    if any(_cx(a[2]) < _cx(s[2]) < _cx(b[2]) for s in typed):
        return True
    if not (ha or hb) and ")" in (p, q) or "|" in (p, q):
        return False
    wide = any(c[0] in EQMAP and EQMAP[c[0]].isalpha() for c in (a, b)) or not (ha or hb)    # 기울인 글자는 옆 여백이 넓다
    return b[2][0] - a[2][2] > (HANGUL_EQ_GAP if wide else HANGUL_GAP) * base


def _hangul_words(old, rest, blanks, base, hgap):
    """x 차례 항목 → (본문 크기 한글 낱말을 \\text{…} 하나로 묶은 항목, tail {낱말 묶음 자리: 그 마지막 글자}).
    첨자 크기 한글 「F_{(가)}」는 첨자로 둔다. tail 은 뒤 글자의 첨자 판정 기준."""
    word = lambda v: not isinstance(v, str) and is_hangul(v[0]) and v[1] >= 0.85 * base
    tail, seq = {}, []
    words = bool(blanks) and any(is_hangul(c[0]) for c in rest)      # 빈칸 글자로 띄우는 개체의 한글 든 줄
    typed = [b for b in blanks if b[2][3] - b[2][1] < 1.5 * b[1] and any(abs(_cy(c[2]) - _cy(b[2])) < 0.3 * base for c in rest)] if words else []     # 이 줄의 빈칸만 (분수선 표시는 글자보다 높다)
    prev = None
    for w, g in itertools.groupby(old, word):
        g = list(g)
        if w:
            t = hangul_text(g, hgap, typed or None)
            nxt = next((v for v, u in zip(old[1:], old) if u is g[-1]), None)
            seq.append("\\text{" + " " * (prev is not None and _apart(prev, g[0], words, typed, base) and not JOIN_HEAD.match(t[6:-1])
                                     and not (EQMAP.get(prev[0], prev[0]).isdigit() and COUNTER.match(t[6:-1]))) + t[6:-1]
                       + " " * (nxt is not None and _apart(g[-1], nxt, words, typed, base)) + "}")
            tail[len(seq) - 1] = g[-1]
        else:
            for a, b in zip([None] + g, g):
                seq += (["\\text{ }"] if a is not None and _apart(a, b, words, typed, base) else []) + [b]
        prev = g[-1]
    return seq, tail


def _is_script(v, base):
    """첨자 항목인가 — 조립한 글은 첨자 묶음으로 시작하는가, 글자는 본문보다 작은가."""
    return v[:2] in ("^{", "_{") if isinstance(v, str) else v[1] < 0.85 * base


def _script_brackets(seq, rest, base):
    """첨자 속 늘인 괄호 「e^{\\sin (x-\\frac{π}{4})}」: 괄호 글자 크기는 안 내용 높이를 따라 본문 크기가 된다 — 안쪽 이웃이
    첨자이고 괄호 상자가 본문 줄 가운데에 닿지 않으면 첨자 크기로 읽는다 (본문 줄 괄호는 줄 가운데를 덮는다)."""
    # 본문 줄은 구조(분수·근호·벡터·큰 연산자)에 쓰이지 않은 본문 크기 글자 — 분자·분모 글자는 줄 밖이다
    mids = sorted(_cy(c[2]) for c in rest if abs(c[1] - base) < 0.1 and EQMAP.get(c[0], c[0]).isalnum())
    for i, v in enumerate(seq):
        if isinstance(v, str) or EQMAP.get(v[0], v[0]) not in "()[]" or _is_script(v, base) or not mids:
            continue
        j = i + 1 if EQMAP.get(v[0], v[0]) in "([" else i - 1
        if 0 <= j < len(seq) and _is_script(seq[j], base) and not v[2][1] <= mids[len(mids) // 2] <= v[2][3]:
            seq[i] = (v[0], 0.7 * base, v[2])


def _script_levels(seq, tail, base):
    """첨자는 작고 바탕 글자보다 오르내린다 — 작게 찍혔어도 앞쪽 가장 가까운 본문 글자(사이 첨자는 건너뛴다)와
    같은 높이에 놓인 글자는 본문 「2k-1 (k」."""
    for i, v in enumerate(seq):
        if isinstance(v, str) or not _is_script(v, base):
            continue
        near = next((tail.get(j, seq[j]) for j in range(i - 1, -1, -1) if isinstance(seq[j], str) or not _is_script(seq[j], base)), None)
        near = None if isinstance(near, str) else near       # 구조(분수·근호) 너머는 보지 않는다
        if near is not None and abs(_cy(v[2]) - _cy(near[2])) < SCRIPT_SHIFT * base:
            seq[i] = (v[0], base, v[2])


def _decode_seq(seq, base, ybase_all):
    """항목 → LaTeX. 조립한 글 사이 글자 묶음은 decode, 첨자를 붙여 쓴다. decode 못 하면 None."""
    out, buf = [], []
    for v in seq:
        if isinstance(v, str):
            out.append(decode(buf, base, ybase_all) if buf else "")
            buf = []
            out.append(v)
        else:
            buf.append(v)
    out.append(decode(buf, base, ybase_all) if buf else "")
    if None in out:
        return None
    t = re.sub(r"\s+(?=[_^]\{)", "", "".join(out))       # 「\\log _{2}」「\\int_{1} ^{x}」 → 붙여 쓴다
    t = merge_scripts(t)                                 # 이어 붙은 같은 첨자 하나로 「e^{-}^{\\frac{4}{3}}」 → 「e^{-\\frac{4}{3}}」
    if not math_text_on():                           # 과학 핵종 「^{2}_{1}H」은 뒤 공정(동위원소 복원·\\ce)이 지금 꼴을 전제한다
        return t
    return re.sub(r"(^|[(=+\-,])(?=[_^]\{)", r"\1{}", t)      # 수학 앞첨자 「₃H₅」 → 「{}_{3}H_{5}」 (바탕 자리 빈 묶음)


def cases(cs, lone=None):
    """연립식 「f(x)={식 (조건) …」 → f(x)=\\left\\{ \\begin{array}{ll} 식 & 조건 \\\\ … \\end{array} \\right.
    중괄호(조각들, 또는 lone: 늘인 「{」 글리프 하나) 왼쪽은 좌변, 오른쪽은 행 — 본문 크기 글자 높이로 행을 나누고(분자·분모·첨자는 가까운 행으로),
    행 안에서 가장 넓은 가로 간격(8pt 넘게)에서 식과 조건을 가른다. 조립 못 하면 None."""
    br = [c for c in cs if c[0] in BRACE] or [lone]       # 조각 중괄호, 없으면 늘인 「{」 글리프 하나
    bx0, bx1 = min(c[2][0] for c in br), max(c[2][2] for c in br)
    lhs = [c for c in cs if c[2][2] <= bx0 + 1 and all(c is not b for b in br)]
    rhs = [c for c in cs if c[2][0] >= bx1 - 1 and all(c is not b for b in br)]
    if not rhs:
        return None
    base = run_base(rhs)
    bars = [c[2] for c in rhs if c[0] == BAR]
    under = lambda b: any(x[0] - 0.5 <= (b[0] + b[2]) / 2 <= x[2] + 0.5 for x in bars)   # 분수선 위아래 글자(분자·분모)는 행 기준에서 뺀다
    rows = []
    for c in sorted((c for c in rhs if 0.8 * base <= c[1] <= 1.2 * base and c[0] not in (BAR, RAD) and not under(c[2])), key=lambda c: _cy(c[2])):
        if rows and _cy(c[2]) - rows[-1][0] < 4:
            rows[-1][1].append(c)
        else:
            rows.append([_cy(c[2]), [c]])
    # 모든 행의 오른쪽에 홀로 놓인 줄은 식 전체에 딸린 설명 「(α는 양의 상수)」
    note = next((g for _, g in rows if any(is_hangul(c[0]) for c in g) and len(rows) > 2
                 and min(c[2][0] for c in g) > max(c[2][2] for _, h in rows if h is not g for c in h)), [])
    rows = [r for r in rows if r[1] is not note]
    rhs = [c for c in rhs if all(c is not x for x in note)]
    if len(rows) < 2:
        return None
    for c in rhs:
        if not any(c is x for _, g in rows for x in g):
            min(rows, key=lambda r: abs(r[0] - _cy(c[2])))[1].append(c)
    out = []
    for _, g in rows:
        g.sort(key=lambda c: c[2][0])
        gaps = [(g[i + 1][2][0] - max(x[2][2] for x in g[:i + 1]), i) for i in range(len(g) - 1)]
        gap, i = max(gaps, default=(0, -1))
        parts = [g[:i + 1], g[i + 1:]] if gap > 4.5 else [g]          # 식·조건 사이 6~8pt, 식 안 글자 사이 3pt 아래
        tex = [geo(p) if not any(re.match(r"[가-힣]", c[0]) for c in p) else cond_text(p) for p in parts]
        if None in tex:
            return None
        out.append(" & ".join(tex))
    left, tail = geo(lhs) if lhs else "", cond_text(note)
    if left is None or tail is None:
        return None
    return left + "\\left\\{ \\begin{array}{ll} " + " \\\\ ".join(out) + " \\end{array} \\right." + (" " + tail if tail else "")


def is_hangul(c):
    return "가" <= c <= "힣"


OPERATORS = set("+-−=×÷<>≤≥~∼±,")      # 양옆 빈칸이 뜻 없는 글자
COUNTER = re.compile(r"(?:일|년|개월|주|시간|분|초|개|번|회|명|배|차|쌍|종|가지)당?(?![가-힣])")     # 숫자에 붙여 쓰는 단위 명사
WORD_GAP = 0.5        # 수식 속 한글 낱말 사이 — 낱말 안 글자 사이보다 이만큼 넘게 벌어지면 빈칸 (낱말 안 간격은 문서마다 다르다)


def hangul_gap(cs):
    """글자들 [(c, size, bbox)] 에서 같은 줄에 이웃한 한글 글자 사이 가운데 가장 좁은 것(낱말 안 간격), 없으면 None."""
    cy = lambda c: (c[2][1] + c[2][3]) / 2
    hs = sorted((c for c in cs if is_hangul(c[0])), key=lambda c: (round(cy(c)), c[2][0]))
    return min((b[2][0] - a[2][2] for a, b in zip(hs, hs[1:]) if abs(cy(a) - cy(b)) < 1), default=None)


def hangul_text(seg, ref=None, blanks=None):
    """한글 글자 묶음 [(c, size, bbox)] (x 차례) → \\text{…}. 수식 속 한글은 빈칸 글자 없이 자리만 벌려 띄운다 — 1.5pt 넘거나
    낱말 안 간격 ref(없으면 이 묶음에서 가장 좁은 간격)보다 WORD_GAP 넘게 넓은 자리가 빈칸.
    blanks(그 줄의 빈칸 글자)가 있으면 간격을 재지 않고 빈칸 글자가 든 자리만 띄운다."""
    if blanks:
        mid = lambda c: c[2][0] + c[2][2]
        return "\\text{" + seg[0][0] + "".join((" " if any(mid(a) < mid(s) < mid(b) for s in blanks) else "") + b[0]
                                               for a, b in zip(seg, seg[1:])) + "}"
    gaps = [b[2][0] - a[2][2] for a, b in zip(seg, seg[1:])]
    ref = ref if ref is not None else min(gaps) if len(gaps) > 1 else None
    cut = min(ref + WORD_GAP, 1.5) if ref is not None else 1.5
    return "\\text{" + seg[0][0] + "".join((" " if g > cut else "") + c[0] for g, c in zip(gaps, seg[1:])) + "}"


def cond_text(cs):
    """한글이 든 연립식 조건 「(n이 a_n의 약수인 경우)」 → 한글 낱말 묶음은 \\text{…}(hangul_text), 나머지는 geo."""
    out, seg, kind = [], [], None
    flush = lambda: out.append((hangul_text(seg) if kind == "h" else geo(seg)) if seg else "")
    for c in sorted(cs, key=lambda c: c[2][0]):
        k = "h" if is_hangul(c[0]) else "m"
        if k != kind:
            flush()
            seg, kind = [], k
        seg.append(c)
    flush()
    return None if None in out else " ".join(x for x in out if x)


def absorb_cases(lines, eqo, width):
    """연립식 개체에 중괄호 높이 안·오른쪽 글자(다른 개체의 행, 본문 글꼴 조건 「(x≤2)」)를 합친다 — 같은 단(쪽 절반) 안만.
    본문 글꼴 글자는 수식 글꼴로 바꿔 한 수식 구간이 되게 한다. → 새 lines (eqo 의 objs 갱신)."""
    objs, _ = eqo
    # 행마다 따로 찍힌 수식은 중괄호 조각도 행마다 다른 개체에 든다 — 위 조각에서 아래 조각까지 같은 x 에 쌓인 것을 좌변이 붙은 가운데 조각의 개체로
    pcs = sorted((c for ln in lines for c in ln if c[0] in BRACE and char_key(c) in objs), key=lambda c: c[3][1])
    for top in (c for c in pcs if c[0] == "\ue078"):
        g = [c for c in pcs if abs(c[3][0] - top[3][0]) < 1 and c[3][1] >= top[3][1]]
        end = next((i for i, c in enumerate(g) if c[0] == "\ue07a"), None)
        if end is None or any(c[0] == "\ue078" for c in g[1:end]):
            continue
        o = objs[char_key(next((c for c in g[:end] if c[0] == "\ue079"), top))]
        objs.update({char_key(c): o for c in g[:end + 1]})
    br = collections.defaultdict(list)
    for ln in lines:
        for c in ln:
            o = objs.get(char_key(c))
            if o and c[0] in BRACE:
                br[o].append(c)
    if not br:
        return lines
    regions = []
    for o, g in br.items():
        if not any(c[0] == "\ue078" for c in g) or not any(c[0] == "\ue07a" for c in g):
            continue
        x1 = max(c[3][2] for c in g)
        half = width / 2
        top = next(c for c in g if c[0] == "\ue078")[3]
        bot = next(c for c in g if c[0] == "\ue07a")[3]
        regions.append((o, x1, top[1], bot[3], half if x1 < half else width))
    # 글자 상자가 위·아래 조각 상자 범위 안에 들어야 — 가운데만 보면 윗줄·아랫줄 글자까지 삼키고(조각 상자가 그 줄 높이까지
    # 올라감), 조각 가운데로 좁히면 두 행짜리 중괄호의 둘째 행 조건을 놓친다
    # 빈칸도 합친다 — 식과 조건 사이 본문 글꼴 빈칸이 남으면 수식 구간이 거기서 끊긴다
    inside = lambda c: next((r for r in regions if c[3][0] >= r[1] - 1 and c[3][2] <= r[4]
                             and c[3][1] >= r[2] - 2 and c[3][3] <= r[3] + 2), None)
    # 일부 글자가 든 수식 개체는 범위 끝에 걸친 나머지 글자(행 분수의 분자·분모, 늘인 괄호)도 — 한 개체는 한 식이다
    part = {objs[k]: r for ln in lines for c in ln if (k := char_key(c)) in objs and objs[k] not in br and (r := inside(c))}
    out = []
    for ln in lines:
        new = []
        for c in ln:
            hit = inside(c)
            if hit is None and objs.get(char_key(c)) in part:
                r = part[objs[char_key(c)]]
                hit = r if c[3][0] >= r[1] - 1 and c[3][2] <= r[4] and c[3][1] < r[3] and c[3][3] > r[2] else None
            if hit:
                c = c if is_eq(c[1]) else (c[0], "HyhwpEQ", c[2], c[3])
                objs[char_key(c)] = hit[0]
            new.append(c)
        out.append(new)
    return out


def big_ops(cs, norm):
    """lim·Σ·∫ → [(x0, LaTeX 이름, 연산자 글자, 아래 끝값 글자, 위 끝값 글자)]. 끝값 = 연산자 가로 범위에 걸친 작은 글자에서
    시작해 가로로 이어진 작은 글자 사슬 (lim 아래 「x→-1+」는 lim 보다 넓다). ∫ 오른쪽 끝값은 decode 첨자로 읽힌다."""
    small = [c for c in cs if c[1] < 0.85 * norm and c[0].strip()]
    ops, xs = [], sorted(cs, key=lambda c: c[2][0])
    for i, c in enumerate(xs):
        if c[0] in OPS:
            ops.append((c[2], OPS[c[0]], [c]))
        elif c[0] == "l" and [x[0] for x in [x for x in xs[i:] if abs(x[1] - c[1]) < 0.1][:3]] == ["l", "i", "m"]:
            g = [x for x in xs[i:] if abs(x[1] - c[1]) < 0.1][:3]      # 같은 크기 글자만 — 사이에 아래 끝값 글자가 낀다
            ops.append(([g[0][2][0], min(x[2][1] for x in g), g[2][2][2], max(x[2][3] for x in g)], "\\lim", g))
    out, taken = [], set()
    ops.sort(key=lambda o: o[0][0])
    for k, (bb, tex, own) in enumerate(ops):
        mid = _cy(bb)
        left = ops[k - 1][0][2] if k else float("-inf")           # 이웃 연산자 사이에서만 — 「lim Σ」에서 Σ 끝값을 lim 이 삼키지 않게
        right = ops[k + 1][0][0] if k + 1 < len(ops) else float("inf")
        ends = []
        for below in (True, False):
            if tex == "\\lim" and not below:
                ends.append([])
                continue
            integral = tex == "\\int"            # ∫ 끝값은 글리프 오른쪽 아래·위로 비켜 찍힌다
            side = [c for c in small if id(c) not in taken and (_cy(c[2]) > mid if below else _cy(c[2]) < mid)
                    and (integral or (c[2][1] > bb[3] - 4 if below else c[2][3] < bb[1] + 4)) and left <= (c[2][0] + c[2][2]) / 2 < right]
            chain = [c for c in side if bb[0] - 1 <= (c[2][0] + c[2][2]) / 2 <= bb[2] + (12 if integral else 1)]
            grown = bool(chain)
            while grown:
                lo, hi = min(c[2][0] for c in chain), max(c[2][2] for c in chain)
                top, bot = min(c[2][1] for c in chain), max(c[2][3] for c in chain)
                more = [c for c in side if c not in chain and lo - 2 <= c[2][2] and c[2][0] <= hi + 2
                        and c[2][1] < bot and c[2][3] > top]      # 세로로 겹치면 같은 끝값 줄 (「→」는 「n」보다 높게 찍힌다)
                chain += more
                grown = bool(more)
            taken.update(id(c) for c in chain)
            ends.append(chain)
        out.append((bb[0], tex, own, ends[0], ends[1]))
    return out


def geo_form(run, g):
    """조립한 수식 → 본문에 둘 글: 평문으로 둘 수 있으면 평문(run_plain), 아니면 \\( \\) (단위 표시)."""
    p = run_plain(run, g) if "_{" not in g else None    # 아래 첨자가 붙은 항은 수식으로 (같은 글의 「3B_{0}」과 한 꼴)
    return p if p is not None else f"\\( {mark_units(g, [run])} \\)"


def resolve_eqs(runs):
    """PDF 수식 구간마다 쓸 글 — 조립한 것은 geo 꼴, 조립 못 하면 None."""
    # 구간 끝 수식 글꼴 문장 부호(「F₁,」)와 구간 안에서 짝이 없는 양 끝 괄호(본문 괄호 「(단, …)」를 수식 글꼴로 찍은 것,
    # 「\overline{CD}=(」 뒤 본문 표지)는 수식 밖으로 — 수식 안 괄호는 짝을 이룬다(반열린 구간 「[0, 1)」도 짝으로 본다)
    cut, heads, tails = [], [], []
    for r in runs:
        ch = [EQMAP.get(c, c) for c, _, _ in r]
        st, loose = [], set()
        for n, c in enumerate(ch):
            if c in "([":
                st.append(n)
            elif c in ")]":
                st.pop() if st else loose.add(n)
        loose |= set(st)
        i, k = 0, len(r)
        while i < k and (not ch[i].strip() or i in loose):
            i += 1
        while k > i and (not ch[k - 1].strip() or ch[k - 1] in ",." or k - 1 in loose):
            k -= 1
        cut.append(r[i:k])
        heads.append("".join(ch[:i]).strip())
        tails.append("".join(ch[k:]).strip())
    res = [geo_form(r, g) if r and (g := geo(r)) is not None else None for r in cut]   # 빈 구간 = 문장 부호뿐
    return [h + t if not r_ else (h + r + t if r is not None else None) for r, h, t, r_ in zip(res, heads, tails, cut)]


def sub_marks(lines):
    """본문 글꼴로 찍힌 작은 첨자(「L_Ⅰ」의 Ⅰ, 「P_(가)」의 가)를 옆 수식 글자와 한 구간으로 — 글꼴 이름만 수식으로."""
    eqb = [c[3] for ln in lines for c in ln if is_eq(c[1]) and c[0].strip()]
    sizes = collections.Counter(round(c[2], 1) for ln in lines for c in ln if not is_eq(c[1]) and c[0].strip())
    top = sizes.most_common(1)[0][0] if sizes else 0      # 본문 글자 크기
    out = []
    for ln in lines:
        ln = list(ln)
        grown, rounds = True, 0
        while grown and rounds < 3:            # 「(가)」 세 글자까지 — 작은 글꼴 줄 전체로 번지지 않게
            grown, rounds = False, rounds + 1
            for i, (c, f, s, bb) in enumerate(ln):
                if is_eq(f) or not c.strip() or (s >= 0.8 * top and c != "′"):   # 프라임은 본문 크기여도 — 「F′Q」 윗줄이 끊긴다
                    continue
                if any(b[1] < bb[3] and b[3] > bb[1] and max(0, b[0] - bb[2], bb[0] - b[2]) < 1.5 for b in eqb):
                    ln[i] = (c, "HyhwpEQ", s, bb)
                    eqb.append(bb)
                    grown = True
        out.append(ln)
    return out

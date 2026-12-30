#!/usr/bin/env python3
"""PDF 텍스트 층으로 요소 글을 짓는다.

PDF 텍스트 층은 한글·원문자·문장 부호·띄어쓰기가 원본 그대로다. 수식만 한컴 수식 글꼴(HyhwpEQ·HancomEQN)의
사설 영역 글자라 그대로는 읽을 수 없다. 그래서 요소 영역 안의 PDF 글자를 줄 순서로 읽어 「일반 글자」와
「수식 구간」(수식 글꼴 글자가 이어진 것)으로 나누고, 수식 구간은 글자 좌표로 조립하거나 수식 글꼴 대응표로 읽는다.
줄 이음: PDF 줄 끝에 빈칸 문자가 있으면 어절 경계, 글자로 끝나면 낱말 중간이다(줄 끝에서 갈린 「구성/한다」).
"""
import collections
import functools
import itertools
import re

from .. import profiles as PROF
from ..exam import schema as S
from ..textlayer.blocktext import block_text, raw_eq
from ..textlayer.eq_tokens import ANCHOR_REACH, CIRCLED, LABEL, MATH, SOFT, TEXT_CLASSES, char_key, element_tokens, eq_glyphs, inside, is_eq, page_lines, math_text_on
from ..textlayer.eq_decode import decode, mark_units, run_plain
from ..textlayer.eq_geo import absorb_cases, eq_objects, geo, resolve_eqs, ruled_objects, sub_marks
from ..textlayer.symbols_render import inline_symbols
from ..textlayer.textfix import FIG_MARK, HEADING, MARK_BLOCK, arrow_spacing, attach_particles, join_primes, join_rows, pdf_text, roman_numerals, table_circled
from ..textlayer.tables import box_title, choice_table, drawn_boxes, md_table, pdf_table, span_table, table_pictures, table_rules
from ..exam.blanks import blank_atoms, mark_blanks
from ..exam.stem_marks import number_span, points_glyphs, put_number, split_number


# ── PDF 우선 글 만들기 ─────────────────────────────────────────────────────────────────────────────
# 요소 글을 PDF 텍스트 층에서 바로 짓는다(줄 순서·빈칸·한글은 PDF). 수식 구간은 글자 좌표로 조립한다(geo).
# 텍스트 층이 없거나 수식을 조립 못 한 글 요소는 빈 글로 남긴다(*_text_missing 플래그).


COND = r"[（(]?단\s*,"                     # 조건 단서 「(단, …)」 머리
CAPTION_NOT = re.compile(r"[※*＊\[<〈①-⑳]|" + COND + r"|[ㄱ-ㅎ]\.")     # 주석·조건·소제목·〈보기〉·선택지·항목 줄은 본문


def _marked(ln):
    """빈칸 아닌 글자."""
    return [c for c in ln if c[0].strip()]


def _body_chars(cs):
    """수식 글꼴 아닌 글자."""
    return [c for c in cs if not is_eq(c[1])]


def _caption_rows(lines, width):
    """같은 높이·같은 단의 PyMuPDF 조각을 한 줄로 묶는다 → [[줄 번호], 가운데 y, 단]."""
    xs = [c[3][0] for ln in lines for c in ln] + [c[3][2] for ln in lines for c in ln]
    mid = width / 2 if width else (min(xs) + max(xs)) / 2   # 두 단 쪽 — 같은 높이라도 다른 단 글은 다른 줄
    rows = []
    for k, ln in enumerate(lines):
        cs = _marked(ln)
        if not _body_chars(cs):
            continue
        y = sum((c[3][1] + c[3][3]) / 2 for c in _body_chars(cs)) / len(_body_chars(cs))
        col = cs[0][3][0] > mid
        row = next((r for r in rows if abs(r[1] - y) < 3 and r[2] == col), None)
        row[0].append(k) if row else rows.append([[k], y, col])
    return rows


def _caption_info(lines, rows):
    """설명글 후보 줄 → [(줄 번호들, 상자, 크기, 글)] (주석·조건·소제목·〈보기〉·선택지·항목 줄은 뺀다)."""
    info = []
    for ks, _, _ in rows:
        al = sorted((c for k in ks for c in _marked(lines[k])), key=lambda c: c[3][0])
        ch = _body_chars(al)
        t = "".join(c[0] for c in al)
        if CAPTION_NOT.match(t):
            continue
        b = (min(c[3][0] for c in al), min(c[3][1] for c in ch), max(c[3][2] for c in al), max(c[3][3] for c in ch))
        info.append((ks, b, collections.Counter(round(c[2], 1) for c in ch).most_common(1)[0][0], t))
    return info


def _pieces(lines, ks):
    """줄 번호들의 조각마다 상자 (가로는 모든 글자, 세로는 본문 글자)."""
    out = []
    for k in ks:
        cs = _marked(lines[k])
        ch = _body_chars(cs)
        if ch:
            out.append((min(c[3][0] for c in cs), min(c[3][1] for c in ch), max(c[3][2] for c in cs), max(c[3][3] for c in ch)))
    return out


def _over(b, f):
    """b 가 f 와 가로로 b 너비의 30% 넘게 겹친다."""
    return min(b[2], f[2]) - max(b[0], f[0]) > 0.3 * (b[2] - b[0])


def _under(b, f, g):
    """b 윗변이 f 밑변 g pt 안 아래."""
    return 0 <= b[1] - f[3] <= g


def _centered_under(p, f):
    """p 가 그림 f 밑변 6pt 안 가운데에 그림보다 좁게 놓인다."""
    fw = f[2] - f[0]
    return _under(p, f, 6) and f[0] - 4 <= p[0] and p[2] <= f[2] + 4 and p[2] - p[0] < 0.9 * fw \
        and abs((p[0] + p[2]) / 2 - (f[0] + f[2]) / 2) < 0.15 * fw


def _is_caption(ps, b, sz, t, body, big, figs):
    """설명글 셋 중 하나인가 (fig_captions (1)~(3)). ps: 조각 상자들."""
    if sz < 0.9 * body and all(any(_over(p, f) and _under(p, f, 8) for f in big) for p in ps):
        return True
    if not re.search(r"[가-힣][.?]", t) and all(any(_centered_under(p, f) for f in big) for p in ps):
        return True                             # 조각마다 제 그림 밑 가운데
    return bool(re.match(r"[←→↑↓]\s*[:：]|[:：]", t) and (sz < 0.9 * body or t[0] in "←→↑↓") and any(
        f not in big and -4 <= b[0] - f[0] and b[0] - f[2] <= 4 and b[1] < f[3] and b[3] > f[1] for f in figs))


def _grow_captions(lines, info, cap, body, big):
    """여러 줄 설명글의 다음 줄 — 설명글 바로 밑에 같은 크기로 이어진 줄을 cap 에 더한다."""
    grow = True
    while grow:
        grow = False
        for n, (ks, b, sz, t) in enumerate(info):
            if n in cap or sz >= 0.9 * body or re.match(r"\(" + LABEL + r"\)", t):
                continue
            if all(any(_over(p, q) and 0 <= p[1] - q[3] <= 6 and info[m][2] == sz for m in cap for q in _pieces(lines, info[m][0]))
                   and any(_over(p, f) and _under(p, f, 40) for f in big) for p in _pieces(lines, ks)):
                cap.add(n)
                grow = True


def _side_labels(lines, figs):
    """그림 바로 옆(8pt 안)에 높이가 겹쳐 선 표지 줄 「(가)」 — 같은 높이 본문 줄과 따로 본다 → 줄 번호 집합."""
    side = set()
    for k, ln in enumerate(lines):
        cs = _marked(ln)
        if not (cs and re.fullmatch(r"\(" + LABEL + r"\)", "".join(c[0] for c in cs))):
            continue
        b = (cs[0][3][0], min(c[3][1] for c in cs), cs[-1][3][2], max(c[3][3] for c in cs))
        if any(b[1] < f[3] and b[3] > f[1] and (0 <= f[0] - b[2] <= 8 or 0 <= b[0] - f[2] <= 8) for f in figs):
            side.add(k)
    return side


def fig_captions(lines, figs, width=None):
    """그림에 딸린 설명글 줄(그림 속 글) — 그림 밖에 놓여 영역으로는 못 거른다. 같은 높이의 PyMuPDF 조각을 한 줄로 묶어
    본다. 셋 중 하나면 설명글이다.
    (1) 본문보다 작은 글씨(0.9배 미만)로 큰 그림 밑변 8pt 안에 놓이고 가로로 그림과 30% 넘게 겹친다.
        ponytail: 문장으로 끝나는 사진 설명(「…데 이용된다.」)도 있어 문장 끝은 보지 않는다 — 그림 바로 밑 작은 글씨 본문
        문장이 나오면 지워진다. 그런 과목이 생기면 글꼴(설명글은 돋움 계열)로 가른다
    (2) 본문 크기라도 그림 하나 밑변 6pt 안 가운데에 그림보다 좁게 놓이고 문장으로 끝나지 않는다(「임계각: 40°」).
    (3) 작은 아이콘 그림 자리(글자로 바뀐 화살표 포함)에서 쌍점으로 시작한다(범례 「→: 끌려가는 방향」).
    설명글 바로 밑에 같은 크기로 이어진 줄도 설명글이다(그림 밑 40pt 안, 표지 줄 앞까지).
    그림 바로 옆에 홀로 선 그림 표지 「(가)」도 설명글이다(본문 줄과 높이가 같아도).
    「※」「*」 주석과 「(단, …)」은 본문이라 둔다(교정사도 점역한다). 그림 옆·위 글은 지문·소제목일 수 있어 보지 않는다.
    → 설명글 줄 번호 집합"""
    sizes = collections.Counter(round(c[2], 1) for ln in lines for c in _body_chars(ln) if c[0].strip())
    if not sizes or not figs:
        return set()
    body = sizes.most_common(1)[0][0]
    big = [f for f in figs if f[2] - f[0] >= 30 and f[3] - f[1] >= 30]
    info = _caption_info(lines, _caption_rows(lines, width))
    cap = {n for n, (ks, b, sz, t) in enumerate(info) if _is_caption(_pieces(lines, ks), b, sz, t, body, big, figs)}
    _grow_captions(lines, info, cap, body, big)
    return {k for n in cap for k in info[n][0]} | _side_labels(lines, figs)


def _choice_items(toks):
    """원문자 번호로 토큰을 나눈다 → {번호: 항목 토큰} (같은 번호가 다시 나오면 항목 글)."""
    items, cur = {}, None
    for t in toks:
        if isinstance(t, str) and CIRCLED.match(t) and t not in items:
            cur = t
            items[cur] = []
        elif cur:
            items[cur].append(t)
    return items


def _lone_eq(num, run):
    """수식 글꼴 한 항 선택지의 수식 꼴 — 못 읽거나 수만 든 것은 None."""
    dec = decode(run)
    if dec is None or re.fullmatch(r"\d+(?:\.\d+)?", dec):
        return None
    return f"{num} \\( {mark_units(dec, [run])} \\)"


def _choice_body(num, item, eqs):
    """PDF 내용이 있는 항목 → (항목 글, 수식 글꼴 한 항만으로 된 선택지면 그 수식 꼴 아니면 None)."""
    single = len([x for x in item if x not in (" ", SOFT)]) == 1
    parts, lone = [], None
    for t in item:
        if not isinstance(t, tuple):
            parts.append(" " if t in (" ", SOFT) else t)
            continue
        e = (eqs or {}).get(id(t[1]))
        if e is not None:                       # 미리 정한 수식
            parts.append(e)
            cand = "\\(" not in e and single
        elif (plain := run_plain(t[1])) is not None:
            parts.append(plain)
            cand = single
        else:
            dec = decode(t[1])
            parts.append(raw_eq(t[1], True) if dec is None else f"\\( {mark_units(dec, [t[1]])} \\)")
            continue
        if cand and (s := _lone_eq(num, t[1])) is not None:
            lone = s
    body = re.sub(r"\s+", " ", "".join(parts)).strip()
    return (f"{num} {body}" if body else num), lone


def _same_form(out, lone):
    """다른 선택지가 수식이면 수식 글꼴 한 항 선택지(「⑤ mg」)도 수식 꼴로. 다른 선택지에 같은 글자가 평문으로
    있으면(「② A, B」) 두어 한 문항 안 꼴을 맞춘다. lone: {선택지 차례: 수식 꼴}"""
    if not any("\\(" in o for o in out):
        return out
    plain = lambda k: out[k].split(" ", 1)[1] if " " in out[k] else ""
    for k in list(lone):
        others = " ".join(MATH.sub("", o) for j, o in enumerate(out) if j != k)
        if re.search(rf"(?<![A-Za-z]){re.escape(plain(k))}(?![A-Za-z])", others):
            del lone[k]
    return [lone.get(k, o) for k, o in enumerate(out)]


def build_choices(text, toks, eqs=None):
    """선택지는 PDF 에서 바로 짠다 — 원문자 번호로 항목을 나누고, 항목 안 글자는 PDF, 수식 구간은 읽을 수 있으면
    평문·대응표로. PDF 에 번호가 없으면 뼈대 글(text) 그대로, 항목에 PDF 내용이 없으면(그림 선택지)
    뼈대 글의 같은 번호 항목. 못 읽은 수식은 글자를 그대로 둔다. eqs: {id(수식 구간): 글} — 미리 정한 수식(resolve_eqs)은 그것을 쓴다."""
    pdf_items = _choice_items(toks)
    if len(pdf_items) < 2:
        return text
    given = dict(re.findall(r"([①-⑤])(?!\])(.*?)(?=[①-⑤](?!\])|$)", text, re.S))   # 「[그림 ①]」 안 번호는 경계 아님
    out, lone = [], {}                          # lone: 수식 글꼴 한 항만으로 된 선택지 → 수식 꼴
    for num, item in sorted(pdf_items.items()):     # 분수 줄은 높이가 달라 읽는 순서가 섞인다 — 번호 순으로
        if not any(isinstance(t, tuple) or t.strip() for t in item if t != SOFT):
            out.append(f"{num} {given.get(num, '').strip()}".strip())   # PDF 에 내용이 없다(그림 선택지) — 뼈대 글
            continue
        txt, one = _choice_body(num, item, eqs)
        if one is not None:
            lone[len(out)] = one
        out.append(txt)
    return "  ".join(_same_form(out, lone))


BOX_TITLE = re.compile(r"[<〈]?\s*보\s*기\s*[>〉]?")


def mark_y(r, rows, near=()):
    """그림·표 사각형 r 의 표식 기준 y — 윗변, 옆에 나란히 놓인 글 줄이 있으면 그 마지막 줄 윗변(그 줄 묶음이 끝난 뒤가 자리).
    옆 줄 = 항목 윗변 아래에서 시작해 세로 가운데가 아랫변 위이고, 글자가 모두 항목 가로 범위 밖인 줄.
    near: 다른 그림·표 사각형 — r 과 높이가 겹치는 오른쪽 이웃 항목의 가로 범위 안 줄은 그 항목의 설명글·범례라 뺀다
    (왼쪽 이웃의 것은 읽는 차례가 r 보다 앞이라 둔다). 옆 줄 묶음은 첫 옆 줄 뒤 소제목 「[…]」 앞에서 끝나고,
    앞 문단도 옆에 있으면 그 뒤에 처음 나오는 들여 쓴 물음 문단(「?」가 든 문단) 앞에서 끝난다.
    rows: 글자 줄 목록(본문 글자만, 같은 높이 조각은 한 줄로 본다)."""
    ls = []                                     # [윗변, 아랫변, 글자들]
    for ln in sorted((ln for ln in rows if ln), key=lambda ln: min(c[3][1] for c in ln)):
        t = min(c[3][1] for c in ln)
        if ls and abs(t - ls[-1][0]) < 2:
            ls[-1][1] = max(ls[-1][1], max(c[3][3] for c in ln))
            ls[-1][2] += ln
        else:
            ls.append([t, max(c[3][3] for c in ln), list(ln)])
    nb = [n for n in near if min(n[3], r[3]) > max(n[1], r[1]) and n[0] >= r[2]]
    clear = lambda cs: all(c[3][2] <= r[0] + 1 or c[3][0] >= r[2] - 1 for c in cs) \
        and not any(all(n[0] - 1 <= c[3][0] and c[3][2] <= n[2] + 1 for c in cs) for n in nb)
    text = lambda cs: "".join(c[0] for c in sorted(cs, key=lambda c: c[3][0]))
    side = []
    for i, (t, b, cs) in enumerate(ls):
        if r[1] < t and (t + b) / 2 < r[3] and clear(cs):
            if side and HEADING.fullmatch(text(cs)):
                break
            side.append(i)
    # 그림이 앞 문단 옆에서 물음 첫 줄 옆까지 내려와도 그림은 앞 내용에 딸린다 — 앞 문단 뒤 처음 나오는 들여 쓴 물음 문단 앞에서 끊는다.
    # 물음 문단 옆에만 놓인 그림·표는 물음이 가리키므로 그대로 둔다
    vis = []                                    # 눈으로 보는 줄 — 식 글자와 한글은 윗변이 달라도 세로로 겹치면 한 줄(줄 사이는 겹치지 않는다)
    for i, (t, _, _) in enumerate(ls):
        if vis and t < max(ls[j][1] for j in vis[-1]) - 1:
            vis[-1].append(i)
        else:
            vis.append([i])
    x0 = lambda g: min(c[3][0] for i in g for c in ls[i][2])
    left = min(map(x0, vis), default=0)
    line = lambda g: "".join(text(ls[i][2]) for i in g)
    # 문단 첫 줄 = 들여 쓰고 앞 줄이 문장 끝인 줄 (들여 쓴 따로 세운 식 줄은 문장 가운데다)
    starts = [g[0] for k, g in enumerate(vis) if x0(g) > left + 3 and (k == 0 or re.search(r"[.?!)]$", line(vis[k - 1])))] + [len(ls)]
    for a, z in zip(starts, starts[1:]):
        if a in side and side[0] < a and "?" in "".join(text(cs) for _, _, cs in ls[a:z]):
            side = [i for i in side if i < a]
    return ls[side[-1]][0] if side else r[1]


def place_marks(lines, marks, spill=None):
    """표식 덩어리를 줄 사이에 넣는다. marks: [(표식 글, 그 항목 기준 y(mark_y) 또는 None(, 항목 가운데 x(, 항목 사각형)))].
    lines: join_rows 결과 — 단으로 나눈 줄은 셋째 값이 단 x 범위이고, 표식은 항목 가운데 x 가 든 단과 단 밖 줄에만 넣는다.
    기준 y 위에서 시작한 마지막 줄의 문장 끝 뒤 (발문은 build_ir 이 PDF 문단 좌표로 다시 정한다). 자리 모르면 끝.
    spill: 목록이면 문장이 끝나지 않은 채 줄이 다한 표식은 넣지 않고 여기에 모은다(다음 발문 항목에서 문장이 이어진다).
    같은 줄 뒤에 놓이는 표식은 항목 읽는 차례 — 나란하면 왼쪽부터, 아니면 위부터 (사각형 없는 것이 끼면 들어온 차례)."""
    after = collections.defaultdict(list)
    for m, y, *x in marks:
        cand = [i for i, l in enumerate(lines) if not x or len(l) < 3 or l[2][0] <= x[0] < l[2][1]]
        nxt = lambda k: cand[cand.index(k) + 1]
        # 문장 끝 줄 — 다음 줄이 조건 단서 「(단, …)」면 질문이 단서까지 이어진다
        end = lambda k: re.search(r"[.?!)\]]$", lines[k][1]) and not (k != cand[-1] and re.match(COND, lines[nxt(k)][1]))
        k = len(lines) - 1
        if y is not None:
            k = max([i for i in cand if lines[i][0][0] <= y + 2], default=-1)
            while k in cand and k != cand[-1] and not end(k):
                k = nxt(k)
            if spill is not None and k in cand and not end(k):
                spill.append((m, *x))
                continue
        after[k].append((m, x[1] if len(x) > 1 else None))

    def order(a, b):                            # 높이가 작은 쪽 절반 넘게 겹치면 나란히 놓임 — 왼쪽부터, 아니면 위부터
        a, b = a[1], b[1]
        if min(a[3], b[3]) - max(a[1], b[1]) > min(a[3] - a[1], b[3] - b[1]) / 2:
            return -1 if a[0] < b[0] else 1
        return -1 if a[1] < b[1] else 1
    after = {k: [m for m, _ in (sorted(v, key=functools.cmp_to_key(order)) if all(r for _, r in v) else v)]
             for k, v in after.items()}
    out = after.get(-1, [])[:]
    for i, (_, t, *_) in enumerate(lines):
        out += [t] + after.get(i, [])
    return "\n".join(out)


def _rect(bb):
    """요소 bbox → 사각형 목록 (사각형 하나면 감싼다)."""
    return bb if bb and isinstance(bb[0], (list, tuple)) else [bb]


def _area(r):
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


def _meet(a, b):
    """두 사각형이 겹친 넓이."""
    return _area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def _within(r, q):
    """r 이 q 안에 든다 (3pt 여유)."""
    return r[0] >= q[0] - 3 and r[2] <= q[2] + 3 and r[1] >= q[1] - 3 and r[3] <= q[3] + 3


def _rects_of(rows, *cl):
    """클래스 cl 요소들의 사각형."""
    return [r for c, items in rows if c in cl for bb, _ in items for r in _rect(bb)]


def _mark(k, n):
    """표식 꼴은 교과를 따른다 — 번호는 표식에 요소 번호를 붙이는 교과(stem_unit, link_markers)만, 수학은 「(그림)」."""
    return f"({k}{n})" if PROF.flag("stem_unit") else f"({k})"


def _prepare_lines(page, lines):
    """쪽 글자 줄에 기호·그은 선 분수·수식 글자를 입힌다 → (줄, 그은 선 분수의 분수선, 수식 개체)."""
    eqo = eq_objects(page)
    lines = inline_symbols(page, page_lines(page) if lines is None else lines)
    n = len(lines)
    lines = ruled_objects(page, lines, eqo)
    bars = lines[n:]                            # 분수선 — 표 칸에도 쓴다
    return eq_glyphs(lines, eqo), bars, eqo


def _take_points(rows):
    """발문 끝 배점 「[N점]」을 글에서 뗀다(items 를 고친다) → (그룹 차례, 배점 글) — 배점 글이 든 마지막 발문 그룹, 없으면 None."""
    pts = None
    for gi, (c, items) in enumerate(rows):
        if c != "문제(텍스트)":
            continue
        for ii, (bb, t) in enumerate(items):
            m = S.POINTS_RE.search(t)
            if m:
                pts = (gi, f"[{m[1]}점]")
                items[ii] = (bb, re.sub(r"[ \t]*" + S.POINTS_RE.pattern, "", t))
    return pts


def _points_rects(page, rows, pts):
    """배점 글자 사각형 — 요소 영역 안 것만."""
    if not pts:
        return []
    held = [r for c, items in rows for bb, _ in items for r in _rect(bb) if r]
    return [r for r in points_glyphs(page, pts[1]) if inside(r, held, pad=0)]


def _bogi_boxes(page, lines):
    """〈보기〉 상자(제목 포함) — PDF 상자 선으로 경계를 정한다."""
    return [[b[0], round(min(b[1], y), 2), b[2], b[3]] for b in drawn_boxes(page)
            for y in [box_title(lines, b)] if y is not None]


def _on_bogi(bogi, R):
    """R 이 절반 넘게 덮은 〈보기〉 상자, 없으면 None."""
    return next((b for b in bogi if any(_meet(r, b) > 0.5 * _area(b) for r in R)), None)


def _add_bogi(rows, bogi, stats):
    """뼈대가 〈보기〉 상자를 따로 잡지 않고 발문 영역에 넣은 것 — 발문 영역 안 상자를 글상자 요소로 덧붙인다."""
    gbox = _rects_of(rows, "글상자(텍스트)")
    add = []
    for b in bogi:
        if not any(inside([b[0], b[1], b[2], b[1]], _rect(bb), pad=0) for c, items in rows if c == "문제(텍스트)" for bb, _ in items) \
                or any(_meet(r, b) > 0.5 * _area(b) for r in gbox):
            continue
        add.append((list(b), ""))
        stats["보기 상자 추가"] += 1
    if not add:
        return rows
    k = next((i for i, (c, _) in enumerate(rows) if c == "글상자(텍스트)"), None)
    return rows[:k] + [(rows[k][0], rows[k][1] + add)] + rows[k + 1:] if k is not None else rows + [("글상자(텍스트)", add)]


def _on_fig(c, figs):
    """그림 테두리에 걸쳐 얹힌 라벨 — 글자 크기 4분의 1까지."""
    return inside(c[3], figs, pad=c[2] / 4)


def _graph_labels(lines, figs, eqo):
    """그림에 걸친 수식 개체 중 같은 높이에 앞뒤 본문 글자가 없는 것(그래프 라벨) → 개체 집합."""
    lone = collections.defaultdict(list)
    for c in itertools.chain(*lines):
        if c[0].strip() and char_key(c) in eqo[0]:
            lone[eqo[0][char_key(c)]].append(c)
    mid = lambda bb: (bb[1] + bb[3]) / 2
    return {o for o, cs in lone.items() if any(_on_fig(c, figs) for c in cs) and not any(
        a and abs(mid(a[1]) - (min(c[3][1] for c in cs) + max(c[3][3] for c in cs)) / 2) < ANCHOR_REACH for a in eqo[1].get(o, ()))}


def _drop_fig_text(lines, figs, eqo, width):
    """그림 속 글을 뺀다 → (그림 밖 설명글 줄·그래프 라벨을 뺀 줄, 거기서 그림 영역 라벨 글자까지 뺀 줄).
    그림 영역 글자는 줄 대부분이 그림 밖이면 본문 줄이라 둔다."""
    caps = fig_captions(lines, figs, width)
    lines = [[] if i in caps else ln for i, ln in enumerate(lines)]
    lone = _graph_labels(lines, figs, eqo)
    lines = [[c for c in ln if eqo[0].get(char_key(c)) not in lone] for ln in lines] if lone else lines
    nofig = []
    for ln in lines:
        inn = [c for c in ln if c[0].strip() and _on_fig(c, figs)]
        nofig.append([c for c in ln if not _on_fig(c, figs)]
                     if len(inn) * 2 > len([c for c in ln if c[0].strip()]) else ln)
    return lines, nofig


def _body_rows(nofig, R, ex):
    """R 안 본문 글자 줄 (그림 라벨 줄, ex 안 글자는 뺀다)."""
    return [[c for c in ln if c[0].strip() and inside(c[3], R) and not inside(c[3], ex, pad=0)] for ln in nofig]


def _stems(rows, nofig, sx):
    """발문 항목 (윗변, 왼쪽 끝, id, 본문 글자가 있는가, 사각형) 위·왼쪽 순 — 본문 글자 없이 그림·표 속 글자나
    번호·배점(sx)뿐인 항목은 표식을 넣을 줄이 없어 뺀다(모든 항목이 그러면 모두 둔다)."""
    stems = sorted(((min(r[1] for r in _rect(bb)), min(r[0] for r in _rect(bb)), id(bb), any(_body_rows(nofig, _rect(bb), sx)), _rect(bb))
                    for c, items in rows if c == "문제(텍스트)" for bb, _ in items if bb), key=lambda s: s[:2])
    return [s for s in stems if s[3]] or stems


def _loose_items(rows, stems, nofig, sx, near):
    """다른 요소 밖 그림·표(선택지 그림 제외)는 기준 y(mark_y) 위에서 시작한 마지막 발문 항목 몫 — 발문 상자 사이에 낀
    항목도 표식 자리가 기하로 정해진다 → {(클래스, 발문 항목 id): 그 몫 항목 사각형}. near: 그림·표 사각형."""
    srows = _body_rows(nofig, [r for s in stems for r in s[4]], sx)
    loose = collections.defaultdict(list)
    for k in ("그림", "표"):
        held = [r for c, items in rows if c != k for bb, _ in items for r in _rect(bb) if r]
        for f in (r for c, items in rows if c == k for bb, t in items if not CIRCLED.match(t or "") for r in _rect(bb) if r):
            if stems and not any(_within(f, q) for q in held):
                loose[k, ([s for s in stems if s[0] <= mark_y(f, srows, near) + 2] or stems[:1])[-1][2]].append(f)
    return loose


def _choice_tables(rows, cells):
    """선택지 열 제목 표 → ({id(bb): 격자 또는 None}, 열 제목 글자 사각형 — 요소 밖(발문 영역)에 걸치면 발문에서 뺀다)."""
    heads = []
    ctab = {id(bb): choice_table(cells, _rect(bb), heads) for c, items in rows if c == "선택지(텍스트)" for bb, _ in items}
    return ctab, heads


def _item_numbers(rows):
    """(클래스, 사각형) → JSON 안 클래스 차례 번호 (그림·표)."""
    numof = {}
    for k in ("그림", "표"):
        for n, bb in enumerate(bb for c, items in rows if c == k for bb, _ in items):
            numof.update({(k, tuple(r)): n + 1 for r in _rect(bb)})
    return numof


def _table_texts(page, rows, cells, eqo, fitems, stats):
    """표 글 → ({id(bb): 글}, 표 칸 그림이 가리키는 그림 요소 번호 집합, 덧붙일 그림 사각형).
    칸에 통째로 든 그림은 표 글의 표식이 가리키고, 그림 요소가 없으면 그림 요소를 덧붙인다. 번호는 JSON 안 그림 요소
    차례(link_markers)라 덧붙인 것은 기존 그림 뒤 — 기존 번호가 밀리지 않는다."""
    newfig, owned, ttxt = [], set(), {}

    def pic(u):                                 # 그림 u 의 표식 — 그림 요소에 없으면 그림 요소를 덧붙인다
        if u in fitems:
            owned.add(fitems.index(u) + 1)
            return _mark("그림", fitems.index(u) + 1)
        newfig.append(u)
        return _mark("그림", len(fitems) + len(newfig))
    for bb in (bb for c, items in rows if c == "표" for bb, _ in items):
        R = _rect(bb)
        rules = table_rules(page, R)
        units = table_pictures(page, R, fitems)
        g = pdf_table(cells, R, rules=rules, pics=units)
        h = None if g else span_table(page, cells, R, pics=units)      # 병합 칸·빈칸 있는 표: 그은 선으로 칸을 묶는다
        glyphs = any(ch[0].strip() and inside(ch[3], R) for ln in cells for ch in ln)
        stats["표 PDF" if g else "표 PDF(병합 칸)" if h else "표 PDF(줄 글)" if glyphs else "표 그림(글자층 없음)"] += 1
        if not (g or h):                        # 격자 없는 표: 글자층이 없으면(래스터 표) 그림, 있으면 PDF 글
            ttxt[id(bb)] = (block_text(page, R, eqo=eqo) or "") if glyphs else "\n".join(pic(tuple(r)) for r in R)
            continue
        ttxt[id(bb)] = re.sub(r"\(그림#(\d+)\)", lambda m: pic(units[int(m[1])]), md_table(g) if g else h)
    return ttxt, owned, newfig


def _unmark(s, owned):
    """표 칸 그림을 가리키는 발문·글상자 표식을 뺀다."""
    if not owned or not isinstance(s, str):
        return s
    s = "\n".join(ln for ln in s.split("\n") if not ((m := re.fullmatch(r"\s*\(그림(\d+)\)\s*", ln)) and int(m[1]) in owned))
    return re.sub(r" ?\(그림(\d+)\)", lambda m: "" if int(m[1]) in owned else m[0], s)


def _choice_text(page, cells, R, col, t, lines, tabs, eqo, math, stats):
    """선택지 글 — 번호 열 표, 열 제목 표(col), 뼈대 표형 선택지, PDF 글 순으로 본다."""
    g = pdf_table(cells, R, rules=table_rules(page, R))
    if g and len(g) >= 3 and g[0][0] == "" and all(CIRCLED.fullmatch(r[0]) for r in g[1:]):
        stats["선택지 표 PDF"] += 1
        return md_table(g)
    if col:
        stats["선택지 열 제목 표 PDF"] += 1
        return md_table(col)
    if t.lstrip().startswith(("|", "<table")):   # 뼈대 표형 선택지를 PDF 칸으로 못 나눔(두 단 배치 등) — 뼈대 글
        stats["선택지 표 뼈대"] += 1
        return t
    toks = element_tokens(lines, R, exclude=tabs, eqo=eqo)
    runs = [x[1] for x in toks if isinstance(x, tuple)]
    res = resolve_eqs(runs)
    txt = build_choices(t, toks, {id(r): e for r, e in zip(runs, res) if e is not None})
    txt = join_primes(txt) if math else txt
    pdf = sum(1 for x in toks if isinstance(x, str) and CIRCLED.match(x)) >= 2
    stats["선택지 PDF" if pdf else "선택지 뼈대"] += 1
    stats["수식 PDF"] += sum(1 for r, e in zip(runs, res) if e is not None and geo(r) is not None)
    stats["수식 못 조립"] += sum(1 for r, e in zip(runs, res) if geo(r) is None)
    stats["수식 글자 그대로"] += sum(1 for r, e in zip(runs, res) if e is None and run_plain(r) is None and decode(r) is None)
    return txt


def _pdf_rows(cls, R, area, ex, nofig, eqo, figs, stats):
    """글 요소의 PDF 글 줄(pdf_text) — 글자층에 글이 없으면 None. 수식 하나를 못 지어도 나머지 글은 남긴다."""
    infig = [f for f in figs if inside(f, R, pad=3)]          # 상자 안 그림 — 그 옆 두 단 배치를 가른다
    toks = element_tokens(nofig, area, exclude=ex, breaks=True, eqo=eqo, figs=infig)
    runs = [x[1] for x in toks if isinstance(x, tuple) and x[0] == "EQ"]
    res = resolve_eqs(runs)
    stats["수식 글자 그대로"] += res.count(None)
    res = [raw_eq(r, True) if e is None else e for r, e in zip(runs, res)]
    if not any(isinstance(x, str) and re.match(r"[가-힣A-Za-z0-9]", x) for x in toks):
        stats["글 없음(텍스트 층 없음)"] += 1
        return None
    stats["글 PDF"] += 1
    stats["수식 PDF"] += sum(1 for r in runs if geo(r) is not None)
    stats["수식 못 조립"] += sum(1 for r in runs if geo(r) is None)
    # 요소 상자 왼쪽 끝은 글상자만 기준선에 — 문제(텍스트) 상자는 문항 번호까지 덮어 첫 줄이 들여 놓인 것처럼 보인다
    return pdf_text(toks, {id(r): e for r, e in zip(runs, res)},
                    (min(r[0] for r in R) + 2, max(r[2] for r in R) - 2) if cls == "글상자(텍스트)" else None)


def _split_box_title(prows, R, bx):
    """글상자의 〈보기〉 제목 줄을 「<보 기>」로 → (줄, 제목 줄 차례 또는 None, 제목 위 발문 (bbox, 글) 또는 None).
    제목 위 글은 발문(질문 줄)이다."""
    k = next((i for i, r in enumerate(prows) if BOX_TITLE.fullmatch(r[2])), None)
    if k is None:
        return prows, None, None
    split = None
    if k > 0:
        y1 = min(prows[k][0], bx[1] if bx else prows[k][0]) - 1
        split = ([R[0][0], R[0][1], R[0][2], y1], "\n".join(r[2] for r in prows[:k]))
    prows = [[prows[k][0], False, "<보 기>"]] + [r[:2] + [re.sub(r"(?<=\S) +(?=[ㄴ-ㅎ]\.)", "\n", r[2])] + r[3:]
                                               for r in prows[k + 1:]]
    return prows, k, split


def _element_items(cls, bb, R, figs, tabs, loose, owned_figs, boxes):
    """요소 몫 그림·표·글상자 사각형 → (클래스별 사각형, 표 칸 몫이라 뺀 그림 수, 클래스별 글상자 몫이라 뺀 수).
    그림·표는 요소 안 항목과 요소 밖 몫(loose)을 위·왼쪽 순으로, 글상자는 문항의 글상자를 y 순으로."""
    inn = {k: sorted([r for r in (figs if k == "그림" else tabs) if any(_within(r, q) for q in R)] + loose[k, id(bb)],
                     key=lambda r: (r[1], r[0])) for k in ("그림", "표")}
    tabbed = len(inn["그림"])                    # 표 칸 그림은 표 몫 — 남는 번호 없는 표식(수학 「(그림)」)은 그 몫
    inn["그림"] = [r for r in inn["그림"] if tuple(r) not in owned_figs]
    tabbed -= len(inn["그림"])
    boxed = collections.Counter()
    if cls == "문제(텍스트)":                   # 글상자 안 그림·표는 글상자 몫
        for k, v in inn.items():
            inn[k] = [r for r in v if not any(inside(r, _rect(b)) for b in boxes)]
            boxed[k] = len(v) - len(inn[k])
    inn["글상자"] = [_rect(b)[0] for b in boxes]
    return inn, tabbed, boxed


def _element_marks(cls, t, R, inn, tabbed, boxed, erows, near, numof, bogi):
    """뼈대 글의 표식 → [(표식, 항목 기준 y 또는 None(, 항목 가운데 x, 항목 사각형))] (place_marks 의 marks).
    erows: 요소 안 본문 글자 줄, near: 그림·표 사각형 (mark_y)."""
    seen = collections.Counter()
    marks = []
    # 표식 덩어리에 딸린 표지 줄 「(가)」「(1)」「( )」은 떼고 표식만 둔다 — 그림 밖 표지는
    # PDF 글에 이미 있고(설명글로 뺀 것 포함), PDF 글에 없는 표지는 그림 속 글이다
    t_bare = MARK_BLOCK.sub(lambda m: FIG_MARK.match(m[0])[0], t)
    for m in MARK_BLOCK.finditer(t_bare):
        lst, i = inn[m[1]], seen[m[1]]
        seen[m[1]] += 1
        if i >= len(lst) and (boxed[m[1]] or tabbed and m[0].startswith("(그림)")):
            continue                            # 글상자 안 항목의 표식이 발문에 든 것
        marks.append((m[0], mark_y(lst[i], erows, near), (lst[i][0] + lst[i][2]) / 2, lst[i]) if i < len(lst) else (m[0], None))
    for k in ("그림", "표"):                    # 뼈대 글에 없는 표식 — 요소 안 항목 수만큼 보탠다
        marks += [(_mark(k, numof[k, tuple(r)]), mark_y(r, erows, near), (r[0] + r[2]) / 2, r) for i, r in enumerate(inn[k]) if i >= seen[k]]
    if cls == "문제(텍스트)":                   # 〈보기〉가 아닌 글상자(실험 과정 등)의 표식 — 발문 영역 안 것
        own = [r for r in inn["글상자"] if inside(r, R) and _on_bogi(bogi, [r]) is None]
        marks += [(_mark("글상자", inn["글상자"].index(r) + 1), r[1], (r[0] + r[2]) / 2) for j, r in enumerate(own) if j >= seen["글상자"]]
    return marks


def _add_stems(out, extra):
    """〈보기〉 위에서 떼어 낸 발문 항목을 첫 발문 묶음 끝에 덧붙인다(없으면 묶음을 만든다)."""
    k = next((i for i, (c, _) in enumerate(out) if c == "문제(텍스트)"), None)
    if k is None:
        out.append(("문제(텍스트)", []))
        k = len(out) - 1
    out[k] = (out[k][0], out[k][1] + extra)


def _add_figs(out, newfig):
    """표 칸 그림의 그림 요소 — 마지막 그림 묶음 끝(번호 = 기존 그림 수 + 차례)."""
    k = max((i for i, (c, _) in enumerate(out) if c == "그림"), default=None)
    add = [([round(v, 2) for v in u], "") for u in newfig]
    return out + [("그림", add)] if k is None else out[:k] + [("그림", out[k][1] + add)] + out[k + 1:]


def _tidy(page, out, math):
    """요소 글 마무리 — 표 원문자·로마 숫자·화살표 띄어쓰기·확인 사항 머리·조사·빈칸."""
    out = roman_numerals(table_circled(out))
    out = [(c, [(bb, arrow_spacing(t) if isinstance(t, str) else t) for bb, t in items]) for c, items in out]
    # 확인 사항 머리 「※」를 글꼴 문자 대응표가 「*」로 적은 시험지가 있다(인쇄 모양은 ※) — 이 머리말 자리만 되돌린다
    out = [(c, [(bb, re.sub(r"(?m)^\*(?=\s*확인\s*사항)", "※", t) if c == "안내(텍스트)" and isinstance(t, str) else t)
                for bb, t in items]) for c, items in out]
    if math:                                    # 수학: 조사 붙여 쓰기
        out = [(c, [(bb, attach_particles(t) if c in TEXT_CLASSES and isinstance(t, str) else t) for bb, t in items]) for c, items in out]
    return mark_blanks(page, out)


def _put_points(out, pts, pt_rects):
    """배점을 배점 글자가 든 발문 항목 끝에, 없으면 마지막 항목 끝에 다시 붙인다."""
    i = S.points_at(out[pts[0]][1], pt_rects)
    i = -1 if i is None else i
    bb, t = out[pts[0]][1][i]
    out[pts[0]][1][i] = (bb, S.with_points(t, pts[1]))


def pdf_first_rows(page, rows, lines=None, stats=None):
    """요소 뼈대 [(class, [(bbox, text)])] → 글 요소 글을 PDF 글자층으로 지은 같은 꼴. 뼈대 글(번호·배점, 그림 라벨,
    그림·표형 선택지)은 받은 대로 쓴다. 〈보기〉 제목 위에 든 글은 발문으로 떼어 「문제(텍스트)」 항목을 덧붙인다
    (요소 bbox 가 질문 줄까지 덮은 것). 글을 못 지은 글 요소는 빈 글. stats: Counter (요소 처리 갈래)."""
    stats = collections.Counter() if stats is None else stats
    rows = [(c, [(bb, "" if t is None else t) for bb, t in items]) for c, items in rows]
    lines, bars, eqo = _prepare_lines(page, lines)
    math = math_text_on()
    # 발문 첫 문항 번호 「N.」와 끝 배점 「[N점]」은 떼어 두고 PDF 의 그 글자도 빼고 지은 뒤 다시 붙인다 — 번호는
    # 첫 발문 항목 앞, 배점은 그 글자가 든 발문 항목(없으면 마지막 항목) 끝
    # (번호·배점 글자가 이웃 수식 개체를 끌어오지 않게, 〈보기〉 위에서 떼어 낸 질문 줄이 발문 끝에 와도 배점은 그 뒤)
    rows, num = split_number(rows)
    pts = _take_points(rows)
    pt_rects = _points_rects(page, rows, pts)
    num_rects = number_span(page, num[1], num[2]) if num else []
    bogi = _bogi_boxes(page, lines)
    rows = _add_bogi(rows, bogi, stats)
    lines = blank_atoms(page, sub_marks(lines))
    if math:                                    # 연립식 행·조건을 중괄호 개체로 (수학)
        lines = absorb_cases(lines, eqo, page.rect.width)
    cells = sub_marks(page_lines(page, stacks=True) + bars)     # 표 칸 (한두 글자 칸이 세로로 쌓인다)
    figs, tabs = _rects_of(rows, "그림"), _rects_of(rows, "표")
    lines, nofig = _drop_fig_text(lines, figs, eqo, page.rect.width)
    sx = tabs + pt_rects + num_rects
    stems = _stems(rows, nofig, sx)
    nxt = {a[2]: b[2] for a, b in zip(stems, stems[1:])}       # 발문 항목 id → 다음 발문 항목 id (문장이 이어지면 표식을 넘긴다)
    loose = _loose_items(rows, stems, nofig, sx, figs + tabs)
    boxes = sorted([bb for c, items in rows if c == "글상자(텍스트)" for bb, _ in items], key=lambda b: _rect(b)[0][1])
    ctab, heads = _choice_tables(rows, cells)
    # 표를 먼저 짓는다 — 칸에 통째로 든 그림은 표 글의 표식이 가리킨다(발문·글상자 표식에서는 뺀다)
    fitems = [tuple(_rect(bb)[0]) for c, items in rows if c == "그림" for bb, _ in items]
    numof = _item_numbers(rows)
    ttxt, owned, newfig = _table_texts(page, rows, cells, eqo, fitems, stats)
    owned_figs = {fitems[k - 1] for k in owned}
    ex_all = sx + _rects_of(rows, "선택지(텍스트)")
    ex_stem = [r for b in boxes for r in _rect(b)] + heads
    out, extra = [], []
    done, carry = set(), collections.defaultdict(list)      # 지은 발문 항목 id, 발문 항목 id → 앞 항목에서 넘어온 표식
    for cls, items in rows:
        new = []
        for bb, t in items:
            R = _rect(bb)
            if cls == "표":
                new.append((bb, ttxt[id(bb)]))
                continue
            if cls == "선택지(텍스트)":
                new.append((bb, _choice_text(page, cells, R, ctab[id(bb)], t, lines, tabs, eqo, math, stats)))
                continue
            if cls not in TEXT_CLASSES + ("안내(텍스트)",):     # 확인 사항 안내도 PDF 글로(「※」·줄 이음)
                new.append((bb, t))
                continue
            t = _unmark(t, owned)
            ex = ex_all + (ex_stem if cls == "문제(텍스트)" else [])
            bx = _on_bogi(bogi, R) if cls == "글상자(텍스트)" else None
            area = R + ([bx] if bx else [])
            prows = _pdf_rows(cls, R, area, ex, nofig, eqo, figs, stats)
            if prows is None:
                new.append((bb, t))               # 못 지으면 뼈대 글(표가 가진 그림 표식은 뺌)을 그대로 둔다
                continue
            prows, k, split = _split_box_title(prows, R, bx) if cls == "글상자(텍스트)" else (prows, None, None)
            inn, tabbed, boxed = _element_items(cls, bb, R, figs, tabs, loose, owned_figs, boxes)
            marks = _element_marks(cls, t, R, inn, tabbed, boxed, _body_rows(nofig, area, ex), figs + tabs, numof, bogi)
            done.add(id(bb))
            marks += [(m_, prows[0][0] if prows else None, *x_) for m_, *x_ in carry.pop(id(bb), [])]   # 첫 문장 끝 뒤
            spill = [] if nxt.get(id(bb)) not in done | {None} else None
            txt = place_marks(join_rows(prows), marks, spill)
            txt = join_primes(txt) if math else txt
            if spill:
                carry[nxt[id(bb)]] += spill
            if split:
                extra.append(split)
                stats["보기 위 발문 분리"] += 1
            if bx is not None and k is not None:
                bb = [list(bx)] if isinstance(bb[0], (list, tuple)) else list(bx)    # 〈보기〉 요소 경계 = 상자 선
            new.append((bb, txt))
        out.append((cls, new))
    if extra:
        _add_stems(out, extra)
    if newfig:
        out = _add_figs(out, newfig)
    out = _tidy(page, out, math)
    if pts:
        _put_points(out, pts, pt_rects)
    return put_number(out, num)

#!/usr/bin/env python3
"""문항 영역 → 요소별 박스(문제·보기·선택지·그림·표). 문항 번호 「N.」은 발문 첫 글, 배점 「[N점]」은 발문 끝 글.

기하(bbox)는 PDF에서 확정한다(요소 뼈대). 요소 글은 pdftext.pdf_first_rows 가 PDF 글자층으로 짓는다.
"""
import re

from .. import pdfpage
from ..pdfpage import Rect

from ..exam import layout as L
from .. import profiles as PROF
from ..exam import schema as S

CHOICES = "①②③④⑤"
CHOICE_RE = re.compile(f'[{CHOICES}]')
NUM_RE = re.compile(r'^\s*(\d{1,2})[.．]')
_PUA_CH = re.compile(r'[\ue000-\uf8ff]')     # 수식 글꼴 글리프(PDF 글자층에서 글로 못 읽음)
BOGI_LABEL = re.compile(r'[<〈][\s]*보[\s]*기[\s]*[>〉]')
BOGI_ITEM = re.compile(r'(?:^|\n)\s*(?:\([가-하]\)|[㉠-㉭]|[ㄱ-ㅎ][.．])')
# 요소를 이어 붙이면 원문이 되도록 클래스는 서로 배타적이어야 한다.
# 번호·배점은 PDF 자리·값으로 발문 앞·끝 글로 붙인다(값은 source_data_info에도 있다).
CLASS_ORDER = {"문제(텍스트)": 1, "글상자(텍스트)": 3,
               "그림": 4, "표": 5, "선택지(텍스트)": 6}
TABLE_MIN_CELLS = 2
FRAME_AREA = 0.5          # 페이지 면적의 이 비율을 넘으면 표가 아니라 페이지 테두리
ASPECT_MAX = 12.0         # 종횡비가 이보다 극단적이면 컬럼 구분선


def _in(rect, reg, pad=2.0):
    """rect 중심이 문항 영역 안인가."""
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    return reg[0] - pad <= cx <= reg[2] + pad and reg[1] - pad <= cy <= reg[3] + pad


def _union(rects):
    return (min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[2] for r in rects), max(r[3] for r in rects))


def _overlap_ratio(a, b):
    """IoU — 두 박스가 사실상 같은 영역인지."""
    ox = min(a[2], b[2]) - max(a[0], b[0])
    oy = min(a[3], b[3]) - max(a[1], b[1])
    if ox <= 0 or oy <= 0:
        return 0.0
    inter = ox * oy
    union = ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)
    return inter / union


def number_rect(page, reg):
    """문항번호 span. 영역 좌상단에서 시작하는 `5.` 형태."""
    best = None
    for blk in pdfpage.text(page, "dict")["blocks"]:
        if blk.get("type"):
            continue
        for line in blk["lines"]:
            for s in line["spans"]:
                if not NUM_RE.match(s["text"]) or not _in(s["bbox"], reg):
                    continue
                if abs(s["bbox"][1] - reg[1]) > 12:      # 영역 첫 줄만
                    continue
                if best is None or s["bbox"][0] < best[0]:
                    best = tuple(s["bbox"])
    return best


def points_rect(page, reg, n):
    """배점 `[N점]`. 발문과 같은 span에 붙어 있어 span으로는 못 자른다 → search_for."""
    for form in (f"[{n}점]", f"[{n} 점]"):
        for r in pdfpage.search(page, form):
            if _in(r, reg):
                return tuple(r)
    return None


def choice_rects(page, reg):
    """선택지 `①`~`⑤` span. 반환 [(기호, bbox)] — 기호 순서."""
    found = {}
    for blk in pdfpage.text(page, "dict")["blocks"]:
        if blk.get("type"):
            continue
        for line in blk["lines"]:
            for s in line["spans"]:
                m = CHOICE_RE.search(s["text"])
                if not m or not _in(s["bbox"], reg):
                    continue
                found.setdefault(m.group(0), tuple(s["bbox"]))
    return [(c, found[c]) for c in CHOICES if c in found]


FIG_GAP = 2.5      # 이 이하로 붙어 있으면 같은 그림의 조각


def _merge_touching(rects, gap=FIG_GAP):
    """맞닿거나 겹치는 사각형들을 하나로 합친다.

    PDF 생성기가 큰 그림을 가로 스트립으로 쪼개 넣는 경우가 많다(실측: 202403 19번은
    폭 312pt·높이 75pt 조각 3개가 y로 연속). 조각을 그대로 두면 한 문항에 그림 박스가
    여러 개 생긴다. 떨어져 있는 별개 그림은 합쳐지지 않는다.
    """
    todo = [tuple(r) for r in rects]
    out = []
    while todo:
        cur = todo.pop()
        merged = True
        while merged:
            merged = False
            for i, o in enumerate(todo):
                if (cur[0] - gap <= o[2] and o[0] - gap <= cur[2]
                        and cur[1] - gap <= o[3] and o[1] - gap <= cur[3]):
                    cur = (min(cur[0], o[0]), min(cur[1], o[1]),
                           max(cur[2], o[2]), max(cur[3], o[3]))
                    todo.pop(i)
                    merged = True
                    break
        out.append(cur)
    return sorted(out, key=lambda r: (r[1], r[0]))


def choice_box(page, reg, choices):
    """선택지 영역. 기호 span 합집합이 아니라 **기호가 놓인 행 전체**를 쓴다.

    기호 bbox만 합치면 마지막 선택지의 값이 박스 밖으로 밀린다(실측 202403 확통 26번:
    `⑤`는 x 688.8~703.0인데 값 `108`은 703 오른쪽 → 재OCR에서 `⑤ 1`로 잘렸다).
    """
    ys = [b[1] for _, b in choices] + [b[3] for _, b in choices]
    lo, hi = min(ys) - 2, max(ys) + 2
    rws = [r for r in L.rows(page, [reg[0], reg[2]])
           if r[0] == 0 and lo <= r[2] <= min(hi + (max(ys) - min(ys)), reg[3] + 2)]
    boxes = [r[4] for r in rws if r[4][3] >= lo and r[4][1] <= hi + (max(ys) - min(ys))]
    u = _union(boxes + [b for _, b in choices])
    # 분수 선택지는 분자·분모가 기호 행 위아래로 튀어나와 bbox에 잘린다
    # (실측 2023수능 q19·q20: 분자 상단 관통, ⑤ 끝 "h" 이탈). 밴드 ±14pt 안의
    # 짧은 비한글 토큰(숫자·변수·단위)만 흡수 — 한글 발문 줄은 끌어오지 않는다.
    use = PROF.flag("choice_pad")
    extra = []
    if use:
        # 위·아래 이웃 텍스트 행(한글 포함)을 넘지 않는다 — 발문 끝줄·보기 ㄷ.·번호 흡수 방지
        hrows = [r[4] for r in L.rows(page, [reg[0], reg[2]])
                 if r[0] == 0 and re.search(r'[가-힣ㄱ-ㅎ㉠-㉭]', r[3])]
        ceil = max([b[3] for b in hrows if b[3] <= u[1] + 1], default=u[1] - 14)
        floor = min([b[1] for b in hrows if b[1] >= u[3] - 1], default=u[3] + 14)
        extra = [(x0, y0, x1, y1) for x0, y0, x1, y1, w, *_ in pdfpage.text(page, "words")
                 if reg[0] - 2 <= x0 and x1 <= reg[2] + 2
                 and max(u[1] - 14, ceil) <= y0 and y1 <= min(u[3] + 14, floor)
                 and len(w) <= 4 and not re.search(r'[가-힣ㄱ-ㅎ㉠-㉭]', w)
                 and not re.fullmatch(r'\d+[.．]', w)]
    if extra:
        u = _union([u] + extra)
    # 문항 영역 밖으로 나가지 않는다 — 그림 선택지처럼 y창이 길어질 때 다음 문항을
    # 침범해 재OCR이 남의 지문을 읽는다(실측 과탐 2019수능 q12 → 13번 지문 흡수)
    return (u[0], max(u[1], reg[1] - 2), u[2], min(u[3], reg[3] + 2))


def figure_choices(page, choices, figs):
    """그림 선택지(①~⑤가 각각 그래프)면 {그림 rect: 기호}, 아니면 {}.

    조건: 선택지 5개, 기호 뒤에 텍스트 span이 없고(기호만 있음), 기호마다 오른쪽/아래에
    서로 다른 그림이 하나씩 배정될 것. PDF 좌표만 쓰므로 OCR 오류와 무관하다.
    """
    if len(choices) != 5 or not figs:
        return {}
    for c, b in choices:                    # 기호 옆에 글자가 있으면 그림 선택지가 아니다
        for blk in pdfpage.text(page, "dict")["blocks"]:
            for ln in blk.get("lines", []):
                for s in ln["spans"]:
                    sb = s["bbox"]
                    if (s["text"].strip() and not CHOICE_RE.fullmatch(s["text"].strip())
                            and abs(sb[1] - b[1]) < 4 and b[2] - 1 <= sb[0] < b[2] + 40):
                        return {}
    out, used = {}, set()
    for c, b in choices:
        cand = [f for f in figs if tuple(f) not in used
                and f[0] >= b[0] - 3 and f[1] >= b[1] - 20 and f[1] <= b[3] + 20]
        if not cand:
            return {}
        best = min(cand, key=lambda f: abs(f[0] - b[2]) + abs(f[1] - b[1]))
        used.add(tuple(best))
        out[tuple(best)] = c
    return out


def table_choices(page, reg, choices):
    """표형 선택지를 PDF span으로 복원 → (마크다운 표, 헤더 bbox, 헤더 평문) 또는 None.

    조건: ① 바로 위(4~26pt)에 기호 없는 헤더 행(span 2개 이상), 각 선택지 행의 셀 수가
    헤더 열 수와 같고 PUA가 없을 것. 하나라도 어긋나면 None — 기존 경로로 돌아간다.
    """
    if len(choices) < 5:
        return None
    spans = []
    for blk in pdfpage.text(page, "dict")["blocks"]:
        for ln in blk.get("lines", []):
            for s in ln["spans"]:
                t = s["text"].strip()
                if t and _in(s["bbox"], reg):
                    spans.append((s["bbox"], t))
    top = min(b[1] for _, b in choices)
    # 헤더는 선택지 행과 한 줄 간격(≈17pt) 떨어져 있다. ① 바로 위 12pt 안은 분수
    # 선택지의 분자다 — 헤더로 오인하면 수식 선택지 전부가 표형으로 잡힌다(실측 헛플래그 7건).
    hdr = [(b, t) for b, t in spans if top - 26 <= b[1] <= top - 13
           and not CHOICE_RE.search(t) and not t.endswith(('?', '？', '.'))]
    if len(hdr) < 2:
        return None
    marks = sorted(((b, c) for c, b in choices), key=lambda x: (round(x[0][1]), x[0][0]))
    xs = sorted({round(b[0]) for b, _ in marks})
    split = xs[1] if len(xs) > 1 else None             # 한 행에 선택지 2개인 배치
    cols = sorted((b, t) for b, t in hdr if split is None or b[0] < split - 5)
    if len(cols) < 1:
        return None
    lines = []
    for b, c in marks:
        right = min((b2[0] for b2, _ in marks if abs(b2[1] - b[1]) < 3 and b2[0] > b[0] + 5),
                    default=reg[2] + 5)
        cells = sorted((sb[0], t) for sb, t in spans
                       if abs(sb[1] - b[1]) < 4 and b[2] - 1 <= sb[0] < right - 1)
        if len(cells) != len(cols):
            return None
        lines.append((c, [t for _, t in cells]))
    # 모든 행이 표 구조를 통과한 뒤에만 PUA 판정 — 먼저 보면 일반 수식 선택지가
    # 전부 table_choice_pua로 잡힌다(실측 헛플래그 73건)
    if any(_PUA_CH.search(t) for _, cs in lines for t in cs) or \
            any(_PUA_CH.search(t) for _, t in cols):
        return "PUA"
    head = "|  | " + " | ".join(t for _, t in cols) + " |"
    sep = "| --- " * (len(cols) + 1) + "|"
    body = "\n".join(f"| {c} | " + " | ".join(cs) + " |" for c, cs in lines)
    return (f"{head}\n{sep}\n{body}", _union([b for b, _ in hdr]),
            re.sub(r'\s', '', ''.join(t for _, t in sorted(hdr))))


def _strip_header(items, hdr_bb, hdr_join):
    """발문에 흘러든 표형 선택지 헤더 줄을 걷어내고 bbox를 헤더 위로 자른다."""
    def norm(x):                       # OCR은 Ⅰ·Ⅱ를 ASCII I·II로 낸다(실측 202403 q10)
        x = re.sub(r'\s', '', x)
        for a, b in (('Ⅳ', 'IV'), ('Ⅲ', 'III'), ('Ⅱ', 'II'), ('Ⅰ', 'I')):
            x = x.replace(a, b)
        return x
    hj = norm(hdr_join)
    out = []
    for bb, t in items:
        t = re.sub(r'<table.*?(?:</table>|$)', '', t, flags=re.S)       # OCR이 다시 읽은 선택지 표
        t = '\n'.join(ln for ln in t.split('\n') if not ln.strip().startswith('|'))
        ls = t.split('\n')
        cut = max(0, len(ls) - 3)      # 헤더는 발문 끝에 흘러든다 — 앞쪽 부제 줄 보호
        keep = ls[:cut] + [ln for ln in ls[cut:]
                           if not (len(norm(ln)) >= 2 and norm(ln) in hj)]
        rects = bb if bb and isinstance(bb[0], (list, tuple)) else [bb]   # 여러 사각형 발문 대응
        rects = [(r[0], r[1], r[2], min(r[3], hdr_bb[1] - 1)) if r[1] < hdr_bb[1] else r
                 for r in rects if r[1] < hdr_bb[1] - 1 or r[1] >= hdr_bb[3]]
        rects = rects or [bb if not isinstance(bb[0], (list, tuple)) else bb[0]]
        bb = rects if len(rects) > 1 else rects[0]
        out.append((bb, '\n'.join(keep).strip()))
    return out


def beside_body(spans, reg, b, others):
    """그림·표 b 옆(가로로 안 겹침) 같은 높이에 한글 본문 조각이 있는가. 상자·선택지·이웃 그림·표(others) 안 글자는
    본문이 아니다 — 나란히 놓인 두 표는 서로의 칸 글자를 옆 글로 삼지 않는다."""
    return any(re.search(r'[가-힣]{2}', t) and _in(sb, reg) and b[1] < (sb[1] + sb[3]) / 2 < b[3]
               and (sb[2] <= b[0] or sb[0] >= b[2]) and not any(_in(sb, o) for o in others)
               for _, _, t, sb in spans)


def figure_rects(page, reg):
    """그림. 머리말 제목 이미지는 layout에서 걸러진 것을 쓰고, 쪼개진 조각은 합친다."""
    return _merge_touching([r for r in L.drawn_figure_rects(page) if _in(r, reg)])


def table_rects(page, reg):
    """표. 페이지 테두리와 컬럼 구분선을 걸러낸다(둘 다 find_tables가 표로 잡는다)."""
    W, H = page.rect[2], page.rect[3]
    out = []
    tables = pdfpage.tables(page)
    if PROF.flag("table_clip_retry") and any(
            (t.bbox[2] - t.bbox[0]) * (t.bbox[3] - t.bbox[1]) > FRAME_AREA * W * H for t in tables):
        # 페이지 테두리가 거대한 표로 잡히면 그 안의 진짜 표를 삼킨다 — 문항 영역으로 좁혀
        # 다시 찾는다(실측 202303 q04: 발문 옆 3×2 표가 사라져 OCR 표가 영역 전체 bbox로 승격)
        tables = [t for t in tables if not _in(t.bbox, reg)] + \
                 pdfpage.tables(page, clip=Rect(reg))
    for t in tables:
        bb = t.bbox
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if w <= 0 or h <= 0 or w * h > FRAME_AREA * W * H:
            continue
        if max(w / h, h / w) > ASPECT_MAX:
            continue
        if t.row_count < TABLE_MIN_CELLS or t.col_count < TABLE_MIN_CELLS:
            continue
        if _in(bb, reg):
            out.append((tuple(bb), t))
    return out


def _components(rects, tol=4.0):
    """맞닿은 선분들을 연결 성분으로 묶는다 — 상자 하나 = 성분 하나."""
    comps = []
    for r in rects:
        merged = [r]
        rest = []
        for c in comps:
            if any(cr[0] - tol <= x[2] and x[0] - tol <= cr[2]
                   and cr[1] - tol <= x[3] and x[1] - tol <= cr[3]
                   for cr in c for x in merged):
                merged += c
            else:
                rest.append(c)
        comps = rest + [merged]
    return [_union(c) for c in comps]


def bogi_rect(page, reg, choices):
    """보기 영역. 테두리 상자를 우선 쓰고, 없으면 라벨/조건 항목 ~ 첫 선택지 전.

    상자 테두리는 얇은 선 여러 개로 쪼개져 있다. **모든 선의 합집합을 쓰면 안 된다** —
    컬럼 구분선(세로 900pt)과 표준정규분포표 테두리까지 섞여 컬럼 전체가 보기가 된다
    (실측 202203 q15, 202410 q28). 선을 연결 성분으로 묶어 상자 후보를 분리하고,
    그 안에 보기 라벨/조건 항목 텍스트가 실제로 있는 상자만 채택한다.
    """
    top = min((b[1] for _, b in choices), default=reg[3])
    segs = [g["rect"] for g in pdfpage.drawings(page)
            if _in(g["rect"], (reg[0], reg[1], reg[2], top + 2), pad=6)
            and reg[0] - 6 <= g["rect"][0] and g["rect"][2] <= reg[2] + 3      # 컬럼 구분선 배제
            and (g["rect"][3] - g["rect"][1]) < 500]
    segs = [r for r in segs if (r[2] - r[0]) > 40 or (r[3] - r[1]) > 40]
    if segs:
        rws = [r for r in L.rows(page, [reg[0], reg[2]]) if r[0] == 0]
        found = []
        for u in _components(segs):
            if not ((u[2] - u[0]) > (reg[2] - reg[0]) * 0.5 and (u[3] - u[1]) > 20):
                continue
            inside = [r for r in rws if u[1] - 2 <= r[2] <= u[3] + 2]
            # 라벨이 없는 조건 상자도 있다(실측 202506 q20 첫 상자) → 한글 행만 있으면 인정.
            # 정규분포표 같은 좁은 상자는 위 너비 필터가 거른다.
            if any(re.search(r'[가-힣]', r[3]) for r in inside):
                found.append(u)
        if found:
            found.sort(key=lambda u: u[1])
            return found, "테두리"
    # 테두리가 없으면 라벨·조건 항목의 y 범위로. (폴백은 상자 1개만)
    # 컬럼 경계를 [reg[0], reg[2]]로 줘야 옆 단 텍스트를 먹지 않는다(실측: 우측이 715.9까지 번짐).
    rws = [r for r in L.rows(page, [reg[0], reg[2]]) if r[0] == 0 and reg[1] <= r[2] < top]
    labeled = [r for r in rws if BOGI_LABEL.search(r[3])]
    item_re = BOGI_ITEM
    if not PROF.flag("bogi_paren_items"):
        # 과탐은 "(가)에서 …"로 시작하는 발문 줄이 흔하다(그림 부제 언급) — 테두리 없는
        # 보기 판정에 (가) 항목을 쓰면 발문 뒷부분이 글상자가 된다(실측 202304 q20 등 7문항)
        item_re = re.compile(r'(?:^|\n)\s*(?:[㉠-㉭]|[ㄱ-ㅎ][.．])')
    items = [r for r in rws if item_re.search('\n' + r[3])]
    # 라벨이 있거나 조건 항목이 2개 이상일 때만 보기로 본다.
    # 항목 1개는 본문의 "위의 (가)에 알맞은 수를" 같은 언급일 수 있다(실측 오탐).
    hit = labeled or (items if len(items) >= 2 else [])
    if not hit:
        return None, None
    y1 = min(r[4][1] for r in hit)
    body = [r for r in rws if r[4][1] >= y1]
    u = _union([r[4] for r in body]) if body else None
    return ([u] if u else None), "텍스트"


# ── 텍스트 분할 ────────────────────────────────────────────────────────────────

def _box_plain(page, box):
    """상자 안 PDF 평문 행들."""
    return [r[3] for r in L.rows(page, [box[0], box[2]])
            if r[0] == 0 and box[1] - 1 <= r[2] <= box[3] + 1]


def segment_plan(page, reg, boxes, choices):
    """다중 상자 문항의 구간 계획 [(kind, bbox)] — body/box 교대, 읽기순서.

    구간마다 따로 글을 짓는다 — 좌표는 확실하므로 글 내용으로 나누지 않는다.
    body 구간은 상자 사이 실제 행들의 y범위로 조인다.
    """
    rws = [r for r in L.rows(page, [reg[0], reg[2]]) if r[0] == 0]
    bottom = min((b[1] for _, b in choices), default=reg[3])
    # 아래 끝은 선택지 줄 윗변 — 기호 위로 솟은 분수 분자처럼 평문 글자 없이 선택지 줄에 맞닿아 쌓인 행은 선택지 몫이다
    while choices:
        up = [r[4][1] for r in rws if not r[3].strip() and r[4][1] < bottom <= r[4][3] + 1]
        if not up:
            break
        bottom = min(up)
    edges = [reg[1]] + [v for b in boxes for v in (b[1], b[3])] + [bottom]
    plan = []
    for k in range(len(boxes) + 1):
        lo, hi = edges[2 * k], edges[2 * k + 1]
        inside = [r[4] for r in rws if lo - 1 <= r[2] and r[4][3] <= hi + 1]
        if inside:
            u = _union(inside)
            plan.append(('body', (reg[0], max(u[1], lo), reg[2], min(u[3], hi))))
        if k < len(boxes):
            plan.append(('box', tuple(boxes[k])))
    return plan


def _raise_to_bogi_head(page, boxes):
    """「< 보 기 >」 머리글은 상자 윗선 위에 얹혀 있어 테두리가 글자를 반으로 자른다 — 윗선을 머리글 위쪽까지 올린다
    (점역교정사 전달물은 테두리 그림뿐이다)."""
    hdr = [s_["bbox"] for blk in pdfpage.text(page, "dict")["blocks"] for ln in blk.get("lines", [])
           for s_ in ln["spans"] if re.fullmatch(r'[<>〈〉\s]*(?:보\s*기)?[<>〈〉\s]*', s_["text"])
           and s_["text"].strip()]
    adj = []
    for b in boxes:
        top = [h[1] for h in hdr if b[0] - 2 <= h[0] and h[2] <= b[2] + 2
               and abs((h[1] + h[3]) / 2 - b[1]) <= 8]
        adj.append((b[0], min([b[1]] + [t - 1 for t in top]), b[2], b[3]))
    return adj


def _fig_straddles(b, figs):
    """그림이 상자 경계에 걸치면 상자 오검이다 — 정상은 완전 포함 또는 완전 분리(그림 속 물체 사각형을 글상자로 잡은 것)."""
    for f in figs:
        ox = min(f[2], b[2]) - max(f[0], b[0])
        oy = min(f[3], b[3]) - max(f[1], b[1])
        if ox <= 0 or oy <= 0:
            continue
        inside = (b[0] - 3 <= f[0] and f[2] <= b[2] + 3
                  and b[1] - 3 <= f[1] and f[3] <= b[3] + 3)
        if not inside and ox * oy > 0.2 * (f[2] - f[0]) * (f[3] - f[1]):
            return True
    return False


def element_skeleton(page, reg, points=None, pdf_plain=None, qnum=None):
    """PDF 만으로 정하는 요소 뼈대 — 상자·영역 기하(dict). 요소 목록은 skeleton_rows 가 짓는다.
    배점은 PDF 평문의 `[N점]` 에서 읽는다."""
    if points is None and pdf_plain:
        pm = S.POINTS_RE.search(pdf_plain)
        if pm:
            points = int(pm.group(1))
    choices = choice_rects(page, reg)
    boxes_pre, how = bogi_rect(page, reg, choices)

    nr = number_rect(page, reg)
    if not nr and qnum:
        # 세트문항 첫 문항은 영역 상단이 공통지문 머리라 번호가 첫 줄에 없다
        nr = next((tuple(w[:4]) for w in pdfpage.text(page, "words")
                   if w[4] in (f"{qnum}.", f"{qnum}．") and _in(w[:4], reg)
                   and w[0] - reg[0] < 8), None)

    figs = figure_rects(page, reg)
    tabs = table_rects(page, reg)

    boxes_b = list(boxes_pre or [])
    # 표 테두리를 보기 상자로도 잡아 같은 영역이 글상자·표에 중복 수록되는 것 방지
    # (실측 과탐 2019수능 q02 등 9문항 — 표가 곧 조건 상자인 문항은 표 요소만 남긴다)
    boxes_b = [b for b in boxes_b
               if not any(_overlap_ratio(b, tb) > 0.8 for tb, _ in tabs)]

    if PROF.flag("postpass_always") and boxes_b:
        boxes_b = _raise_to_bogi_head(page, boxes_b)
    boxes_b = [b for b in boxes_b if not _fig_straddles(b, figs)]
    if choices and boxes_b:
        ct = min(b[1] for _, b in choices)
        boxes_b = [(b[0], b[1], b[2], min(b[3], ct - 1)) for b in boxes_b if b[1] < ct - 1]

    # 발문 영역: 영역 상단 ~ (보기/그림/표/선택지 중 가장 위) 전.
    # 단, 영역 상단에 붙어 시작하는 요소는 발문 **옆**에 배치된 것이다(실측 202410 q28:
    # 표준정규분포표가 발문 우측 y170에 위치) — 하한으로 쓰면 발문 박스가 8pt로 붕괴한다.
    # 옆에 본문 글이 있는 그림·표도 발문 옆 배치다 — 발문이 그 옆으로 이어지므로 하한으로 쓰면 옆 줄이 어느 상자에도 들지 않는다
    others = list(boxes_b) + [b for _, b in choices] + list(figs) + [t[0] for t in tabs]
    spans = L.spans(page)
    side = lambda b: beside_body(spans, reg, b, others)
    tops = [b[1] for b in boxes_b] + [f[1] for f in figs if not side(f)] + \
           [t[0][1] for t in tabs if not side(t[0])] + [b[1] for _, b in choices]
    tops = [t for t in tops if t > reg[1] + 20]
    q_bottom = min(tops) if tops else reg[3]

    return {"page": page, "reg": reg, "qnum": qnum, "points": points, "how": how,
            "choices": choices, "nr": nr, "figs": figs, "tabs": tabs, "boxes": boxes_b,
            "br": boxes_b[-1] if boxes_b else None,
            "stem": (reg[0], reg[1], reg[2], max(q_bottom, reg[1] + 8)),
            # 다중 상자 문항은 구간(발문·상자 교대)마다 따로 항목을 둔다
            "plan": segment_plan(page, reg, boxes_b, choices) if boxes_b else None,
            "fig_choice": (figure_choices(page, choices, figs)
                           if PROF.flag("fig_choices") else {}),
            # 표형 선택지: (마크다운 표, 헤더 bbox, 헤더 평문), PUA 가 들어 못 지은 것 "PUA", 아니면 None
            "tchoice": (table_choices(page, reg, choices)
                        if choices and PROF.flag("table_choices") else None)}


def skeleton_rows(sk):
    """뼈대만으로 지은 요소 목록과 메타 — 글은 PDF 에서 오는 것(번호·배점·그림 라벨·표형 선택지)만."""
    if sk["plan"]:
        body = [(bb, "") for kind, bb in sk["plan"] if kind == 'body']
        bogi = [(bb, "") for kind, bb in sk["plan"] if kind == 'box']
    else:
        body, bogi = [(sk["stem"], "")], []
    rows = _head_rows(sk, f"{sk['qnum']}." if sk["qnum"] else "", body, bogi,
                      [(bb, "") for bb, _ in sk["tabs"]])
    n = len(sk["choices"])
    cflags = [f"choices_{n}"] if n and n != 5 else []
    return _tail_rows(sk, rows, "", cflags, [] if sk["nr"] else ["no_number_box"], sk["points"])


# 글이 빈 글 요소는 눈검수 명단에 올린다
TEXT_MISSING = {"글상자(텍스트)": "bogi_text_missing", "선택지(텍스트)": "choice_text_missing"}


def text_missing_flags(rows):
    """빈 글 항목이 있는 글 요소마다 그 플래그 — 번호만 남은 선택지도(그 번호를 단 그림이 없으면). rows = [(class_name, [(bbox, text)])]"""
    figs = {t for c, items in rows if c == "그림" for _, t in items}
    bare = lambda c, t: c == "선택지(텍스트)" and not t.startswith(("|", "<")) and set(re.findall(r"([①-⑤])\s*(?=[①-⑤]|$)", t)) - figs
    return [TEXT_MISSING[c] for c, items in rows
            if c in TEXT_MISSING and any(not (t or "").strip() or bare(c, t) for _, t in items)]


def _head_rows(sk, number, body_items, bogi_items, tables):
    """번호·발문·글상자·그림·표 요소. 발문 항목은 프로파일 규칙으로 테두리를 다시 짓는다."""
    page, reg, choices, figs, tabs, boxes_b = (sk["page"], sk["reg"], sk["choices"],
                                               sk["figs"], sk["tabs"], sk["boxes"])
    rows = [("문항번호", [(sk["nr"], number)])] if sk["nr"] else []
    if PROF.flag("stem_rects"):
        cbox = [choice_box(page, reg, choices)] if choices else []   # 분수 선택지의 분자까지
        caps = [c for f in figs for c in figure_caption_boxes(page, f)]   # 그림 테두리에 들어갈 부제
        body_items = stem_rects(page, reg, body_items, caps=caps, blocks=
                                figs + [tb for tb, _ in tabs] + list(boxes_b or []) + cbox,
                                choice_marks=[b for _, b in choices] + cbox)
    if PROF.flag("stem_unit"):
        body_items = stem_unit(body_items, figs, [tb for tb, _ in tabs], list(boxes_b or []),
                               min((b[1] for _, b in choices), default=reg[3] + 1))
    rows.append(("문제(텍스트)", body_items))
    if bogi_items:
        rows.append(("글상자(텍스트)", bogi_items))
    fig_choice = sk["fig_choice"]
    for f in figs:
        # 그림 선택지는 라벨 자리에 선택지 기호 — 점역 앵커 "그림 ①"이 된다
        fb = f
        if PROF.flag("caption_in_figure") and not fig_choice.get(tuple(f)):
            fb = _union([f] + figure_caption_boxes(page, f))   # (가)(나) 부제도 그림 테두리 안에
        rows.append(("그림", [(fb, fig_choice.get(tuple(f)) or figure_label(page, reg, f))]))
    rows += [("표", [(bb, t)]) for bb, t in tables]
    return rows


def _tail_rows(sk, rows, ctext, cflags, flags, points):
    """선택지·배점 요소를 더하고 읽기순서로 세운다. cflags = 보통 선택지 경로에서만 다는 플래그."""
    page, reg, choices = sk["page"], sk["reg"], sk["choices"]
    if sk["tchoice"] == "PUA":
        flags.append("table_choice_pua")
    if sk["fig_choice"]:
        # 그림 선택지: 텍스트는 기호 + 그림 앵커 (수식·한글 없음이 확인된 경우만)
        order = sorted(sk["fig_choice"].values())
        cbb = _union([b for _, b in choices] + [f for f in sk["fig_choice"]])   # 기호와 그림 전체
        rows.append(("선택지(텍스트)", [(cbb, "  ".join(f"{c} [그림 {c}]" for c in order))]))
        flags.append("figure_choices")
    elif isinstance(sk["tchoice"], tuple):
        # 표형 선택지(열 헤더 + ①~⑤ 행) — PDF span으로 셀 단위 복원. OCR은 헤더를
        # 발문에 흘리고 행을 뒤섞는다(실측 202310 q15·q16, 202403 q10, 202406 q3).
        ttext, hdr_bb, hdr_join = sk["tchoice"]
        rows = [(c, _strip_header(items, hdr_bb, hdr_join) if c == "문제(텍스트)" else items)
                for c, items in rows]
        cb = choice_box(page, reg, choices)
        rows.append(("선택지(텍스트)", [(_union([cb, hdr_bb]), ttext)]))
    else:
        if choices:
            rows.append(("선택지(텍스트)", [(choice_box(page, reg, choices), ctext)]))
        flags += cflags

    if PROF.flag("stem_loose_rows") and not add_loose_rows(page, reg, rows):
        flags.append("uncovered_text")
    pr = points_rect(page, reg, points) if points else None
    if not pr:
        flags.append("no_points_box")
    rows = S.marks_into_stem(rows + ([("배점", [(pr, f"[{points}점]")])] if pr else []))   # 번호는 발문 앞, 배점(PDF 값)은 끝 글로

    # 배열은 실제 읽기순서(y → x)로 — 이어 붙였을 때 원문 순서가 되게.
    rows.sort(key=lambda kv: _group_key(kv[0], kv[1]))

    qtype = "객관식" if choices else "단답형"
    return rows, {"points": points, "types_of_problems": qtype,
                  "bogi_by": sk["how"], "flags": flags}


def add_loose_rows(page, reg, rows):
    """문항 영역 안 PDF 글 줄은 한 요소에 든다 — 어느 요소 테두리에도 닿지 않은 줄을 발문 항목 테두리에 더한다.

    발문 상자가 첫 그림·상자 위에서 끝나면 그 아래로 이어지는 발문 줄이 어느 요소에도 들지 않는다.
    줄 테두리가 어느 요소 테두리와 줄 높이 4분의 1 여유 안에서 겹치면 그 요소 글(그림 라벨, 선택지 수식의
    위 끝)로 둔다. 줄은 가장 가까운 위쪽 발문 항목에, 다른 요소를 덮지 않는 만큼 이어 묶는다. rows 를 고치고,
    더할 줄이 남았는데 발문 항목이 없으면 False.
    ponytail: 그림 상자 밖에 놓인 그림 속 글(⋮, 그림 이름)도 발문에 붙는다. PDF 에 둘을 가를 구조 표지가 없다."""
    rect = lambda bb: list(bb) if bb and isinstance(bb[0], (list, tuple)) else [bb]
    els = [r for _, items in rows for bb, _ in items for r in rect(bb) if r]
    near = lambda b, r, pad: b[0] < r[2] + pad and r[0] - pad < b[2] and b[1] < r[3] + pad and r[1] - pad < b[3]
    loose = [bb for ci, _, y, t, bb in L.rows(page, [reg[0], reg[2]])
             if ci == 0 and reg[1] - 2 <= y and bb[3] <= reg[3] + 2 and t.strip()
             and not any(near(bb, r, (bb[3] - bb[1]) / 4) for r in els)]
    if not loose:
        return True
    stems = [(gi, ii) for gi, (c, items) in enumerate(rows) if c == "문제(텍스트)" for ii in range(len(items))]
    if not stems:
        return False
    groups = [[loose[0]]]
    for b in loose[1:]:
        if any(_hits(_union(groups[-1] + [b]), r) for r in els):
            groups.append([b])
        else:
            groups[-1].append(b)
    for g in groups:
        u = _union(g)
        gi, ii = ([s for s in stems if rect(rows[s[0]][1][s[1]][0])[0][1] <= u[1]] or stems)[-1]
        bb, t = rows[gi][1][ii]
        rows[gi][1][ii] = ([list(r) for r in rect(bb)] + [list(u)], t)
    return True


def figure_label(page, reg, f):
    """그림 바로 아래(또는 안쪽 하단)의 부제 "(가)"/"(나)" — 점역 시 그림 앵커 식별자.

    부제가 없는 그림은 빈 문자열(전달 시트가 번호를 매긴다). 나란한 그림들의 부제
    "(가) (나)"는 한 행으로 병합되므로 행이 아니라 **단어** 단위로 찾는다: 그림 하단
    바로 아래(+25pt), 단어 중심이 그림 x범위 안에 있는 "(한글/숫자 1-2자)" 단어.
    원본이 (가)(나)를 이미지 한 장으로 임베드한 경우 부제가 여러 개다 — x순으로
    전부 이어 "(가)(나)"로 기록한다(점역 앵커가 두 부제 모두 가리키도록).
    """
    return "".join(w for *_, w in sorted(_label_words(page, f)))


def figure_caption_boxes(page, f):
    """figure_label과 같은 기준으로 찾은 부제 단어 "(가)" 등의 bbox들."""
    return [w[:4] for w in _label_words(page, f)]


def _label_words(page, f):
    """그림 f 의 부제 단어 [(x0, y0, x1, y1, "(가)")]. 본문 문장 속 「(가)」는 부제가 아니다 — 이어진 낱말 묶음이 마침표로
    끝나거나 쪽 너비의 5분의 1(단의 절반 가까이)을 넘는 줄(「(가) 기간을 60분으로 환산한다.」)이다. 「(가) 통과 전」처럼 짧은
    이름이 딸린 것은 부제다."""
    LB = re.compile(r'\(\s*([가-힣0-9]{1,2})\s*\)')
    words = [w for w in pdfpage.text(page, "words") if w[4].strip()]
    out = []
    for w in words:
        x0, y0, x1, y1 = w[:4]
        m = LB.fullmatch(w[4].strip())
        if not (m and f[3] - 6 <= y0 <= f[3] + 25 and f[0] - 5 <= (x0 + x1) / 2 <= f[2] + 5):
            continue
        row = sorted(v for v in words if abs((v[1] + v[3]) / 2 - (y0 + y1) / 2) < 3)
        k = row.index(w)
        a = b = k
        close = lambda p, q: q[0] - p[2] < 1.2 * (y1 - y0)
        while a and close(row[a - 1], row[a]):
            a -= 1
        while b + 1 < len(row) and close(row[b], row[b + 1]):
            b += 1
        if not row[b][4].rstrip().endswith(".") and row[b][2] - row[a][0] < page.rect.width / 5:
            out.append((x0, y0, x1, y1, f"({m[1]})"))
    return out


MARK_CLS = {"그림": "그림", "표": "표", "글상자": "글상자(텍스트)"}
MARK_RE = re.compile(r'\((그림|표|글상자)(?:@([\d.]+),([\d.]+))?\)')


def link_markers(rows):
    """문제·글상자 텍스트의 (그림)/(표)/(글상자) 표식에 요소 번호를 붙인다 → (그림2).

    번호 = 문항 JSON 안에서 그 클래스 요소의 순번(읽기순서, 1부터). 문항 단위 텍스트를
    요소별로 다시 나누거나, 나중에 그림 설명을 제자리에 넣을 때 이 번호로 찾는다.
    · 발문 표식은 stem_unit이 남긴 좌표 토큰으로 정확히 매칭
    · 글상자 안 표식은 그 상자 안 요소를 위→아래 순서로 차례로
    · 좌표 없는 발문 표식(나누지 않은 발문)은 상자 밖 요소 중 안 쓴 것을 차례로
    """
    first = lambda bb: bb[0] if isinstance(bb[0], (list, tuple)) else bb
    els, choice_fig = {}, set()                        # 클래스 → [(rect, 번호)]
    for cls, items in rows:
        for bb, t in items:
            els.setdefault(cls, []).append((first(bb), len(els.get(cls, [])) + 1))
            if cls == "그림" and (t or "")[:1] in tuple("①②③④⑤"):
                choice_fig.add(len(els[cls]))           # 그림 선택지는 선택지 소속
    boxes = [r for r, _ in els.get("글상자(텍스트)", [])]
    inside = lambda r, b: b[0] - 3 <= r[0] and r[2] <= b[2] + 3 and b[1] - 3 <= r[1] and r[3] <= b[3] + 3
    used = set()

    def sub(text, pool):
        def rep(m):
            c = MARK_CLS[m.group(1)]
            if m.group(2):
                x, y = float(m.group(2)), float(m.group(3))
                # 요소 사각형은 교정 단계에서 조금 바뀔 수 있다 — 좌상단이 가장 가까운 것(15pt 이내)
                hit = sorted((abs(r[0] - x) + abs(r[1] - y), r, k) for r, k in els.get(c, []))
                hit = [(r, k) for d, r, k in hit[:1] if d < 15]
            else:
                hit = [(r, k) for r, k in pool(c) if (c, k) not in used]
                if not hit and c == "그림":        # 그림이 표로 승격된 경우(이미지 속 표)
                    hit = [(r, k) for r, k in pool("표") if ("표", k) not in used]
                    if hit:
                        used.add(("표", hit[0][1]))
                        return f"(표{hit[0][1]})"
            if not hit:
                # 가리킬 요소가 없는 표식(선택지 그림을 OCR이 본문에 표시한 것 등)은 지운다
                return "\x00"
            used.add((c, hit[0][1]))
            return f"({m.group(1)}{hit[0][1]})"
        return MARK_RE.sub(rep, text)
    for i, (cls, items) in enumerate(rows):
        if cls == "글상자(텍스트)":
            rows[i] = (cls, [(bb, sub(t, lambda c, b=first(bb): [e for e in els.get(c, []) if inside(e[0], b)]))
                             for bb, t in items])
    for i, (cls, items) in enumerate(rows):
        if cls == "문제(텍스트)":
            rows[i] = (cls, [(bb, re.sub(r'\n?\x00', '', sub(t, lambda c: [
                                 e for e in els.get(c, []) if not any(inside(e[0], b) for b in boxes)
                                 and not (c == "그림" and e[1] in choice_fig)])).strip())
                             for bb, t in items])


def _group_key(cls, items):
    """요소 그룹의 읽기 차례 열쇠 — 첫 항목 첫 사각형의 위(y)·왼쪽(x), 같으면 클래스 차례."""
    bb = items[0][0]
    r = bb[0] if bb and isinstance(bb[0], (list, tuple)) else bb   # 여러 사각형이면 첫 것
    return (round(r[1], 1), round(r[0], 1), CLASS_ORDER.get(cls, 9))


def reading_order(rows):
    """문항 단위 읽기 순서 — 표식으로 이미 불린 요소는 빼고 위→아래 요소 번호 목록.

    ["문제(텍스트)1", "글상자(텍스트)1", "선택지(텍스트)1", …] 을 차례로 잇고
    각 텍스트 안의 (그림2)·(표1)·(글상자1) 표식을 그 요소로 펼치면 문항 전체가 된다
    (점역본을 문항 단위로 받아도 이 순서로 요소별로 다시 나눈다).
    """
    ids, refs = [], set()
    for cls, items in rows:
        for _, t in items:
            refs |= {f"{MARK_CLS[c]}{k}" for c, k in re.findall(r'\((그림|표|글상자)(\d+)\)', t or "")}
    n = {}
    # 번호는 그룹 차례로 매기고 순서는 그룹 첫 항목 자리로 정한다(그룹 안 항목은 그 차례대로). _tail_rows 가 이미
    # 자리 차례로 세운 그룹은 그대로이고, 그 뒤 덧붙은 그룹(pdf_first_rows 가 더하는 글상자 등)만 제자리로 옮긴다.
    for cls, items in rows:
        for _ in items:
            n[cls] = n.get(cls, 0) + 1
            ids.append((_group_key(cls, items), f"{cls}{n[cls]}"))
    return [i for _, i in sorted(ids, key=lambda x: x[0]) if i not in refs]


def stem_unit(items, figs, tabs, boxes, ctop):
    """발문 전체를 한 항목으로 — 점역교정사는 발문을 위→아래 한 흐름으로 점역한다(2026-09-26).

    사이에 낀 그림·표는 발문 테두리 안에 포함한다(글상자와 같은 방식, 교정사는 그림 자리를
    "그림"으로, 표는 표 서식으로 점역). 글상자가 사이에 있으면 그 자리에서만 사각형을 나눠
    글상자를 덮지 않게 하고, 텍스트에는 (글상자) 표식을 남긴다.
    """
    if not items:
        return items
    rects = []
    for bb, _ in items:
        rects += list(bb) if bb and isinstance(bb[0], (list, tuple)) else [bb]
    def in_box(r):
        return any(b[0] - 3 <= r[0] and r[2] <= b[2] + 3 and b[1] - 3 <= r[1] and r[3] <= b[3] + 3
                   for b in boxes)
    lo, hi = min(r[1] for r in rects), max(r[3] for r in rects)
    # 발문 줄 사이·옆에 걸친 그림·표만 — 발문 끝난 뒤 아래에 있는 그림은 발문 테두리 밖
    parts = [tuple(r) for r in rects] + [tuple(f) for f in list(figs) + list(tabs)
                                         if not in_box(f) and f[3] <= ctop + 2
                                         and f[1] < hi - 2 and f[3] > lo + 2]
    parts.sort(key=lambda r: r[1])
    segs = [[parts[0]]]
    for p in parts[1:]:
        top = max(q[3] for q in segs[-1])
        if any(b[1] >= top - 3 and b[3] <= p[1] + 3 for b in boxes):
            segs.append([p])                      # 글상자를 사이에 두고 끊는다
        else:
            segs[-1].append(p)
    out_rects = [_union(sg) for sg in segs]
    # 텍스트: 조각을 y순으로 잇고, 조각 사이에 있던 요소를 표식으로 남긴다 — split_fig_body가
    # 그림 경계에서 나누며 부제 "(가)"·그림 속 글자를 걸러 준 조각을 그대로 쓴다
    def top(bb):
        return bb[0][1] if isinstance(bb[0], (list, tuple)) else bb[1]
    def bot(bb):
        return max(r[3] for r in bb) if isinstance(bb[0], (list, tuple)) else bb[3]
    its = sorted(items, key=lambda it: top(it[0]))
    text = its[0][1]
    for (pb, _), (nb, t) in zip(its, its[1:]):
        y0, y1 = bot(pb) - 3, top(nb) + 3
        between = lambda rs: any(r[1] >= y0 and r[3] <= y1 for r in rs)
        # 사이 요소를 좌표 토큰으로 남긴다 — link_markers가 JSON 순서 번호 (그림2)로 바꾼다
        tok = lambda c, rs: "".join(f"({c}@{r[0]:.1f},{r[1]:.1f})"
                                    for r in sorted(rs, key=lambda r: (r[1], r[0]))
                                    if r[1] >= y0 and r[3] <= y1)
        mark = (tok("글상자", boxes) if between(boxes) else tok("표", tabs) if between(tabs)
                else tok("그림", figs) if between(figs) else "")
        text = "\n".join(x for x in (text, mark, t) if x)
    return [(out_rects if len(out_rects) > 1 else out_rects[0], text.strip())]


def stem_rects(page, reg, items, blocks, choice_marks, caps=()):
    """발문 테두리를 실제 글자 줄로 다시 짓는다 — 사각형 여러 개(Type_value 목록).

    사각형 하나로 두면 (1) 그림 옆으로 흐르는 발문이 그림을 덮고 (2) 발문 나누기가 실패한
    문항에서 그림 아래 문장이 어느 테두리에도 안 든다(실측 2019수능 q12 등 8문항).
    다른 요소(그림·표·글상자·선택지) 안에 든 줄을 빼고 남은 줄을, 시작 y가 가장 가까운
    앞쪽 발문 조각에 배정한다. 그림 옆 줄과 전폭 줄은 다른 사각형으로 나눈다.
    """
    if not items:
        return items
    ctop = min((b[1] for b in choice_marks), default=reg[3] + 1)

    def covered(bb):
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        return any(b[0] - 2 <= cx <= b[2] + 2 and b[1] - 2 <= cy <= b[3] + 2 for b in blocks)

    CAPROW = re.compile(r'(?:\s*\(\s*[가-힣0-9]{1,2}\s*\)\s*)+')   # "(가) (나)" 부제 줄

    def _caps_placed(r):
        # 부제만 있는 줄이고, 그 부제가 전부 그림 테두리에 들어가는 경우에만 발문에서 뺀다 —
        # 그림에 못 들어간 부제까지 빼면 어느 테두리에도 속하지 않는다(실측 202303 q18 등)
        if not (r[3].strip() and CAPROW.fullmatch(r[3])):
            return False
        n = len(re.findall(r'\(\s*[가-힣0-9]{1,2}\s*\)', r[3]))
        inside = [c for c in caps if r[4][1] - 3 <= c[1] and c[3] <= r[4][3] + 3]
        return len(inside) >= n
    rws = [r[4] for r in L.rows(page, [reg[0], reg[2]])
           if r[0] == 0 and reg[1] - 2 <= r[2] < ctop - 1 and r[4][3] <= reg[3] + 2
           and not covered(r[4]) and not _caps_placed(r)]          # 수식만 있는 줄(첨자·분수 위아래)도 포함 — 평문은 비어 있다
    if not rws:
        return items
    starts = sorted((bb[1], k) for k, (bb, _) in enumerate(items))
    groups = {k: [] for k in range(len(items))}
    for rb in rws:
        owner = starts[0][1]
        for y, k in starts:
            if y <= rb[1] + 2:
                owner = k
        groups[owner].append(rb)

    def side(rb):                      # 이 줄 옆에 그림이 있으면 그 그림, 없으면 None
        for b in blocks:
            if b[1] - 2 <= (rb[1] + rb[3]) / 2 <= b[3] + 2 and rb[2] <= b[0] + 3:
                return tuple(b)
        return None

    out = []
    for k, (bb, t) in enumerate(items):
        g = sorted(groups[k], key=lambda b: b[1])
        if not g:
            out.append((bb, t))
            continue
        rects, cur, key = [], [g[0]], side(g[0])
        for rb in g[1:]:
            kk = side(rb)
            if kk == key and rb[1] - cur[-1][3] <= 14:
                cur.append(rb)
            else:
                rects.append(_union(cur)); cur, key = [rb], kk
        rects.append(_union(cur))
        # 한 문단이 줄 모양(그림 옆/아래) 때문에 쪼개진 것이면 다시 합친다(실측 2019수능 q14:
        # 그림 옆 발문이 사각형 3개로 나뉨). 합친 사각형이 다른 요소를 덮으면 나눈 채로 둔다.
        merged = [rects[0]]
        for rc in rects[1:]:
            u = _union([merged[-1], rc])
            if rc[1] - merged[-1][3] <= 14 and not any(_hits(u, b) for b in blocks):
                merged[-1] = u
            else:
                merged.append(rc)
        out.append((merged if len(merged) > 1 else merged[0], t))
    return out


def _hits(a, b, tol=2):
    """두 사각형이 (tol 여유를 넘어) 실제로 겹치는가."""
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol

#!/usr/bin/env python3
"""PDF 레이아웃 파서 — 컬럼 분할 → 행 복원 → 문항 앵커 → 문항 영역.

핵심 순서가 중요하다. baseline(y)으로 먼저 묶으면 다단 조판에서 다른 컬럼의 같은 높이 줄이
한 행으로 섞인다(202605 해설지에서 확인). 그래서 **컬럼을 먼저 나누고 컬럼 안에서 행을 복원**한다.

또한 일부 PDF는 span 순서가 시각 순서와 달라 `get_text()` 기본 정렬로는 `14. [출제의도] …` 가
`'출제의도⏎…⏎14. [⏎] ⏎하기'` 로 깨진다(202605). 그래서 span을 직접 (y, x)로 재정렬한다.
"""
import re

from .. import pdfpage
from ..pdfpage import Rect

from .. import profiles as PROF


def _P():
    if not PROF.ACTIVE:
        raise RuntimeError("profiles.use(...)를 먼저 호출해야 한다")
    return PROF.ACTIVE

PUA = lambda c: 0xE000 <= ord(c) <= 0xF8FF          # noqa: E731  수식 글리프(사설영역)
BASELINE_TOL = 3.0                                   # 같은 행으로 볼 y 허용오차(pt)
GUTTER = 12.0                                        # 컬럼 우측 여유(pt)
FOOTER_BAND = 0.88                                   # 이 아래는 꼬리말 후보 구간
_FOOTER = re.compile(r'^[\d\s]+$')                   # 페이지번호 상자 "2 / 20"
# 각 섹션 마지막 면 아래에 붙는 안내문. 문항이 아니므로 데이터셋에서 뺀다.
#   "* 확인 사항  ◦답안지의 해당란에 …  ◦이어서, 「선택과목(확률과 통계)」 문제가 …"
# 회분당 4곳(공통·선택 3과목 끝)에서 마지막 문항 영역에 붙는다. y가 꼬리말 밴드보다 위라
# 꼬리말 규칙으로는 걸러지지 않는다.
# 행 시작 매칭으로는 '◦답안지의 …' 처럼 기호가 앞에 붙은 줄을 놓친다 → 부분 검색.
# 이 문구들은 문항 본문에 나올 일이 없으므로 오탐 위험이 없다.
_CONFIRM = re.compile(r'확\s*인\s*사\s*항|답안지의\s*해당란|자신이\s*선택한\s*과목|선택과목[)）」｣]?\s*문제가')
CONFIRM_MIN = 0.6                                    # 페이지 아래쪽에서만 인정

ANCHOR_PROBLEM = re.compile(r'\s*(\d{1,2})[.．]')             # 문제지: "5."
DECIMAL = re.compile(r'\s*\d{1,2}[.．]\d')                     # 「18.5」 — 표·선택지 소수와 숫자로 시작하는 발문 「12.25℃」가 같은 꼴
ANCHOR_SOL_A = re.compile(r'\s*(\d{1,2})[.．]\s*\[출제의도\]')  # 해설지 A형(교육청)
ANCHOR_SOL_B = re.compile(r'\s*(\d{1,2})[.．]\s*출제의도\s*[:：]')  # 해설지 B형(평가원)


def plain(s):
    """수식 PUA 글리프를 뺀 평문. 한글·숫자·선택지 기호는 그대로 남는다."""
    return ''.join(c for c in s if not PUA(c))


def spans(page):
    """(y, x, 평문, bbox) 목록.

    수식 글리프(PUA)는 평문에서 빼지만 **좌표는 남긴다**. 빼버리면 수식의 세로 범위가 문항
    영역에서 누락되어 선택지 수식 아래쪽이 잘린다(202203 5번 실측: 285.4 → 277.6).
    """
    out = []
    for blk in pdfpage.text(page, "dict")["blocks"]:
        if blk.get("type"):                     # 이미지 블록
            continue
        for line in blk["lines"]:
            for s in line["spans"]:
                if not s["text"].strip():
                    continue
                out.append((s["bbox"][1], s["bbox"][0], plain(s["text"]), s["bbox"]))
    return out


def _cluster(xs, tol, min_count=2):
    """x 값들을 tol 이내로 묶어 각 묶음의 좌측 경계를 돌려준다."""
    xs = sorted(xs)
    groups = []
    for x in xs:
        if groups and x - groups[-1][-1] <= tol:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [min(g) for g in groups if len(g) >= min_count]


def _block_anchor_xs(doc, pats):
    """블록 단위로 찾은 문항 앵커의 좌측 x. get_text("blocks")는 다단을 이미 잘 분리한다."""
    xs = []
    for page in doc:
        for b in pdfpage.text(page, "blocks"):
            t = plain(b[4])
            if any(p.match(t) for p in pats) and not DECIMAL.match(t):
                xs.append(b[0])
    return xs


def _line_x0s(doc):
    """행 시작 x. 블록 순서가 깨진 PDF(202605)용 폴백."""
    xs = []
    for page in doc:
        for blk in pdfpage.text(page, "dict")["blocks"]:
            if blk.get("type"):
                continue
            for line in blk["lines"]:
                if plain(''.join(sp["text"] for sp in line["spans"])).strip():
                    xs.append(line["bbox"][0])
    return xs


def doc_columns(doc, pats):
    """문서 공통 컬럼 좌측 경계. 판형·단수는 한 문서 안에서 일정하므로 전 페이지를 모아 정한다.

    페이지별로 뽑으면 앵커가 1개뿐인 면에서 1단으로 잡혀 옆 컬럼 텍스트가 섞인다(실측).
    """
    xs = _block_anchor_xs(doc, pats)
    cols = _cluster(xs, tol=25, min_count=max(2, len(xs) // 10)) if len(xs) >= 4 else []
    if len(cols) < 2:                                   # 블록 앵커가 깨진 PDF → 행 시작 x 폴백
        x0 = _line_x0s(doc)
        cols = _cluster(x0, tol=20, min_count=max(3, len(x0) // 12))
    return cols[:3] if len(cols) > 3 else cols


def rows(page, col_bounds=None):
    """컬럼별로 나눈 뒤 컬럼 안에서 baseline 허용오차로 행을 복원.

    반환: [(col_index, x, y, text, bbox)] — 컬럼 → y 순서.
    """
    sp = spans(page)
    if not sp:
        return []
    bounds = list(col_bounds) if col_bounds else [min(x for _, x, _, _ in sp)]
    edges = list(bounds) + [page.rect[2] + 1]

    out = []
    for ci in range(len(bounds)):
        lo, hi = edges[ci], edges[ci + 1]
        out += _lines(ci, [s for s in sp if lo - GUTTER <= s[1] < hi])
    return out


def _lines(ci, sp):
    """span 들을 baseline 허용오차로 묶은 행 [(col_index, x, y, text, bbox)] — y 순서."""
    out, group = [], []
    for s in sorted(sp, key=lambda s: (s[0], s[1])):
        if group and abs(s[0] - group[0][0]) > BASELINE_TOL:
            out.append(_row(ci, group))
            group = []
        group.append(s)
    if group:
        out.append(_row(ci, group))
    return out


def _row(ci, group):
    g = sorted(group, key=lambda s: s[1])
    text = ''.join(s[2] for s in g)
    x1 = min(s[3][0] for s in g); y1 = min(s[3][1] for s in g)
    x2 = max(s[3][2] for s in g); y2 = max(s[3][3] for s in g)
    return (ci, x1, y1, text, (x1, y1, x2, y2))


def solution_format(doc):
    """해설지 포맷 판별. A=교육청 학평 / B=평가원. 판형이 아니라 마커로 판별한다."""
    a = b = 0
    bounds = doc_columns(doc, [ANCHOR_SOL_A, ANCHOR_SOL_B, ANCHOR_PROBLEM])
    for page in doc:
        for _, _, _, t, _ in rows(page, bounds):
            a += bool(ANCHOR_SOL_A.match(t))
            b += bool(ANCHOR_SOL_B.match(t))
    return "A" if a >= b else "B"


def anchors(doc, kind):
    """문항 앵커 목록. kind='문제지' | 'A' | 'B'.

    반환: [{'page','col','num','x','y','bbox'}] — 페이지 → 컬럼 → y 순서(= 읽기순서).
    """
    pat = {"문제지": ANCHOR_PROBLEM, "A": ANCHOR_SOL_A, "B": ANCHOR_SOL_B}[kind]
    bounds = doc_columns(doc, [pat])

    # 2-pass: 1차 컬럼으로 행을 복원해 앵커 x를 모으고, 그 x로 컬럼을 다시 확정한다.
    # 1차 추정이 3단을 2단으로 합치면 한 컬럼에 두 문항이 겹쳐 하나가 묻힌다(202605 해설지).
    for _ in range(2):
        axs = [r[1] for page in doc for r in rows(page, bounds) if pat.match(r[3]) and not DECIMAL.match(r[3])]
        better = _cluster(axs, tol=25, min_count=max(2, len(axs) // 12)) if len(axs) >= 4 else []
        if len(better) <= len(bounds):
            break
        bounds = better[:3]

    found = []
    for pno, page in enumerate(doc):
        for ci, x, y, text, bbox in rows(page, bounds):
            m = pat.match(text)
            if not m:
                continue
            num = int(m.group(1))
            if not 1 <= num <= _P().num_max:
                continue
            if kind == "문제지" and x - bounds[ci] > 10:   # 번호는 단 왼쪽 끝에 맞춰 찍는다 — 들여 쓴 「1.」은 글 속 항목(해설지는 「[출제의도]」가 가른다)
                continue
            if DECIMAL.match(text) and num != (found[-1]["num"] + 1 if found else 1):
                continue                        # 소수 꼴은 앞 문항 다음 번호일 때만 문항 번호다
            found.append({"page": pno + 1, "col": ci, "num": num,
                          "x": x, "y": y, "bbox": bbox, "_bounds": bounds,
                          "col_right": (bounds[ci + 1] - GUTTER) if ci + 1 < len(bounds)
                                       else page.rect[2] - GUTTER})
    return found


def regions(doc, kind):
    """앵커 → 문항 영역.

    상한은 다음 앵커(또는 꼬리말) 직전이지만, 실제 영역은 **그 안의 마지막 내용 하단**으로
    조인다. 상한까지 그대로 쓰면 문항 사이 빈 공간이 크게 붙고 crop 여유(PAD) 때문에 다음
    문항 첫 줄이 걸린다(실측). 그림·표도 내용으로 세어 하단에 포함한다.
    """
    anc = anchors(doc, kind)
    out = []
    for i, a in enumerate(anc):
        nxt = next((b for b in anc[i + 1:] if b["page"] == a["page"] and b["col"] == a["col"]), None)
        page = doc[a["page"] - 1]
        cap = content_bottom(page, a["_bounds"], a["col"])
        limit = min(nxt["y"] - 1, cap) if nxt else cap
        left, right = a["x"], a["col_right"]

        bottoms = [r[4][3] for r in rows(page, a["_bounds"])
                   if r[0] == a["col"] and a["y"] - 1 <= r[2] < limit and r[4][3] <= limit + 1]
        bottoms += [rc[3] for rc in drawn_figure_rects(page)
                    if left - GUTTER <= rc[0] < right + GUTTER and a["y"] - 1 <= rc[1] < limit]
        bottom = min(max(bottoms), limit) if bottoms else limit
        out.append({**a, "region": (left, a["y"], right, bottom), "limit": limit})
    return _apply_set_passages(doc, out)


SET_HEAD = re.compile(r'^\s*\[\s*(\d{1,2})\s*[~∼～\-]\s*(\d{1,2})\s*\]')


def _apply_set_passages(doc, regs):
    """세트문항 공통지문("[5~6] 다음은 …")을 앞 문항에서 떼어 passage_region으로 기록한다.

    공통지문은 첫 문항 앵커 **위**에 있어 그대로 두면 앞 문항 영역 끝에 붙는다
    (실측 202403: [5~6] 지문 그림이 4번에 귀속, 5번엔 지문 없음). 지문 머리에서
    앞 문항을 끊고, 지문 영역은 세트 첫 문항의 passage_region에 둔다(build가 별도 파일로).
    세트 문항 전부에 set_passage를 남긴다. 같은 페이지·컬럼에 있을 때만 적용.
    """
    for i, a in enumerate(regs):
        page = doc[a["page"] - 1]
        for ci, x, y, t, bb in rows(page, a["_bounds"]):
            m = SET_HEAD.match(t)
            if not m or ci != a["col"] or not (a["y"] < y <= a["region"][3] + 1):
                continue
            first, last = int(m.group(1)), int(m.group(2))
            nxt = next((b for b in regs[i + 1:] if b["num"] == first), None)
            if not nxt or nxt["page"] != a["page"] or nxt["col"] != a["col"]:
                continue
            x0, y0, x1, _ = a["region"]
            a["region"] = (x0, y0, x1, y - 2)
            a["limit"] = y - 2
            # 지문은 문항에 섞지 않고 별도 영역으로 — build가 세트 지문 파일로 따로 낸다
            nx0, _, nx1, _ = nxt["region"]
            nxt["passage_region"] = (nx0, y - 1, nx1, nxt["y"] - 2)
            for b in regs:
                if first <= b["num"] <= last:
                    b["set_passage"] = f"{first}-{last}"
    return regs


CROP_PAD = 28.35            # crop 여유 1cm — PyMuPDF의 글자 bbox가 실제 잉크보다 좁아 수식이 잘린다
HEADER_IMG_MAX_Y = 150      # 이 위에 있는 작은 이미지는 시험지 제목 띠(머리말)
HEADER_IMG_MAX_H = 40


def page_frame(page, anchor_top):
    """페이지 괘선 위치. (머리말 구분선 y, 컬럼 구분선 x 목록)

    crop을 넓히면 이 선들이 들어와 검수 그림이 지저분해진다. 선은 길이로 판별한다.
    """
    W, H = page.rect[2], page.rect[3]
    head, verts = 0.0, []
    for g in pdfpage.drawings(page):
        x0, y0, x1, y1 = g["rect"]
        if abs(y1 - y0) < 1.5 and (x1 - x0) > W * 0.5 and y1 < anchor_top:
            head = max(head, y1)                     # 머리말 아래 구분선
        elif abs(x1 - x0) < 1.5 and (y1 - y0) > H * 0.5:
            verts.append(x0)                         # 컬럼 구분선
    return head, sorted(verts)


def crop_rect(doc, regs, i, pad=CROP_PAD):
    """검수용 crop 영역. 문항 영역을 pad만큼 넓히되 이웃을 먹지 않게 자른다.

    가로는 컬럼 거터의 절반까지만, 세로는 같은 컬럼의 앞 문항 하단과 다음 앵커(=limit) 사이까지.
    저장되는 박스 좌표(Type_value)는 이 값과 무관하다 — crop은 검수 이미지용이다.
    """
    r = regs[i]
    page = doc[r["page"] - 1]
    bounds = r["_bounds"]
    ci = r["col"]
    # 컬럼 사이 거터는 12pt(0.42cm)뿐이라 그쪽으로 1cm를 낼 수 없다(실측).
    # 페이지 여백 쪽으로는 pad 전부, 옆 컬럼이 있는 쪽은 거터 절반까지만 넓힌다.
    inner_left = ci > 0
    inner_right = ci + 1 < len(bounds)
    left_edge = (bounds[ci] - GUTTER / 2) if inner_left else max(bounds[ci] - pad, 0.0)
    right_edge = (bounds[ci + 1] - GUTTER / 2) if inner_right else page.rect[2]

    head, verts = page_frame(page, r["y"])
    for v in verts:                                   # 컬럼 구분선 안쪽까지만
        if v <= r["region"][0]:
            left_edge = max(left_edge, v + 2)
        elif v >= r["region"][2]:
            right_edge = min(right_edge, v - 2)

    prev = [x for x in regs[:i] if x["page"] == r["page"] and x["col"] == ci]
    top_limit = max(prev[-1]["region"][3] if prev else 0.0, head + 2)
    if r.get("passage_region"):           # 세트 첫 문항 위는 공통지문 — crop이 지문을 먹지 않게
        top_limit = max(top_limit, r["passage_region"][3])
    bottom_limit = r.get("limit", page.rect[3])

    x0, y0, x1, y1 = r["region"]
    return (max(x0 - pad, left_edge, 0.0),
            max(y0 - pad, top_limit),
            min(x1 + pad, right_edge, page.rect[2]),
            min(y1 + pad, bottom_limit, page.rect[3]))


def drawn_figure_rects(page):
    """문항 그림 후보. 머리말 제목 이미지는 뺀다(평가원 회분은 제목 띠가 이미지라 페이지마다 잡힘)."""
    out = []
    W, H = page.rect[2], page.rect[3]
    for rc in pdfpage.picture_rects(page):
        if rc[1] < HEADER_IMG_MAX_Y and (rc[3] - rc[1]) < HEADER_IMG_MAX_H:
            continue
        # 이미지가 페이지 경계 밖까지 걸치는 rect를 그대로 주는 경우가 있다(실측 2025수능 q15:
        # x2=734 > 페이지폭 595). 페이지로 클립한다.
        clipped = (max(rc[0], 0), max(rc[1], 0), min(rc[2], W), min(rc[3], H))
        if clipped[2] - clipped[0] > 4 and clipped[3] - clipped[1] > 4:
            out.append(Rect(clipped))
    return out


def content_bottom(page, bounds, col=None):
    """본문 하단 한계. 꼬리말(페이지번호 상자 "2 / 20", 저작권 문구) 위에서 끊는다.

    이걸 안 하면 각 컬럼 마지막 문항 영역에 "2 20" 같은 꼬리말이 들어간다(실측).
    col을 주면 그 컬럼의 행만 본다 — 확인사항 박스가 한쪽 컬럼에만 있을 때
    (과탐 실측: 2단의 확인사항이 1단 마지막 문항을 자르던 문제) 반대 컬럼이 잘리지 않게.
    """
    H = page.rect[3]
    rs = [r for r in rows(page, bounds) if col is None or r[0] == col]
    ys = [r[2] for r in rs
          if r[2] > H * FOOTER_BAND and (_FOOTER.match(r[3].strip()) or '저작권' in r[3])]
    ys += [r[2] for r in rs if r[2] > H * CONFIRM_MIN and _CONFIRM.search(r[3])]
    return (min(ys) - 2) if ys else H * 0.95


def _col_bottom(page, a):
    """컬럼 안에서 앵커보다 아래에 있는 마지막 행의 하단. 꼬리말 위에서 끊는다."""
    cap = content_bottom(page, a["_bounds"], a["col"])
    ys = [r[4][3] for r in rows(page, a["_bounds"])
          if r[0] == a["col"] and r[2] >= a["y"] and r[4][3] <= cap]
    return max(ys) if ys else cap



# ── 과목 배정(머리말 이름표 — Math 프로파일 전용) ──────────────────────────────
# 단일 과목 문서 교과(과탐 등)는 Profile.assign 기본 구현을 쓰므로 여기로 오지 않는다.
# 문항번호로는 공통(1~22)과 선택(23~30)만 갈린다. 23~30은 세 과목이 같은 번호를 쓰고 배치 순서도
# 회분마다 다르므로, 선택 구획마다 그 구획 쪽들의 머리말 이름표로 과목을 정한다.
# 머리말 이름표 꼴: "(확률과 통계)" / "수학 영역(기하)" / 괄호 없이 "확률과 통계" 한 줄.
_PAREN_SUBJ = re.compile(r'[(（]\s*(확률과\s?통계|미적분|기하)\s*[)）]')
_BARE_SUBJ = re.compile(r'\s*(확률과\s?통계|미적분|기하)\s*')

HEADER_BAND = 0.15      # 페이지 상단 15% = 머리말 띠


def header_subjects(page):
    """머리말 띠의 선택과목 이름표 집합.

    머리말은 쪽 가운데 걸쳐 단 경계에 놓이고 낱말마다 span 이 갈리기도 해서("(확률과" "통계)"),
    단을 나누지 않고 쪽 전체에서 같은 높이 행으로 묶는다. 굵은 글씨를 같은 글 두 번 찍기로
    흉내 낸 머리말("((기하기하))")은 같은 글·같은 자리 span 을 하나만 둔다.
    """
    head_y = page.rect[3] * HEADER_BAND
    sp = {(s[2], tuple(s[3])): s for s in spans(page) if s[0] < head_y}
    out = set()
    for *_, t, _ in _lines(0, sp.values()):
        m = _PAREN_SUBJ.search(t) or _BARE_SUBJ.fullmatch(t)
        if m:
            out.add(m.group(1).replace(' ', ''))
    return out


def assign_electives(doc, anchors_):
    """앵커에 과목 배정. 1~22번은 공통, 23번으로 되돌아가는 곳마다 선택 구획이 새로 시작한다.

    구획 과목은 그 구획 문항이 놓인 쪽들의 머리말 이름표로 정한다. 이름표가 없거나 둘 이상이거나,
    구획 수·과목 수가 선택과목 수와 어긋나면 배정을 추측하지 않고 멈춘다.
    """
    sections, prev_num = [], None
    for a in anchors_:
        if a["num"] > 22:
            if a["num"] == 23 and prev_num != 23:
                sections.append([])
            if not sections:
                raise ValueError(f"23번 앞에 선택 문항 {a['num']}번 (쪽 {a['page']})")
            sections[-1].append(a)
        prev_num = a["num"]
    subj = []
    for sec in sections:
        pages = sorted({a["page"] for a in sec})
        labels = set().union(*(header_subjects(doc[p - 1]) for p in pages))
        if len(labels) != 1:
            raise ValueError(f"선택 구획(쪽 {pages[0]}~{pages[-1]}) 머리말 이름표 {sorted(labels)}")
        subj.append(labels.pop())
    want = set(_P().electives) - {"공통"}
    if len(subj) != len(want) or set(subj) != want:
        raise ValueError(f"선택 구획 과목 {subj} — 선택과목 {sorted(want)} 과 어긋남")
    of = {id(a): s for sec, s in zip(sections, subj) for a in sec}
    return [{**a, "elective": of.get(id(a), "공통")} for a in anchors_]


def assign(doc, anchors_, elective=None):
    """앵커에 elective 배정. 한 문서 여러 과목이면 머리말 라벨로, 아니면 문서 = 단일 과목."""
    if _P().label_electives:
        return assign_electives(doc, anchors_)
    return [{**a, "elective": elective} for a in anchors_]


def notices(doc, elective=None):
    """섹션 끝 안내문(`* 확인 사항 …`) 블록. 문항이 아니지만 한점도 BRF에 점역돼 있어 산출에 남긴다.

    반환 [{'page','col','bbox','lines','elective'}].
    소속 과목은 **위치 기준**이다: 공통 문항 뒤에 오는 것은 공통. 내용이 다음 과목을 안내해도
    점역 순서상 그 섹션에 속한다. elective는 단일 과목 문서용 힌트.
    """
    bounds = doc_columns(doc, [ANCHOR_PROBLEM])
    regs = assign(doc, regions(doc, "문제지"), elective)
    seq = []                      # 섹션 순서(공통 → 선택 3과목)
    for r in regs:
        if not seq or seq[-1] != r["elective"]:
            seq.append(r["elective"])
    out = []
    for pno, page in enumerate(doc):
        rws = rows(page, bounds)
        H = page.rect[3]
        marks = [r for r in rws if r[2] > H * CONFIRM_MIN and _CONFIRM.search(r[3])]
        if not marks:
            continue
        first = min(marks, key=lambda r: r[2])
        col = first[0]
        grp = [r for r in rws if r[0] == col and r[2] >= first[2] - 1
               and not _FOOTER.match(r[3].strip()) and '저작권' not in r[3]]
        if not grp:
            continue
        bbox = (min(r[4][0] for r in grp), min(r[4][1] for r in grp),
                max(r[4][2] for r in grp), max(r[4][3] for r in grp))
        prev = [r for r in regs if (r["page"], r["col"]) <= (pno + 1, col)]
        elective = prev[-1]["elective"] if prev else None
        # 안내문이 예고하는 다음 과목. 원본 PDF의 편집 순서와 어긋나는 회분이 있다(202505 실측).
        nx = _P().next_subj_re
        m = nx.search(' '.join(r[3] for r in grp)) if nx else None
        declared = m.group(1).replace(' ', '') if m else None
        i = seq.index(elective) if elective in seq else -1
        actual = seq[i + 1] if 0 <= i < len(seq) - 1 else None
        out.append({"page": pno + 1, "col": col, "bbox": bbox,
                    "lines": [r[3].strip() for r in grp],
                    "rows": [(r[3].strip(), r[4]) for r in grp],
                    "elective": elective,
                    "next_declared": declared, "next_actual": actual,
                    "next_mismatch": bool(declared and actual and declared != actual)})
    return out


def continuation_segments(doc, regs, i):
    """앵커와 다음 앵커 사이가 컬럼·페이지를 넘는 경우의 이어지는 구간들.

    해설지는 한 문항의 풀이가 컬럼 끝에서 끊겨 다음 컬럼(또는 다음 페이지 첫 컬럼) 위에서
    이어진다(실측 202403: q29 확통 p3 col2 → p4 col0, q23 미적 p4 col0 → col1).
    반환 [{'page','col','bbox'}] — 읽기순서.
    """
    r = regs[i]
    nxt = regs[i + 1] if i + 1 < len(regs) else None
    if not nxt or (nxt["page"], nxt["col"]) == (r["page"], r["col"]):
        return []
    bounds = r["_bounds"]
    ncols = len(bounds)
    segs = []
    p, c = r["page"], r["col"]
    while True:
        c += 1
        if c >= ncols:
            c, p = 0, p + 1
        if p > doc.page_count:
            break
        last = (p, c) == (nxt["page"], nxt["col"])
        page = doc[p - 1]
        cap = content_bottom(page, bounds)
        stop = min(nxt["y"] - 1, cap) if last else cap
        rws = [x for x in rows(page, bounds) if x[0] == c and x[2] < stop]
        if rws:
            top = min(x[4][1] for x in rws)
            bot = min(max(x[4][3] for x in rws), stop)
            left = bounds[c]
            right = (bounds[c + 1] - GUTTER) if c + 1 < ncols else page.rect[2] - GUTTER
            if bot - top > 4:
                segs.append({"page": p, "col": c, "bbox": (left, top, right, bot)})
        if last:
            break
    return segs

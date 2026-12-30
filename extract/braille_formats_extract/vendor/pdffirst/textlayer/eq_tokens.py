"""PDF 글자층 읽기 — 수식 글꼴 상수·대응표, 쪽의 줄·선 그림, 요소 영역의 글자·수식 토큰."""
import collections
import json
import re
from pathlib import Path

from .. import pdfpage

from .. import profiles as PROF


EQ_FONTS = ("HyhwpEQ", "HancomEQN")
MAP_PATH = Path(__file__).with_name("eqmap.json")
EQMAP = json.loads(MAP_PATH.read_text()) if MAP_PATH.exists() else {}
EQMAP.update({"\ue04b": "\\{", "\ue04c": "\\}",          # 수식 글꼴 중괄호 「{a_n}」
              "\ue049": "[", "\ue04a": "]",                  # 대괄호 「[0, 2π]」 — 대응표는 물리 말뭉치로 만들어 빠져 있었다
              "\ue042": "%",                                  # 「95%」
              "′": "'",
              "∏": "\\Pi",                                    # 중복순열 「₃Π₂」 — PDF 는 곱 기호 U+220F 로 찍는다(고교 수학에 곱 기호는 없다)                                         # 수식에 든 본문 글꼴 프라임 (sub_marks) — OCR 다수 표기
              # 늘어나는 괄호 조각: 세로 막대(E101 왼쪽·E105 오른쪽)와 모서리(E100·E103 왼쪽 위·아래, E102·E104 오른쪽).
              # 막대만이면 절댓값 「|」, 같은 x 에 모서리가 있으면 대괄호 — decode 가 정한다 (STRETCH)
              "\ue100": "", "\ue101": "|", "\ue103": "", "\ue102": "", "\ue105": "|", "\ue104": ""})
STRETCH = {"\ue101": ("\ue100\ue103", "\\left["), "\ue105": ("\ue102\ue104", "\\right]")}
OPS = {"\ue067": "\\sum", "\ue05b": "\\int"}
BRACE = {"\ue078", "\ue079", "\ue07a", "\ue07b"}             # 연립식 큰 중괄호 조각 (위·가운데·아래·이음)             # 큰 연산자 글리프 — geo 가 끝값과 함께 조립
PIECES = BRACE | set("\ue07c\ue07d\ue07e\ue07f\ue080\ue081") | set(STRETCH) | set("".join(v[0] for v in STRETCH.values()))   # 늘인 괄호 조각 (중괄호·소괄호·대괄호)
FUNCS = {"lim", "log", "ln", "sin", "cos", "tan", "sec", "csc", "cot", "exp"}   # 수식 글꼴의 똑바른 ASCII 낱말 = 함수 이름 (max·min 은 물리 첨자 「I_max」라 뺀다)
EQ = "\uE7FF"          # 정렬용 자리표시 — 수식 구간 하나
BAND_REACH = 14.0     # 분자·분모·첨자가 제 줄 가운데에서 비켜 앉는 최대 거리
ANCHOR_REACH = 10.5   # 수식 개체 가운데와 앞뒤 본문 글자 줄 가운데의 거리 — 이 안이면 같은 줄 (줄 간격은 17pt 안팎)
HANGUL_GAP = 0.13     # 한글 낱말 사이(빈칸 글리프 없이 벌린 자리), 글자 크기 비례 — 낱말 안 글자 사이는 0.08 이하, 띄운 자리는 0.19 이상
HANGUL_EQ_GAP = 0.21  # 한글 뒤 수식, 글자 크기 비례 — 붙여 쓴 「제1사분면」은 0.18 이하, 띄운 「위치가 x=6d」는 0.26 이상
WORD_GAP = 0.6        # 한 줄 낱말 사이 간격 상한, 글자 크기 비례 — 빈칸은 글자 반 폭, 표·선택지의 열 사이는 0.7 이상
GAP_SPACE = 3.0       # 빈칸 문자 없이 이만큼 넘게 벌어진 자리는 띄어 쓴 것 (수식 개체 여백·글자 사이는 이하)
SOFT = "\x01"          # PDF 만으로는 띄어쓰기를 정할 수 없는 자리 (시각 간격·수식 앞·줄 이음)
# 줄 끝에 빈칸 문자가 없고 다음 줄이 조사·어미로 시작하면 낱말 중간에서 줄이 바뀐 것 (「준위/의」「구성/한다」)
PARTICLE_END = set("을를은는이가의에와과도로서")
JOIN_HEAD = re.compile(r"(?:의|을|를|은|는|이|가|에|와|과|로|도|으로|에서|에게|까지|부터|보다|이다|이고|이며|한다|했다|"
                       r"하는|하여|하고|하며|된다|되는|되어|된|한)(?![가-힣])")


def is_eq(font):
    return any(f in font for f in EQ_FONTS)


def inside(c, rects, pad=2.0):
    x, y = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
    return any(r[0] - pad <= x <= r[2] + pad and r[1] - pad <= y <= r[3] + pad for r in rects)


def _char_cy(c):
    """글자 (c, font, size, bbox) 의 세로 가운데."""
    return (c[3][1] + c[3][3]) / 2


LABEL = "[가나다라마바사아자차카타파하]"     # 표지·빈칸 글자 「(가)」 — 원문 관례는 ㄱ~ㅎ 에 ㅏ 를 붙인 한 글자 (「(표)」 표식은 아니다)


def page_lines(page, stacks=False):
    """쪽의 줄 목록 — 줄마다 글자 [(c, font, size, bbox)] (x 순). stacks: 세로로 쌓인 짧은 줄도 둔다(표 칸)."""
    out = []
    for b in pdfpage.text(page, "rawdict")["blocks"]:
        for l in b.get("lines", []):
            if abs(l.get("dir", (1, 0))[1]) > 0.1:
                continue                        # 세로 글(쪽 가장자리 과목 탭 「물리학Ⅱ」)은 본문이 아니다
            ch = [(c["c"], s["font"], s["size"], c["bbox"]) for s in l["spans"] for c in s["chars"]]
            if ch:
                out.append(ch)
    # 굵은 글씨를 같은 글자 두 번 찍기로 흉내 낸 곳(확인 사항 안내 등) — 같은 글자가 같은 자리에 겹치면 하나만 둔다
    seen, dedup = collections.defaultdict(list), []
    for ln in out:
        kept = []
        for c in ln:
            if c[0].strip() and any(abs(c[3][0] - b[0]) < 0.1 and abs(c[3][1] - b[1]) < 0.1 for b in seen[c[0]]):
                continue
            seen[c[0]].append(c[3])
            kept.append(c)
        if kept:
            dedup.append(kept)
    out = dedup
    # 한두 글자 줄이 같은 x 에 세로로 셋 이상 쌓인 것 — 세로 글(쪽 가장자리 과목 탭 「물/리/학/II」). 본문 줄에 섞이지 않게 뺀다
    # 연립식 큰 중괄호 조각은 빼고 본다 — 같은 x 에 세로로 쌓인다 (수식 글꼴 전체를 빼면 선택지 표의 「+x/−y」 열이 살아나 섞인다)
    # 수학은 수식 글꼴 줄을 모두 뺀다 — 분수의 분자·분모 줄(「1」「10」)도 같은 x 에 쌓인다. 과학은 중괄호 조각만
    # (과학 선택지 표의 「+x/−y」 열은 지금껏 이 규칙에 지워진 꼴을 전제로 칸을 나눈다)
    keep_eq = math_text_on()
    # 원문자 번호·분수선·근호가 든 줄은 세로 글이 아니다(선택지 「① 분수」, 분수의 분자·분모가 번호와 같은 x 에 쌓인다)
    short = [] if stacks else [ln for ln in out if len([c for c in ln if c[0].strip()]) <= 2
                                and not any(c[0] in BRACE or c[0] in (BAR, RAD) or CIRCLED.match(c[0])
                                            or (keep_eq and is_eq(c[1])) for c in ln)]
    # 분수선 바로 위아래의 수식 글자 줄은 분자·분모다
    bars = [c for ln in out for c in ln if c[0] == BAR and is_eq(c[1])]
    short = [ln for ln in short if not (is_eq(ln[0][1]) and any(
        b[3][0] - 2 < ln[0][3][0] < b[3][2] and max(b[3][1] - ln[0][3][3], ln[0][3][1] - b[3][3]) < 0.5 * ln[0][2] for b in bars))]
    # 낱말마다 줄이 따로 나뉜 본문에서는 한두 글자 낱말도 같은 x 에 쌓인다 — 같은 높이 글자와 낱말 사이만큼 가까운 본문 낱말은 세로 글이 아니다
    def beside(m):
        ch = [c for c in m if c[0].strip()]
        if not ch or is_eq(ch[0][1]):
            return False
        x0, x1, cy = ch[0][3][0], ch[-1][3][2], (ch[0][3][1] + ch[0][3][3]) / 2
        return any(0 <= max(c[3][0] - x1, x0 - c[3][2]) < WORD_GAP * ch[0][2] for ln in out if ln is not m
                   for c in ln if c[0].strip() and c[3][1] < cy < c[3][3])
    fr = {char_key(c) for _, cs in (page_fracs(page) if short else []) for c in cs}
    short = [ln for ln in short if not any(char_key(c) in fr for c in ln)]      # 그은 선 분수의 분자·분모
    drop = set()
    for ln in short:
        x0, y0 = ln[0][3][0], ln[0][3][1]
        col = [m for m in short if abs(m[0][3][0] - x0) < 4 and abs(m[0][3][1] - y0) < 60]
        if len(col) >= 3:
            drop.update(id(m) for m in col if not beside(m))
    return [ln for ln in out if id(ln) not in drop]


def page_fracs(page):
    """쪽의 그은 선 분수 (ruled_fracs, 쪽마다 한 번만 찾는다)."""
    cache = page.parent.__dict__.setdefault("_fracs", {})
    if page.number not in cache:
        cache[page.number] = ruled_fracs(page, page_lines(page, stacks=True))
    return cache[page.number]


def ruled_fracs(page, lines):
    """본문 글꼴 분수 — 가로줄이 글리프가 아니라 그은 선인 것 → [((y, x0, x1), [분자·분모 글자])].
    선 바로 위와 아래에 글자 줄이 하나씩 있고, 두 줄 모두 선 폭 안에서 끝나며 가운데가 선 가운데에 맞아야 분수다. 밑줄은 그 줄이나 아랫줄
    글이 선 밖으로 이어지고, 표·상자의 선은 끝에 세로선이 닿는다."""
    segs = line_segments(page)
    ver = [(x0, min(y0, y1), max(y0, y1)) for x0, y0, x1, y1 in segs if abs(x0 - x1) < 0.5 and abs(y0 - y1) > 2]
    rules = {}                                  # 겹쳐 그은 선은 하나로
    for x0, y0, x1, y1 in segs:
        if abs(y1 - y0) < 0.5 and abs(x1 - x0) > 5:
            rules.setdefault((round(y0), round(min(x0, x1)), round(max(x0, x1))), (y0, min(x0, x1), max(x0, x1)))
    chars = [c for ln in lines for c in ln if c[0].strip()] if rules else []
    out = []
    for y, a, b in rules.values():
        if any(min(abs(x - a), abs(x - b)) < 1.5 and t - 1 <= y <= u + 1 for x, t, u in ver):
            continue
        near = [c for c in chars if c[3][3] > y - 30 and c[3][1] < y + 30 and c[3][2] > a - 30 and c[3][0] < b + 30]
        parts = []
        for up in (True, False):
            gap = lambda c: y - c[3][3] if up else c[3][1] - y      # 선에서 글자 상자까지
            inx = lambda c: a - 1 <= (c[3][0] + c[3][2]) / 2 <= b + 1
            head = [c for c in near if -4 < gap(c) < 6 and (_char_cy(c) < y) == up and inx(c)]
            if not any(gap(c) < 4 for c in head):        # 밑줄과 아랫줄 사이는 4pt 넘게 뜬다 — 분모는 첨자라도 선에 붙는다
                break
            m = sorted(_char_cy(c) for c in head)[len(head) // 2]
            row = [c for c in near if abs(_char_cy(c) - m) < (8 if inx(c) else 4.5) and (_char_cy(c) < y) == up]   # 첨자까지 같은 줄, 분수 옆 본문 줄(6pt 안팎)은 아님
            own = sorted((c for c in row if inx(c)), key=lambda c: c[3][0])
            x0, x1 = own[0][3][0], max(c[3][2] for c in own)
            if abs((x0 + x1) / 2 - (a + b) / 2) > 4 or x0 < a - 1 or x1 > b + 1 \
                    or any(q[3][0] - p[3][2] > CELL_GAP for p, q in zip(own, own[1:])) \
                    or any(0 <= max(c[3][0] - b, a - c[3][2]) < 3 for c in row if not any(c is x for x in own)):
                break
            parts.append(own)
        if len(parts) == 2:
            out.append(((y, a, b), parts[0] + parts[1]))
    return out


def char_key(c):
    return (c[0], c[3])


def eq_glyphs(lines, eqo):
    """수식 개체에 든 본문 글꼴 글자(분자·분모·괄호 속 한글)를 수식 글꼴로 — 줄 짓기·조립이 수식 구간 글자로 다룬다. 줄에서 같은
    개체 글자 사이에 낀 본문 빈칸도(한쪽이 본문 글꼴 개체 글자일 때) — 낱말 사이 빈칸이 수식 구간을 끊지 않게. 띄어쓰기는
    hangul_text 가 글자 간격으로 다시 잰다."""
    objs = eqo[0]
    own = lambda c: objs.get(char_key(c)) if c is not None else None
    eqf = lambda c: (c[0], EQ_FONTS[0], c[2], c[3])
    out = []
    for ln in lines:
        new = list(ln)
        for j, c in enumerate(ln):
            if is_eq(c[1]):
                continue
            if c[0].strip():
                new[j] = eqf(c) if own(c) else c
                continue
            a = next((x for x in reversed(ln[:j]) if x[0].strip()), None)
            b = next((x for x in ln[j + 1:] if x[0].strip()), None)
            if own(a) and own(a) == own(b) and not (is_eq(a[1]) and is_eq(b[1])):
                new[j] = eqf(c)
        out.append(new)
    return out


def pick_chars(lines, rects, exclude=(), eqo=None):
    """요소 영역 글자. eqo 가 있으면 수식 개체는 통째로 넣거나 뺀다 — 같은 줄에 앞·뒤 본문 글자가 있으면 그 글자를 따르고
    (선택지 분수의 분자는 선택지 상자 위로 나가 발문 상자에 든다 — 앞 「①」을 따른다), 없으면 개체 글자 과반으로."""
    inn = lambda bb: inside(bb, rects) and not inside(bb, exclude, pad=0)
    if not eqo:
        return [c for ln in lines for c in ln if inn(c[3])]
    objs, anchors = eqo
    cs = collections.defaultdict(list)
    for ln in lines:
        for c in ln:
            o = objs.get(char_key(c))
            if o and c[0].strip():
                cs[o].append(c)
    cy = lambda b: (b[1] + b[3]) / 2
    take = {}
    for o, g in cs.items():
        core = (min(c[3][1] for c in g) + max(c[3][3] for c in g)) / 2      # 분수는 분자·분모가 줄 위아래로 고르게 난다
        near = [a for a in anchors.get(o, ()) if a and abs(cy(a[1]) - core) < ANCHOR_REACH]
        # 앞뒤 중 하나라도 이 요소 글자면 넣는다 — 줄 첫 수식의 앞 글자는 문항 번호(제외 영역)다
        take[o] = any(inn(a[1]) for a in near) if near else sum(inn(c[3]) for c in g) * 2 > len(g)
    return [c for ln in lines for c in ln if (lambda o: take[o] if o in take else inn(c[3]))(objs.get(char_key(c)))]


def text_prescripts(ch):
    """본문 글꼴로 쓴 앞첨자 핵종(「⁴₂He」: 작은 숫자를 위·아래로 쌓고 원소 기호는 본문 글자) → 수식 글자로 바꿔
    수식 구간이 되게 한다. 원소 기호 바로 왼쪽에 작은 숫자가 위·아래 모두 있을 때만."""
    out = list(ch)
    for j, (c, font, size, bb) in enumerate(ch):
        if not (c.isascii() and c.isupper()) or is_eq(font):
            continue
        k, nums, gaps = j - 1, [], []
        while k >= 0 and not is_eq(ch[k][1]) and ch[k + 1][3][0] - ch[k][3][2] < 4 \
                and ((ch[k][0].isdigit() and ch[k][2] < 0.8 * size) or not ch[k][0].strip()):
            (nums if ch[k][0].strip() else gaps).append(k)     # 숫자와 원소 기호 사이 빈칸 글리프(「2 He」)는 뺀다
            k -= 1
        gaps = [g for g in gaps if nums and g > min(nums)]     # 가장 왼쪽 숫자 앞 빈칸(어절 띄어쓰기)은 둔다
        cy = (bb[1] + bb[3]) / 2
        if not (any((ch[i][3][1] + ch[i][3][3]) / 2 < cy for i in nums) and any((ch[i][3][1] + ch[i][3][3]) / 2 > cy for i in nums)):
            continue
        e = j + 1
        while e < len(ch) and ch[e][0].isascii() and ch[e][0].islower() and ch[e][1] == font:
            e += 1
        for i in nums + list(range(j, e)):
            x = ch[i]
            out[i] = (x[0], EQ_FONTS[0], x[2], x[3])
        for i in gaps:
            out[i] = None
    return [x for x in out if x is not None]


def side_columns(lines, rects, exclude, eqo, figs):
    """상자 안 그림 옆으로 글이 두 단으로 놓인 것(그림 왼쪽 본문 · 오른쪽 설명) → 줄 목록을 (위, 왼쪽 단, 오른쪽 단, 아래)
    네 덩어리로 나눈다. 한 PyMuPDF 줄이 그림 왼쪽 경계(x0)를 넘나들면 쪽 너비 줄로 보고 나누지 않는다. 두 단이 없으면 None."""
    kept = {id(c) for c in pick_chars(lines, rects, exclude, eqo)}
    for f in figs:
        side = []                               # (줄, 'L'|'R'|'W')
        for ln in lines:
            ch = [c for c in ln if id(c) in kept and c[0].strip()]
            if not ch:
                continue
            cx = [(c[3][0] + c[3][2]) / 2 for c in ch]
            side.append((ln, "L" if max(cx) < f[0] else "R" if min(cx) > f[0] else "W",
                         min(c[3][1] for c in ch), max(c[3][3] for c in ch)))
        L = [s for s in side if s[1] == "L"]
        if not any(s[2] < f[3] and s[3] > f[1] for s in L):
            continue                            # 왼쪽 단이 그림 옆에 있어야 한다(그림 아래 두 단 보기는 아님)
        R = [s for s in side if s[1] == "R" and s[2] >= f[1] - 3]
        over = [(l, r) for l in L for r in R if min(l[3], r[3]) - max(l[2], r[2]) > 0]
        if len(R) < 2 or not over:              # 오른쪽 단이 두 줄 이상이고 왼쪽 단과 같은 높이에 있을 때만
            continue
        y0 = min(min(l[2], r[2]) for l, r in over)
        y1 = max(s[3] for s in L + R if s[2] >= y0)
        mid = lambda s: y0 - 1 <= s[2] and s[3] <= y1 + 1
        top = [s[0] for s in side if s[3] < y0 + 1 and not (s[1] != "W" and mid(s))]
        left = [s[0] for s in L if mid(s)]
        right = [s[0] for s in R if mid(s)]
        used = {id(x) for x in top + left + right}
        bottom = [s[0] for s in side if id(s[0]) not in used]
        if any(s[1] == "W" and mid(s) for s in side):
            continue                            # 두 단 사이에 쪽 너비 줄이 끼면 단 배치가 아니다
        if len(left) < 2 or len(right) < 2:
            continue                            # 단마다 두 줄 이상일 때만 (그림 표제·각주 한 줄은 단이 아니다)
        return top, left, right, bottom
    return None


def marker_columns(lines, rects, exclude, eqo):
    """〈보기〉 항목 ㄱ. ㄴ. ㄷ. 이 같은 높이에 가로로 놓이고 그 아래가 항목마다 단(그래프·식)인 꼴 → 줄 목록을
    (위, ㄱ 단, ㄴ 단, …) 로 나눈다. 단 경계는 표지 x. 표지 줄에 표지 말고 다른 글이 있거나 그 꼴이 아니면 None.
    돌려주는 값은 [(줄 목록, 단 x 범위 또는 None)] — 그림 표식을 제 단에 넣을 때 쓴다."""
    kept = {id(c) for c in pick_chars(lines, rects, exclude, eqo)}
    marks = []                                  # (표지, 마침표, 줄)
    for ln in lines:
        ch = [c for c in ln if id(c) in kept and c[0].strip()]
        marks += [(c, ch[i + 1], ln) for i, c in enumerate(ch)
                  if re.fullmatch(r"[ㄱ-ㅎ]", c[0]) and i + 1 < len(ch) and ch[i + 1][0] == "."]
    for m in marks:
        row = sorted([x for x in marks if abs(_char_cy(x[0]) - _char_cy(m[0])) < 3], key=lambda x: x[0][3][0])
        xs = [x[0][3][0] for x in row]
        if len(row) < 2 or any(b - a < 40 for a, b in zip(xs, xs[1:])):
            continue
        mlines = {id(x[2]) for x in row}
        own = {id(c) for x in row for c in x[:2]}
        if any(id(c) in kept and c[0].strip() and id(c) not in own for x in row for c in x[2]):
            return None                         # 표지 줄에 다른 글이 있으면 가로 배치가 아니다
        y0 = min(x[0][3][1] for x in row) - 1
        top = [l for l in lines if id(l) not in mlines and all(c[3][3] <= y0 + 1 for c in l)]
        below = [l for l in lines if id(l) not in mlines and not all(c[3][3] <= y0 + 1 for c in l)]
        bounds = [x - 5 for x in xs[1:]]
        cols = [[[x[0], x[1]]] for x in row]    # 표지와 마침표는 제 단 첫 줄
        crosses = lambda l: any(a[3][2] <= b < c[3][0] and c[3][0] - a[3][2] < CELL_GAP
                                for a, c in zip(l, l[1:]) for b in bounds)
        wide = min((min(c[3][1] for c in l) for l in below if crosses(l)), default=None)
        rest = [l for l in below if wide is not None and min(c[3][1] for c in l) >= wide - 1]   # 단 경계를 넘어 이어진 줄부터는 아래 덩어리
        below = [l for l in below if not any(l is r for r in rest)]
        for l in below:
            parts = [[] for _ in xs]
            for c in l:
                parts[sum(c[3][0] >= b for b in bounds)].append(c)
            for i, part in enumerate(parts):
                if part:
                    cols[i].append(part)
        edges = [-float("inf")] + bounds + [float("inf")]
        return [(top, None)] + [(c, (edges[i], edges[i + 1])) for i, c in enumerate(cols)] + [(rest, None)]
    return None


def first_word_end(ch):
    """줄 글자 [(c, font, size, bbox)](x 차례)의 첫 낱말 오른쪽 끝 x — 빈칸 글자나 넓은 간격 앞까지. 빈칸 글자는 좌표가 앞
    글자와 겹치기도 해 차례로 본다. 수식 글자끼리는 빈칸·여백이 있어도 한 낱말(수식 개체 여백). 끝은 그때까지 나온 글자
    오른쪽 끝의 최댓값(분수 막대가 마지막 글자보다 길다)."""
    a, blank, far = None, False, None
    for b in ch:
        if not b[0].strip():
            blank = True
            continue
        if a and not (is_eq(a[1]) and is_eq(b[1])) and (blank or b[3][0] - a[3][2] > GAP_SPACE):
            return far
        a, blank, far = b, False, max(far or b[3][2], b[3][2])
    return far


def element_tokens(lines, rects, exclude=(), breaks=False, eqo=None, figs=(), span=None):
    """요소 영역(rects) 안 글자 → 토큰 목록: 일반 글자 str, 수식 구간 ('EQ', [(c, size, bbox)]).
    exclude: 빼낼 영역(그림·표 — 그림 속 라벨이 섞이지 않게).
    breaks: 줄마다 앞에 ('BR', 빈칸으로 끝난 앞 줄인가, 줄 윗변 y) 를 두고, 빈칸 문자 없는 시각 간격은
    SOFT 대신 넓으면(GAP_SPACE 초과) 빈칸, 아니면 붙인다 — PDF 우선 글 만들기용.
    span: 이 줄들이 든 단의 x 범위 — 'BR' 토큰 다섯째 값으로 넘긴다."""
    cols = side_columns(lines, rects, exclude, eqo, figs) if breaks and figs else None
    cols = [(p, None) for p in cols] if cols else (marker_columns(lines, rects, exclude, eqo) if breaks and figs else None)
    if cols:                                    # 두 단: 위 → 왼쪽 단 → 오른쪽 단 → 아래 순서로 따로 줄을 짓는다
        return [t for part, sp in cols if part for t in element_tokens(part, rects, exclude, breaks, eqo, span=sp)]
    kept = {id(c) for c in pick_chars(lines, rects, exclude, eqo)}
    if breaks or eqo:                           # PyMuPDF 줄은 수식 막대를 이웃 조각에 붙이기도 한다 — 글자 높이로 다시 묶는다.
                                                # 수식 개체가 있으면 선택지도 개체째 한 줄 (분수 분자가 다른 줄로 빠지지 않게)
        joined = band_rows([c for ln in lines for c in ln if id(c) in kept], eqo)
    else:
        joined = _join_frac_rows(_join_fragments(_attach_eq_rows(_kept_rows(lines, kept))))
    toks = []
    for k, r in enumerate(joined):
        ch = text_prescripts(sorted(r[3], key=lambda c: (c[3][0], c[3][1])))
        line = _tidy_eq_blanks(_row_tokens(ch, breaks), breaks)
        if breaks:
            if line:
                toks.append(_break_token(toks, r, ch, span))
                toks += line
            continue
        if k and toks and toks[-1] != " " and line:
            sep = _line_joint(toks[-1], line)
            if sep is not None:
                toks.append(sep)
        toks += line
    while toks and toks[-1] == " ":
        toks.pop()
    return _collapse_blanks(toks)


def _row_key(r):
    """줄 [y0, y1, …, 글자들] 정렬 키 — 가운데 높이, 첫 글자 x."""
    return ((r[0] + r[1]) / 2, r[3][0][3][0])


def _kept_rows(lines, kept):
    """줄마다 남긴 글자 → [y0, y1, 수식만인가, [(c,font,size,bbox)]] (가운데 높이 차례)."""
    rows = []
    for ln in lines:
        ch = [c for c in ln if id(c) in kept]
        if not ch:
            continue
        y0, y1 = min(c[3][1] for c in ch), max(c[3][3] for c in ch)
        rows.append([y0, y1, all(is_eq(c[1]) or not c[0].strip() for c in ch), ch])
    rows.sort(key=_row_key)
    return rows


def _eq_overlap(m, r):
    """본문 줄 m 의 수식 글자가 줄 r 과 가로로 겹치나 (분수선 위아래)."""
    x0, x1 = min(c[3][0] for c in r[3]), max(c[3][2] for c in r[3])
    return any(is_eq(c[1]) and c[3][0] < x1 and c[3][2] > x0 for c in m[3])


def _attach_eq_rows(rows):
    """분수의 분자·분모처럼 수식만 든 줄은 세로로 가장 가까운 본문 줄에 붙인다."""
    main = [r for r in rows if not r[2]]
    merged = {id(r): r for r in main}
    for r in rows:
        if not r[2]:
            continue
        cy = (r[0] + r[1]) / 2
        cand = [m for m in main if abs((m[0] + m[1]) / 2 - cy) < 14]
        near = min([m for m in cand if _eq_overlap(m, r)] or cand,
                   key=lambda m: abs((m[0] + m[1]) / 2 - cy), default=None)
        if near is not None:
            near[3] = near[3] + r[3]
        else:
            merged[id(r)] = r
    return sorted(merged.values(), key=_row_key)


def _join_fragments(rows):
    """같은 줄의 조각(한 줄이 여러 PyMuPDF 줄로 나뉜 것)을 합친다 — 가운데 높이 차 3pt 미만.
    → [y0, y1, 수식만인가, 글자들, 조각들]."""
    joined = []
    for r in rows:
        if joined and abs((joined[-1][0] + joined[-1][1]) / 2 - (r[0] + r[1]) / 2) < 3:
            joined[-1][3] = joined[-1][3] + r[3]
            joined[-1][4].append(r)
        else:
            joined.append([r[0], r[1], r[2], list(r[3]), [r]])
    return joined


def _xr(r):
    """조각의 가로 범위 — 분수선은 분자·분모 위아래로 걸치므로 뺀다."""
    cs = [c[3] for c in r[3] if c[0] != "\ue06d"]
    return (min(b[0] for b in cs), max(b[2] for b in cs)) if cs else None


def _has_bar(g):
    return any(c[0] == "\ue06d" and is_eq(c[1]) for c in g[3])


def _one_row(a, b):
    """이웃한 두 묶음이 한 줄인가 — 한쪽에 분수선이 있고, 세로로 작은 쪽 높이의 절반 이상 겹치며, 두 묶음의 조각끼리
    가로로 거의(30% 이하) 안 겹친다."""
    if not (_has_bar(a) or _has_bar(b)):
        return False
    ov = min(a[1], b[1]) - max(a[0], b[0])
    if ov < 0.5 * min(a[1] - a[0], b[1] - b[0]):
        return False
    for fa in a[4]:
        for fb in b[4]:
            ra, rb = _xr(fa), _xr(fb)
            if ra and rb and min(ra[1], rb[1]) - max(ra[0], rb[0]) > 0.3 * min(ra[1] - ra[0], rb[1] - rb[0]):
                return False
    return True


def _join_frac_rows(joined):
    """분수가 든 조각은 위아래로 높아 가운데가 어긋나 따로 묶인다(「2e 이다.」가 「ㄱ. ㉠은 +」 앞 줄로) — 한 줄인 이웃 묶음을 합친다."""
    k = 0
    while k + 1 < len(joined):
        a, b = joined[k], joined[k + 1]
        if _one_row(a, b):
            joined[k] = [min(a[0], b[0]), max(a[1], b[1]), a[2], a[3] + b[3], a[4] + b[4]]
            del joined[k + 1]
        else:
            k += 1
    return joined


def _gap_token(prev, c, font, gap, breaks):
    """빈칸 문자 없이 위치 간격으로만 띄운 자리의 토큰 — " ", SOFT, 붙이면 None. 일반 글자 사이는 0.5pt 이하,
    수식 개체 여백은 1.7pt 안팎이라 기준을 나눈다."""
    # ponytail: 배분 정렬 줄(글자마다 벌린 줄)은 글자마다 띄어진다 — 빈칸 글자 없는 한 음절 낱말 줄과 모양으로 가를 수 없어
    # 자간을 빼지 않는다. 요소 안에 배분 정렬 줄이 들어오면 그때 줄 꼴(빈칸 글자 유무 등)로 가른다
    track = 0.0
    if breaks:
        # 수식 뒤 한글(조사·「x축」)은 붙여 쓴다(개체 여백이 3pt 를 넘기도 함). 쉼표·마침표 앞에는 빈칸 없음
        if math_text_on() and c in ",.":           # 쉼표·마침표 앞에는 빈칸 없음 (수식 뒤 한글은 attach_particles 가 문법으로)
            return None
        # 한글 사이·한글 뒤 수식은 자간을 뺀 간격이 앞 글자 크기의 HANGUL_GAP·HANGUL_EQ_GAP 배를 넘으면 띄운 것
        if gap > GAP_SPACE or (math_text_on() and c == "(" and is_eq(prev[1]) and gap > 2.6) \
                or (re.match(r"[가-힣]", prev[0])
                    and (gap - track > HANGUL_GAP * prev[2] and re.match(r"[가-힣]", c)
                         or gap - track > HANGUL_EQ_GAP * prev[2] and is_eq(font))):
            return " "                         # 수식 뒤 조건 괄호 「y²=4px (p>0)」 — 개체 여백(1.7~2.5pt)을 넘으면 띄운 것
        return None
    if is_eq(prev[1]) and re.match(r"[가-힣]", c):     # 수식 뒤 한글: 개체 여백(1.7~2.5pt)까지는 붙은 것
        return SOFT if gap > 3.0 else None
    if is_eq(font) or is_eq(prev[1]) or gap > 0.6:     # 수식 앞·뒤, 시각 간격(글자 안 간격은 0.5pt 이하)
        return SOFT
    return None


def _row_tokens(ch, breaks):
    """줄 글자 [(c, font, size, bbox)](x 차례) → 토큰: 일반 글자 str, 수식 구간 ('EQ', [(c, size, bbox)]), 간격 자리 " "·SOFT."""
    line, prev = [], None
    for c, font, size, bb in ch:
        if prev and c.strip() and prev[0].strip() and not (is_eq(font) and is_eq(prev[1])) \
                and not re.match(r"[①-⑳㉠-㉻]", prev[0]):      # 원문자는 글자 폭이 넓어 간격으로 못 잰다
            sep = _gap_token(prev, c, font, bb[0] - prev[3][2], breaks)
            if sep is not None:
                line.append(sep)
        prev = (c, font, size, bb)
        if is_eq(font):
            if line and isinstance(line[-1], tuple):
                line[-1][1].append((c, size, bb))
            else:
                line.append(("EQ", [(c, size, bb)]))
        else:
            line.append(c)
    return line


def _tidy_eq_blanks(line, breaks):
    """수식 구간 끝의 수식 글꼴 빈칸은 일반 빈칸으로 (수학은 구간 앞 빈칸도 — 「ㄱ. k=0」의 빈칸이 개체 앞 빈칸 글리프)."""
    for i, t in enumerate(line):
        if isinstance(t, tuple):
            while t[1] and not t[1][-1][0].strip():
                t[1].pop()
                line.insert(i + 1, " ")
            if breaks and math_text_on() and t[1] and not t[1][0][0].strip():
                while t[1] and not t[1][0][0].strip():
                    t[1].pop(0)
                line.insert(i, " ")
    line = [t for t in line if not (isinstance(t, tuple) and not t[1])]
    if breaks and math_text_on():                # 수식 뒤 빈칸 글리프 다음이 쉼표·마침표면 지운다 (한글 앞은 조사만 — attach_particles)
        line = [t for i, t in enumerate(line) if not (t == " " and i and isinstance(line[i - 1], tuple)
                                                      and i + 1 < len(line) and isinstance(line[i + 1], str)
                                                      and line[i + 1] in ",.")]
    return line


def _break_token(toks, r, ch, span):
    """줄 머리 토큰 ('BR', 빈칸으로 끝난 앞 줄인가, 줄 윗변 y, 줄 왼쪽 끝 x, span, 줄 오른쪽 끝 x, 첫 낱말 오른쪽 끝 x)."""
    head = first_word_end(ch)
    return ("BR", not toks or (isinstance(toks[-1], str) and toks[-1] in " .?!,:;)"), r[0],
            min(c[3][0] for c in r[3] if c[0].strip()), span,     # 줄 왼쪽 끝 x — 블록 수식 판정
            max(c[3][2] for c in r[3] if c[0].strip()), head)     # 줄 오른쪽 끝 x, 첫 낱말 오른쪽 끝 x — 줄바꿈이 강제였나


def _line_joint(last, line):
    """앞 줄 마지막 토큰과 다음 줄 사이 — 문장 부호로 끝난 줄은 어절 경계 " ", 낱말 중간 줄바꿈이면 None, 그 밖은 SOFT."""
    if isinstance(last, str) and last in ".?!,:;)":
        return " "
    if not (isinstance(last, str) and re.match(r"[가-힣]", last)
            and last not in PARTICLE_END       # 「운동을/한다」 — 조사로 끝난 줄 뒤는 다른 어절
            and isinstance(line[0], str) and re.match(r"[가-힣]", line[0])   # 다음 줄이 한글로 시작할 때만
            and JOIN_HEAD.match("".join(t for t in line[:6] if isinstance(t, str)))):
        return SOFT
    return None


def _collapse_blanks(toks):
    """빈칸 여러 개 → 하나 (빈칸 문자가 SOFT 보다 우선), 앞뒤 빈칸은 지운다."""
    out = []
    for t in toks:
        if t in (" ", SOFT):
            if not out:
                continue
            if out[-1] in (" ", SOFT):
                out[-1] = " " if " " in (t, out[-1]) else SOFT
                continue
        out.append(t)
    while out and out[-1] in (" ", SOFT):
        out.pop()
    return out


def _stack_bands(chars):
    """세로 가운데 차례의 글자 → 띠 [y0, y1, 가운데, 글자들, []] — 앞 띠 가운데와 3pt 안이면 같은 띠."""
    bands = []
    for c in chars:
        if bands and _char_cy(c) - bands[-1][2] < 3:
            bands[-1][3].append(c)
        else:
            bands.append([c[3][1], c[3][3], _char_cy(c), [c], []])
    return bands


def band_rows(chars, eqo=None):
    """글자 → 줄 [y0, y1, False, 글자들, []]. 본문 크기 일반 글자로 줄 띠를 잡고, 수식·첨자·빈칸은 가운데가 가장 가까운
    띠로 (분자·분모처럼 위아래로 비켜도 BAND_REACH 안). 띠에서 먼 글자끼리는 따로 줄."""
    body = [c for c in chars if c[0].strip() and not is_eq(c[1])]
    sizes = collections.Counter(round(c[2], 1) for c in body)
    top = sizes.most_common(1)[0][0] if sizes else 0     # 본문 글자 크기
    bands = _stack_bands(sorted((c for c in body if c[2] >= 0.8 * top), key=_char_cy))
    # 본문 띠 높이 밖에 놓인 작은 글씨(그림 옆 주석 「* 화살표는 …」)는 제 띠를 만든다 — 가까운 띠에 몰리면 두 줄이 섞인다
    # 작은 글씨 줄 안 수식(범례 「×: 켜지지 않음」)·빈칸도 그 띠에 붙어야 하므로 띠 후보에 함께 둔다
    inband = lambda c: any(b[0] - 1 <= _char_cy(c) <= b[1] + 1 for b in bands)
    small = _stack_bands(sorted((c for c in body if c[2] < 0.8 * top and not inband(c)), key=_char_cy))
    bands = sorted(bands + small, key=lambda b: b[2])
    rest, placed = [], {id(x) for b in bands for x in b[3]}
    own = _place_objects(chars, bands, placed, eqo) if eqo else []
    for c in chars:
        if id(c) in placed:
            continue
        near = min(bands, key=lambda b: abs(b[2] - _char_cy(c)), default=None)
        if near is not None and abs(near[2] - _char_cy(c)) < BAND_REACH:
            near[3].append(c)
        else:
            rest.append(c)
    extra = []                                  # 띠에서 먼 글자끼리 묶은 줄 — 띠 없는 수식 개체는 개체째 (작은 글씨 범례 줄)
    units = [(_char_cy(c), [c]) for c in rest] + own
    for y, cs in sorted(units, key=lambda u: u[0]):
        if extra and abs(y - extra[-1][2]) < BAND_REACH:
            extra[-1][3].extend(cs)
        else:
            extra.append([min(c[3][1] for c in cs), max(c[3][3] for c in cs), y, list(cs), []])
    bands += extra
    out = []
    for b in sorted(bands, key=lambda b: b[2]):
        if any(x[0].strip() for x in b[3]):
            out.append([min(x[3][1] for x in b[3]), max(x[3][3] for x in b[3]), False, b[3], []])
    return out


def _place_objects(chars, bands, placed, eqo):
    """수식 개체는 통째로 — 개체 높이 안에 든 앞(없으면 뒤) 본문 글자의 띠, 없으면 개체 가운데에 가까운 띠에 붙인다.
    placed 에 놓은 글자를 더하고, 이웃 띠가 없는 개체(블록 수식 줄) [(가운데, 글자들)] 를 돌려준다."""
    objs, anchors = eqo
    groups = collections.defaultdict(list)
    for c in chars:
        o = objs.get(char_key(c))
        if o and id(c) not in placed:
            groups[o].append(c)
    band_of = {char_key(x): b for b in bands for x in b[3]}
    own = []
    for o, cs in groups.items():
        ink = [c for c in cs if c[0] != BAR] or cs     # 늘인 막대 글리프 상자는 위아래 이웃 줄까지 덮어 개체 높이에서 뺀다
        core = (min(c[3][1] for c in ink) + max(c[3][3] for c in ink)) / 2
        near = _object_band(core, anchors.get(o, ()), band_of, bands)
        if near is not None:
            near[3].extend(cs)
        else:
            own.append((core, cs))
        placed.update(id(c) for c in cs)
    return own


def _object_band(core, anchors, band_of, bands):
    """가운데 높이 core 인 개체가 붙을 띠 — 앞뒤 본문 글자의 띠(ANCHOR_REACH 안), 없으면 가장 가까운 띠(BAND_REACH 안), 없으면 None."""
    near = min((b for b in (band_of.get(a) for a in anchors) if b is not None and abs(b[2] - core) < ANCHOR_REACH),
               key=lambda b: abs(b[2] - core), default=None)
    if near is None:
        near = min(bands, key=lambda b: abs(b[2] - core), default=None)
        if near is not None and abs(near[2] - core) >= BAND_REACH:
            near = None
    return near


MATH = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]|\$[^$]*\$", re.S)
CIRCLED = re.compile(r"[①-⑤]")     # 시험 선택지 번호. ⑥ 이상·조사가 붙은 「①은」은 OCR 이 ㉠㉡을 잘못 읽은 것 — 글자로 PDF 에 맞춘다
MISREAD_CIRCLED = re.compile(r"[①-⑳]")


TEXT_CLASSES = ("문제(텍스트)", "글상자(텍스트)", "선택지(텍스트)")


BAR, RAD, ARROW = "\ue06d", "\ue05c", "\ue06e"     # 수식 글꼴의 막대(분수선·근호 윗줄·벡터 줄기)·근호·화살촉
CELL_GAP = 8.0                                     # 표 칸 사이 가로 간격 (칸 안 낱말 사이는 빈칸 한 자 안팎)


def math_text_on():
    """수학 글 짓기 규칙(math_text) 여부 — 연립식·블록 수식 줄·수식 둘레 띄어쓰기 같은 수학 전용 동작의 스위치."""
    return PROF.flag("math_text")


def page_drawings(page):
    """쪽의 선 그림 목록 (pdfpage.drawings — 같은 쪽을 이어 부르면 다시 읽지 않는다)."""
    return pdfpage.drawings(page)


def line_segments(page, stroked=False):
    """쪽의 선 그림을 선분 (x0, y0, x1, y1) 으로 — 사각형은 네 변. stroked 면 칠하기만 한 면(흰 바탕 등)은 뺀다."""
    segs = []
    for d in page_drawings(page):
        if stroked and d.get("type") == "f":
            continue
        for it in d["items"]:
            if it[0] == "l":
                segs.append((it[1].x, it[1].y, it[2].x, it[2].y))
            elif it[0] == "re":
                r = it[1]
                segs += [(r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1), (r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1)]
    return segs

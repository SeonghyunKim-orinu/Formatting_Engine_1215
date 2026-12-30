"""수식 글꼴 글자 한 줄 풀이 — 사설 영역 글자를 LaTeX 로, 수 뒤 단위를 수식 밖으로."""
import collections
import re

from ..textlayer.eq_tokens import ARROW, BAR, EQMAP, FUNCS, MATH, MISREAD_CIRCLED, RAD, STRETCH


def func_chars(run):
    """run 안 함수 이름 낱말(FUNCS) 글자의 위치 집합 — 같은 크기 글자끼리 x 순으로 이어 본다(lim 은 아래 끝값 글자가
    x 순으로 사이에 낀다). 이웃 글자 사이 간격 2pt 이하인 똑바른 ASCII 연속만 낱말."""
    out, by = set(), collections.defaultdict(list)
    for i, (_, s, _) in enumerate(run):
        by[round(s, 1)].append(i)
    for idx in by.values():
        idx.sort(key=lambda i: run[i][2][0])
        k = 0
        while k < len(idx):
            m = k
            while m < len(idx) and run[idx[m]][0].isascii() and run[idx[m]][0].isalpha() \
                    and (m == k or run[idx[m]][2][0] - run[idx[m - 1]][2][2] < 2):
                m += 1
            if "".join(run[i][0] for i in idx[k:m]) in FUNCS:
                out.update(idx[k:m])
            k = max(m, k + 1)
    return out


def run_base(run):
    """첨자 기준 크기 — 글자·숫자 가운데 가장 큰 것. 늘어난 괄호·큰 연산자는 글자가 아니라 빠지고, 함수 이름(lim 등)은
    본문보다 크게 찍혀 뺀다 (물리는 변수도 똑바른 ASCII 「S₁」라 함수 낱말 글자만 뺀다). 글자·숫자가 없으면(원문자만 든 분수
    「㉡/㉠」) 늘인 막대·근호·화살촉을 뺀 가장 큰 글자."""
    fn = func_chars(run)
    rest = [s for c, s, _ in run if c not in (BAR, RAD, ARROW)] or [s for _, s, _ in run]
    return max((s for i, (c, s, _) in enumerate(run) if EQMAP.get(c, c).lstrip("\\").isalnum() and i not in fn),
               default=max(rest))


def decode(run, base=None, ybase=None):
    """수식 구간(글자·크기·위치) → LaTeX — 대응표로 글자를 읽고, 작은 글자는 위·아래 첨자로.
    대응표에 없는 글자나 구조 기호(분수선·근호)가 있으면 None — 그 자리는 좌표 조립(eq_geo) 몫."""
    if not run:
        return ""
    if any(("\ue000" <= c <= "\uf8ff" and c not in EQMAP) or MISREAD_CIRCLED.match(c) for c, _, _ in run):
        return None                             # 수식 글꼴의 원문자 숫자는 다른 기호(검류계 Ⓖ 등)가 잘못 대응된 것
    # base: 수식 개체 전체의 기준 크기 (geo 가 넘긴다). 남은 조각만으로 잡으면 「log 밑」처럼 첨자만 남은 조각에서 첨자가 기준이 된다
    base = run_base(run) if base is None else base
    # 기준선: 이 조각의 본문 크기 글자 아랫변, 없으면 수식 전체의 기준선(geo 가 넘김) — 「\\overline{BC}」 뒤 홀로 남은 「2」가
    # 제 아랫변을 기준선으로 잡아 아래첨자가 되던 것
    ybase = max((bb[3] for _, s, bb in run if abs(s - base) < 0.1), default=ybase if ybase is not None else max(bb[3] for _, _, bb in run))
    toks, skip = [], 0                          # (첨자 종류, 글, 원 글자)
    for i, (c, s, bb) in enumerate(run):
        if skip:
            skip -= 1
            continue
        ch = EQMAP.get(c, c)
        if c in STRETCH and any(x[0] in STRETCH[c][0] and abs(x[2][0] - bb[0]) < 2 for x in run):
            ch = STRETCH[c][1]                   # 모서리 조각이 같은 x 에 있는 막대 = 늘어난 대괄호
        if c.isascii() and c.isalpha():         # 똑바른 낱말 (변수는 기울임 PUA 글리프)
            j = i
            while j < len(run) and run[j][0].isascii() and run[j][0].isalpha() and abs(run[j][1] - s) < 0.1:
                j += 1
            w = "".join(x[0] for x in run[i:j])
            if w in FUNCS:
                ch, skip = "\\" + w + " ", j - i - 1
        sub = None
        if s < base * 0.85:
            sub = "_" if bb[3] > ybase - 1 else "^"
        toks.append((sub, ch, run[i:i + 1 + skip]))
    # 작은 쌍점·쉼표는 앞뒤가 모두 첨자일 때만 첨자(「x_{1,2}」), 아니면 본문 기호(「×: …」 범례)
    toks = [(toks[k - 1][0] if t[1] in ":;," and t[0] and 0 < k < len(toks) - 1 and toks[k - 1][0] and toks[k + 1][0]
             else None if t[1] in ":;," else t[0], t[1], t[2]) for k, t in enumerate(toks)]
    out = []
    # 바탕 글자 없이 이어진 첨자들은 위끼리·아래끼리 모은다 — 앞첨자 핵종 「²³³₉₂U」는 x 순으로 위·아래가 번갈아 나온다.
    # 같은 바탕의 「x_{1}^{2}」는 순서만 바뀐다(같은 뜻)
    grouped, i = [], 0
    while i < len(toks):
        if not toks[i][0]:
            grouped.append((None, [toks[i]]))
            i += 1
            continue
        j = i
        while j < len(toks) and toks[j][0]:
            j += 1
        for kind in dict.fromkeys(t[0] for t in toks[i:j]):
            grouped.append((kind, [t for t in toks[i:j] if t[0] == kind]))
        i = j
    for sub, grp in grouped:
        if not sub:
            out += [g[1] for g in grp]
            continue
        raw = [c for g in grp for c in g[2]]
        sizes = [x[1] for x in raw if EQMAP.get(x[0], x[0]).isalnum()]
        # 첨자 속 첨자 「e^{-x^{2}}」: 첨자 묶음 안에 더 작은 글자가 있으면 그 묶음 크기를 기준으로 다시 해석
        inner = decode(raw) if len(raw) > 1 and sizes and min(sizes) < 0.85 * max(sizes) else "".join(g[1] for g in grp)
        if inner is None:
            return None
        out.append(sub + "{" + inner + "}")
    return re.sub(r"\s+", " ", "".join(out)).strip()


SUBDIG = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def run_plain(run, dec=False):
    """수식 구간을 평문으로 둘 수 있으면 그 글 — 문자만 든 항(「xy」「AB」, 수 아래 첨자 하나까지)과
    수+똑바른 로마자 단위(「100J」「2kg」, 단위는 수식 글꼴의 ASCII 곧 똑바른 글자). 아니면 None."""
    cs = [(EQMAP.get(c, c), "\ue000" <= c <= "\uf8ff") for c, _, _ in run if c.strip()]
    if not cs:
        return None
    txt = "".join(c for c, _ in cs)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([A-Za-z]+)", txt)
    if m and all(not italic for c, italic in cs[len(m[1]):]):
        return txt
    dec = decode(run) if dec is False else dec      # dec: 이미 조립한 LaTeX (geo)
    return as_text(dec) if dec is not None else None


def as_text(tex):
    """decode 결과가 단독 로마자·그리스 문자(아래 첨자 수 하나까지)나 수 하나면 평문으로 — 교정사는 문장 속 단항을
    국어 문장의 로마자·수로 적는다(「S₁을」「원점 O」「0이다」). 그 밖은 None (수식으로 감싼다)."""
    m = re.fullmatch(r"([A-Za-z]+|[α-ωΑ-Ω])(?:_\{(\d+)\})?", tex)   # 그리스 문자는 홀로만 — 「Δx」는 차이를 뜻하는 식
    if m:
        return m[1] + (m[2] or "").translate(SUBDIG)
    return tex if re.fullmatch(r"\d+(?:\.\d+)?", tex) else None


def run_units(run):
    """수식 구간 안 단위 — 수 바로 뒤의 똑바른 로마자(수식 글꼴의 ASCII; 변수는 기울임 PUA 글리프).
    「m/s」「N·s」처럼 빗금·가운뎃점으로 이은 것까지. 같은 크기 글자만 (첨자 제외)."""
    out, i, n = [], 0, len(run)
    # 첨자 속 수(「₀n」「S₁S₂」)는 단위의 수가 아니다. 기준 크기는 글자로만 — 늘어나는 막대·근호(「5√3N」)는 본문보다 크다
    base = max((sz for c, sz, _ in run if c not in (BAR, RAD)), default=0) - 0.3
    while i < n:
        ch = EQMAP.get(run[i][0], run[i][0])
        # 앞 글자는 수(근호·분수 속 작은 수 「5√3N」「5/2A」도), 단위는 본문 크기 바른 로마자
        small_ok = run[i][1] >= base or any(c in (BAR, RAD) and bb[0] - 1 <= run[i][2][0] <= bb[2] + 1
                                            for c, _, bb in run[:i])   # 작은 수는 분수선·근호 막대 아래·안일 때만(첨자 「₀n」 제외)
        if ch.isdigit() and small_ok and i + 1 < n and run[i + 1][1] >= base and "A" <= run[i + 1][0] <= "z" and run[i + 1][0].isalpha():
            j, u = i + 1, ""
            while j < n and run[j][1] >= base:
                c = run[j][0]
                if "A" <= c <= "z" and c.isalpha():
                    u += c
                elif EQMAP.get(c, c) in "/·⋅" and u and j + 1 < n and "A" <= run[j + 1][0] <= "z" and run[j + 1][0].isalpha():
                    u += EQMAP.get(c, c)
                else:
                    break
                j += 1
            if u and u not in ("sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "lim", "exp", "max", "min"):   # 함수 이름은 단위가 아니다
                out.append(u)
            i = j
        else:
            i += 1
    return out


def mark_units(tex, runs, units=None):
    """수식 tex 에서 PDF 가 단위로 찍은 글자를 숫자에 붙인다. \\ce 안은 붙이기만, 그 밖은 \\text{} —
    korean_rbmt 는 \\text 단위에 로마자표·종료표를 붙이고 \\mathrm 은 변수로 읽는다; \\ce 안 \\text 는 해석 실패.
    ponytail: 한 수식에 같은 글자가 단위와 기울임 변수(「2m」 질량)로 함께 나오면 둘 다 단위로 본다."""
    units = sorted(units if units is not None else {u for r in runs for u in run_units(r)}, key=len, reverse=True)
    if not units:
        return tex
    parts = re.split(r"(\\ce\{(?:[^{}]|\{[^{}]*\})*\})", tex)    # 홀수 칸이 \ce{…}
    for k, part in enumerate(parts):
        for u in units:
            part = re.sub(_unit_re(u), lambda m: m[1] + (u if k % 2 else "\\text{" + u + "}"), part)
        parts[k] = part
    return "".join(parts)


# 단위를 뗄 수 있는 앞 식: 끝이 수·수만 든 근호·분수이고 그 수가 식 처음이나 연산자·빈칸 뒤(첨자·지수 「x^{2}m」 아님).
# 앞 식에 함수(「\\sin 30°」)·다른 단위(「3m+4m」)가 있으면 둔다
UNIT_HEAD = re.compile(r"(?:.*?[=+\-→,\s])?[+\-]?(?:\d+(?:\.\d+)?)?\s*(?:\\sqrt\{\d+\}|\\frac\{[^{}]*\}\{[^{}]*\})?", re.S)
UNIT_HEAD_NOT = re.compile(r"\\(?:sin|cos|tan|cot|sec|csc|log|ln|angle|text|mathrm)\b")
UNIT_TAIL = re.compile(r"(.*?)\s*(?:\\text\{([^{}]+)\}(?:\^\{(\d)\})?|(°|\^\{\\circ\}|\\circ)|(Ω|\u2126|\\Omega))\s*", re.S)
SUPDIG = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
# 수식 글꼴로 찍었어도 식이 아닌 것: 좌표 평면 이름(「xy평면」, 곱이 아님 — 한글 점자 제29항), 괄호 속 부호 하나(「양(+)」)
COORD_PLANE = re.compile(r"\\\(\s*([xyz]{2,3})\s*\\\)(?=평면|공간)")
LONE_SIGN = re.compile(r"\(\s*\\\(\s*([+\-−±])\s*\\\)\s*\)|\\\(\s*\(\s*([+\-−±])\s*\)\s*\\\)")   # 「(\\( + \\))」「\\( (+) \\)」
# 괄호로 묶은 좌표(「(\\( 12L \\), \\( 2L \\))」)는 순서쌍 식 하나 — 따로 감싸면 괄호 안팎에 수식 빈칸이 생긴다
# 항목은 수식이거나 짧은 로마자·수 평문(「(d, \\( 2d \\))」) — 수식이 하나는 있어야 한다. 괄호 앞에 한글이 붙은 꼴(「물체(\\( m \\), …)」)은
# 순서쌍이 아니라 덧붙인 설명이라 둔다
_CI = r"(?:\\\(\s*[^()$]*?\s*\\\)|[A-Za-z0-9.+\-−]{1,6})"
COORD_PAIR = re.compile(r"(?<![가-힣])\((" + _CI + r"(?:\s*,\s*" + _CI + r")+)\)")
# 본문 글꼴로 이어 찍은 등식(「h=0.84m」: 수식 글꼴은 h 뿐) — 변수 한 글자 = 수 (+ 단위)
# 수 뒤에 둘 단위 — 이 밖의 로마자(「x=0.5d」의 d)는 변수라 식 안에 둔다
EQ_UNITS = set("m cm mm km nm kg g s ms N J W V A mA Ω C T Hz Pa K eV keV MeV cal J/cal m/s km/h N·s L mol".split())
PLAIN_EQ = re.compile(r"(?<![A-Za-z0-9\\_^{])([A-Za-z])([₀-₉]?)=([+\-]?\d+(?:\.\d+)?)([A-Za-z]+(?:/[A-Za-z]+)?[²³]?)?(?![A-Za-z0-9.])")
# 수식 속 그리스 글자는 명령으로 — 점역기는 글자로만 된 수식(「\\( ΔT \\)」)을 로마자 글로 읽는다
GREEK_CMD = dict(zip("αβγδεζηθκλμνξπρστφχψωΓΔΘΛΠΣΦΨΩ", "alpha beta gamma delta varepsilon zeta eta theta kappa lambda mu nu xi pi "
                     "rho sigma tau phi chi psi omega Gamma Delta Theta Lambda Pi Sigma Phi Psi Omega".split()))   # ε 는 다른 경로처럼 \\varepsilon


def units_out(t):
    """수식 끝의 단위(\\text{…}·°·Ω)를 수식 밖으로 — 교정사는 단위를 수식에 넣지 않는다(한글 점자 제69항, 수학 점자
    제5항). 수와 단위만이면 평문(「60°」「3m/s」). 단위는 수·근호·분수 바로 뒤일 때만, 단위 지수는 위 첨자 글자로(「m/s²」).
    °는 수 하나 뒤일 때만 — 식 끝의 °는 각 기호라 식 안에 둔다. 끝으로 COORD_PLANE·LONE_SIGN 을 평문으로."""
    def one(m):
        if not m[0].startswith("\\("):
            return m[0]
        u = UNIT_TAIL.fullmatch(m[0][2:-2].strip())
        if not u or not UNIT_HEAD.fullmatch(u[1].strip()) or UNIT_HEAD_NOT.search(u[1]) or not re.search(r"\d\}?$", u[1].strip()):
            return m[0]
        e = u[1].strip()
        num = re.fullmatch(r"[+\-]?\d+(?:\.\d+)?", e)
        if u[4] and not num:
            return m[0]                     # 식 끝의 °는 각 기호로 식 안에 둔다(「θ=60°」). 수 하나면 평문 「60°」
        unit = u[2] + (u[3] or "").translate(SUPDIG) if u[2] else "°" if u[4] else "Ω" if u[5] == "\\Omega" else u[5]
        return e + unit if num else f"\\( {e} \\){unit}"
    def plain_eq(m):
        lhs = m[1] + (f"_{{{'₀₁₂₃₄₅₆₇₈₉'.index(m[2])}}}" if m[2] else "")
        u = m[4] or ""
        # 한 글자 단위(L·T·A·g·s…)는 변수와 겹쳐 식 안에 둔다(「x=2L」) — m 만 밖으로(본문 등식에 변수 m 이 뒤따른 예가 없다)
        if not u or u.rstrip("²³") in EQ_UNITS and (len(u.rstrip("²³")) >= 2 or u.rstrip("²³") == "m"):
            return f"\\( {lhs}={m[3]} \\){u}"
        return m[0] if re.search("[²³]", u) or "/" in u else f"\\( {lhs}={m[3]}{u} \\)"
    if not t.lstrip().startswith(("|", "<table")):   # 표(마크다운·HTML) 칸은 둔다
        parts = MATH.split(t)
        maths = MATH.findall(t)
        parts = [PLAIN_EQ.sub(plain_eq, p) for p in parts]
        t = "".join(x for pair in zip(parts, maths + [""]) for x in pair)
    t = MATH.sub(one, t)
    t = COORD_PAIR.sub(lambda m: m[0] if "\\(" not in m[1] else "\\( (" + ", ".join(
        re.sub(r"^\\\(\s*|\s*\\\)$", "", x.strip()) for x in re.findall(_CI, m[1])) + ") \\)", t)
    greek = lambda x: re.sub(f"[{''.join(GREEK_CMD)}](?=([A-Za-z])?)", lambda g: "\\" + GREEK_CMD[g[0]] + (" " if g[1] else ""), x)
    t = MATH.sub(lambda m: "".join(p if p.startswith("\\text") else greek(p)       # \\text{} 안 글자는 그대로
                                   for p in re.split(r"(\\text\s*\{[^{}]*\})", m[0])) if m[0].startswith("\\(") else m[0], t)
    return LONE_SIGN.sub(lambda m: f"({m[1] or m[2]})", COORD_PLANE.sub(r"\1", t))


def _unit_re(u):
    # 앞이 _·^ 인 수(중괄호 없는 첨자 「v_2 m」)는 단위의 수가 아니다. 「\\,」 띄움도 빈칸으로 본다
    # 수 또는 수만 든 근호·분수(「5\\sqrt{3}N」「\\frac{5}{2}A」) 바로 뒤 — 첨자·지수를 닫는 괄호 뒤(「v_{2} m」)는 아니다
    return r"((?<![_^\d.])\d+(?:\.\d+)?|\\sqrt\{\d+\}|\\frac\{[^{}]*\}\{[^{}]*\d\})(?:\s|\\,)*(?:\\mathrm\{\s*~?\s*" + re.escape(u) + r"\s*\}|" + r"\s*".join(
        r"(?:\\mathrm\{\s*~?\s*" + re.escape(c) + r"\s*\}|" + re.escape(c) + ")" for c in u) + r")(?![A-Za-z])"

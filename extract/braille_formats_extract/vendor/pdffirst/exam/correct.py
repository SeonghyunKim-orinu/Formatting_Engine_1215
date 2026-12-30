#!/usr/bin/env python3
"""요소 글 정리 — 머리글·잡문자 지우기(strip_noise), 선택지 번호 뒤 한 칸(choice_spacing),
점역 엔진 수식 꼴(rbmt_math)."""
import re

MATH = re.compile(r'\\\(.*?\\\)|\\\[.*?\\\]|\$\$.*?\$\$|\$[^$]*\$', re.DOTALL)


# 원자번호 — 동위원소 표기 판정용 (n=중성자 0)
ZNUM = {s: i for i, s in enumerate(
    "n H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
    "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr "
    "Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra "
    "Ac Th Pa U Np Pu".split())}


# ── RBMT 점역용 수식 정리 ──
# 점역 엔진(korean_rbmt)은 핵종을 \ce{^{A}_{Z}X}, 핵반응식을 \ce{… -> …} 하나로 받아야 원소·원자번호·
# 질량수 순(점자 수학 규정 제3항)으로 낸다. OCR 은 핵종을 밑 없는 첨자(`_ {1} ^ {2} \mathrm{H}`)로,
# 숫자를 띄어(`3. 2 7`) 내고, 반응식의 부제 (가)(나)와 빈칸 ㉠을 `(7)`·`\boxed{⑦}`로 읽는다.
_NUC = re.compile(
    r'(?:(?<=\\rightarrow)|(?<=\\quad)|(?<![0-9A-Za-z}]))'
    r'(?:\{\s*\}\s*)?'
    r'(?:\^\s*\{\s*(?P<a1>\d[\d ]*)\}\s*_\s*\{\s*(?P<z1>\d[\d ]*)\}'
    r'|_\s*\{\s*(?P<z2>\d[\d ]*)\}\s*\^\s*\{\s*(?P<a2>\d[\d ]*)\}'
    r'|\^\s*\{\s*(?P<a3>\d[\d ]*)\}(?=\s*\\mathrm))'
    r'\s*(?:\\(?:mathrm|text)\s*\{\s*(?P<e1>[A-Za-z]{1,2})\s*\}'
    r'|(?P<e2>[A-Z](?:\s?[a-z](?![A-Za-z]))?(?![A-Za-z])|n(?![A-Za-z])))')
_ARROW = re.compile(r'\\rightarrow|\\longrightarrow|\\to(?![a-z])|→')
# 반응식 빈칸 — 상자(\boxed{…})나 원문자로 오독된 것(\textcircled{…})
_BLANK = re.compile(r'\\boxed\s*\{(?:[^{}]|\{[^{}]*\})*\}|\\textcircled\s*\{[^{}]*\}')
# 반응식 머리 부제 — `(7)` `(\text{가})` `(7 \mathrm{H})` `(\downarrow)` `(4) \quad`
_LABEL = re.compile(r'^\s*\(\s*([^()]{0,16}?)\s*\)\s*(?:\\quad\s*)?')


def _nuclide(m):
    a = (m['a1'] or m['a2'] or m['a3']).replace(' ', '')
    el = (m['e1'] or m['e2']).replace(' ', '')
    if el not in ZNUM:
        return m.group(0)
    z = (m['z1'] or m['z2'])
    z = z.replace(' ', '') if z is not None else str(ZNUM[el])   # 원자번호 누락은 원소로 채운다
    if ZNUM[el] != int(z) or int(a) < int(z):
        return m.group(0)
    return f'\\ce{{^{{{a}}}_{{{z}}}{el}}}'


def _reaction(inner, st):
    """핵반응식 수식 → (부제, \\ce{…} 본문). st: 문항 안에서 이어지는 부제 순번·빈칸 기호 표."""
    label = ''
    m = _LABEL.match(inner)
    if not m and inner.lstrip().startswith('(') and inner.count('(') > inner.count(')'):
        inner = inner.lstrip()[1:]            # 짝 없는 「(」 — 부제가 깨진 것 (실측 「(X + X → Y」)
        st['label'] += 1
        label = f'({"가나다라마바"[st["label"] - 1]}) '
    if m:
        st['label'] += 1                      # OCR 부제(「(7)」「(가)」)는 믿지 않고 순번으로 — 실측 (가)(가) 중복
        label = f'({"가나다라마바"[st["label"] - 1]}) '
        inner = inner[m.end():]

    def blank(b):
        key = ('□' if b.group(0).startswith('\\boxed') else '') + re.sub(r'\\[a-z]+|[\s{}]', '', b.group(0))
        if key not in st['blank']:
            st['blank'][key] = chr(ord('㉠') + len(st['blank']))
        mark = st['blank'][key]
        return f'\\boxed{{{mark}}}' if b.group(0).startswith('\\boxed') else mark
    inner = _BLANK.sub(blank, inner)
    inner = re.sub(r'\\ce\{((?:[^{}]|\{[^{}]*\})*)\}', r'\1', inner)
    inner = re.sub(r'\\(?:mathrm|text)\s*\{\s*([^{}]*?)\s*\}', r'\1', inner)
    inner = re.sub(r'M\s*e\s*V', 'MeV', inner)
    inner = _ARROW.sub(' -> ', inner.replace('\\quad', ' '))
    inner = re.sub(r'\s*\+\s*', ' + ', inner)
    return label, '\\ce{' + re.sub(r'\s+', ' ', inner).strip() + '}'


_UNIT_LEAD = re.compile(r'(?:\d|\\sqrt\{\d+\}|\\frac\{[^{}]*\}\{[^{}]*\d\})\s*$')

def _tidy_math(inner, st):
    """수식 구간 하나 → (앞에 둘 본문, 고친 수식). 이미 \\ce 가 든 구간은 그대로 (두 번 적용해도 같게)."""
    if '\\ce{' in inner:
        return '', inner
    inner = re.sub(r'(?<=\d)\s*\.\s*(?=\d)', '.', inner)
    inner = re.sub(r'(?<=\d)\s+(?=\d)', '', inner)                 # LaTeX 에서 숫자 사이 공백은 뜻이 없다
    # 로마자 \\text 는 \\mathrm 으로(OCR 의 물체 이름) — 수·수만 든 근호·분수 바로 뒤 \\text 는 pdftext.mark_units 가
    # 붙인 단위라 둔다(「5\\sqrt{3}\\text{N}」)
    inner = re.sub(r'\\text\s*\{\s*([A-Za-z]+)\s*\}', lambda m: m[0] if _UNIT_LEAD.search(inner, 0, m.start())
                   else r'\mathrm{%s}' % m[1], inner)
    inner = re.sub(r'\\text\s*\{\s*([^A-Za-z가-힣ㄱ-ㅎ{}\\]+?)\s*\}', r'\1', inner)
    inner = _NUC.sub(_nuclide, inner)
    if '\\ce{' in inner and _ARROW.search(inner):
        return _reaction(inner, st)
    return '', inner


def choice_spacing(text):
    """선택지 번호 뒤 한 칸 — 원본은 「① ㄱ」인데 OCR 이 「①ㄱ」로 붙인다 (지침 3장 3절 2. 4) (2)).
    구분자 없이 남은 LaTeX 선택지(「① \\frac {3}{5} \\quad」)는 항목마다 \\( \\)로 감싼다."""
    def one(m):
        c = re.sub(r"\\quad", "", m[2]).strip()
        if c.count("\\[") != c.count("\\]") or ("\\]" in c and c.index("\\]") < c.find("\\[") + 1):
            c = re.sub(r"\s*\\[\[\]]\s*", " ", c).strip()   # 요소 경계에서 갈라진 display 수식 짝
        if re.search(r"\\[a-zA-Z]", c) and "\\(" not in c and "$" not in c:
            c = f"\\( {c} \\)"
        c = re.sub(r"\s+,", ",", c)                      # 「A , C」 → 「A, C」
        return f"{m[1]} {c}" + ("  " if m[3] else "")
    n = r"[①②③④⑤](?!\])"                     # 「[그림 ①]」 안의 번호는 항목 경계가 아니다
    return re.sub(rf"({n})[ \t]*(.*?)([ \t]*(?={n})|$)", one, text.strip()).rstrip()


SUBJ_HEAD = {"1": "(?:Ⅰ|I|1)", "2": "(?:Ⅱ|II|2)"}


def strip_noise(text, elective):
    """쪽 머리글(「물리학Ⅱ」「5/6 물리학II」)이 본문 끝에 섞인 것과 OCR 의 「[Non-Text]」를 지운다."""
    m = re.match(r"([가-힣]+?)\s*([12])$", elective)
    if m:
        head = rf"(?:\d+\s*/\s*\d+\s*)?{m[1]}\s*{SUBJ_HEAD[m[2]]}"
        text = re.sub(rf"[ \t]*\n?[ \t]*{head}[ \t]*$", "", text)            # 끝
        text = re.sub(rf"(?m)^[ \t]*{head}[ \t]*\n", "", text)                # 줄 하나
    text = text.replace("，", ", ").replace("．", ". ").replace("･", "·")   # OCR 전각 문장 부호·반각 가운뎃점 (원본은 반각·「·」)
    # OCR 이 〈보기〉 제목을 수식으로 읽은 것(「\\( < \\text { 보 } \\quad \\text { 기 } > \\)」) → 글 제목, 겹치면 하나
    text = re.sub(r"\\\(\s*<\s*(?:\\text\s*\{\s*보\s*\}|보)\s*(?:\\quad|\\,|~|\s)*(?:\\text\s*\{\s*기\s*\}|기)\s*>\s*\\\)", "<보 기>", text)
    text = re.sub(r"<\s*보\s*기\s*>\s*(?=<\s*보\s*기\s*>)", "", text)
    text = re.sub(r"(?m)^([ㄱ-ㅎ]\.)(?=\S)", r"\1 ", text)      # 〈보기〉 항목 기호 뒤 한 칸 (원본 그대로)
    text = re.sub(r"(?m)^([ \t]*\([가-하]\))(?=[A-Za-z가-힣\\])", r"\1 ", text)   # 줄머리 「(가)B와」 → 「(가) B와」
    text = re.sub(r"(?<=[가-힣]),(?=[A-Za-z가-힣])", ", ", text)  # 「때,B의」 → 「때, B의」
    text = re.sub(r"(?<=[A-Za-z가-힣)])[ \t]+,(?=\s)", ",", text)   # 「B , C는」 → 「B, C는」
    text = re.sub(r"(?m)^[ \t]*[가-힣][ \t]*\n", "", text)       # 한 글자 줄 — 쪽 옆 세로 탭(「물/리/학」) 조각
    # 따로 떨어진 조사(「(나) 를」「O로 부터」) — 조사는 앞말에 붙여 쓴다(한글 맞춤법 제41항)
    text = re.sub(r"(?<=[가-힣A-Za-z0-9)])[ \t]+(?=(?:는|은|를|을|의|에서|에게|부터|까지|보다|으로|와|과)(?=[\s.,?)]|$))", "", text)
    if text.count("\\[") != text.count("\\]"):                     # 요소 경계에서 갈라진 display 수식 짝
        text = re.sub(r"\s*\\[\[\]]\s*", " ", text).strip() if "\\[" not in text or "\\]" not in text else text
    return re.sub(r"[ \t]*\[Non-Text\][ \t]*", "", text)


def _pull_element(m):
    """수식 닫힘 밖으로 빠진 원소 기호(「{}^{233}_{92} \\) U」)를 수식 안으로."""
    a, z, el = m.group(2).replace(' ', ''), m.group(3).replace(' ', ''), m.group(4)
    if ZNUM.get(el) != int(z) or int(a) < int(z):
        return m.group(0)
    return f'{m.group(1)}\\mathrm{{{el}}} \\)'


# 범위 물결표 — 전각 ～·연산자 ∼ 는 점역 엔진이 숫자 뒤에서 못 읽고, 띄우면 로마자 구간이 갈린다.
# 한글 맞춤법 문장 부호: 물결표는 앞말·뒷말에 붙여 쓴다. 줄바꿈을 넘어 갈린 것도 잇는다
TILDE = re.compile(r'(?<=\S)[ \t]*\n?[ \t]*[～∼~][ \t]*\n?[ \t]*(?=\S)')


def rbmt_math(text, st=None):
    """점역 엔진이 바로 읽는 수식 꼴로 정리 — 핵종·반응식 \\ce, 숫자 공백, \\text 로마자.
    수식 밖 평문 식을 감싸는 일은 PDF 수식 글꼴로 판정하는 pdftext.realign 몫이다.
    st: 반응식 부제 순번·빈칸 기호 표. 한 문항의 글 항목들에 같은 st 를 넘긴다."""
    st = {'label': 0, 'blank': {}} if st is None else st
    # 수식 안 범위는 \sim 으로(LaTeX 빈칸 ~ 는 그대로), 그 밖은 물결표 ~ 로 붙인다 — 수식 앞에서 줄이 바뀐 것까지
    text = TILDE.sub('~', MATH.sub(lambda m: re.sub(r'\s*[～∼]\s*', r' \\sim ', m.group(0)), text))
    text = re.sub(r'((?:\{\s*\}\s*)?\^\s*\{\s*(\d[\d ]*)\}\s*_\s*\{\s*(\d[\d ]*)\}\s*)\\\)\s*'
                  r'([A-Z][a-z]?)(?![A-Za-z])', _pull_element, text)
    out, last = [], 0
    for m in MATH.finditer(text):
        out.append(('t', text[last:m.start()]))
        s = m.group(0)
        op, cl = (s[:2], s[-2:]) if s[:2] in ('\\(', '\\[', '$$') else (s[:1], s[-1:])
        pre, inner = _tidy_math(s[len(op):len(s) - len(cl)], st)
        if pre and re.search(r'\([가-하]\)\s*$', out[-1][1]):
            pre = ''                          # 원문 부제가 이미 앞에 있다
            op, cl = '\\(', '\\)'
        if pre:
            out.append(('t', pre))
            op, cl = '\\(', '\\)'           # 부제를 뺀 반응식은 인라인으로
        out.append(('m', f'{op} {inner.strip()} {cl}'))
        last = m.end()
    out.append(('t', text[last:]))
    text = ''.join(s for _, s in out)
    # 한 식이 수식 조각으로 갈린 것을 잇는다 — 수와 바로 뒤 단위 수식(「4\( m/s^{2} \)」), 연산자만 든 조각
    # (「\( x \) \( = \) \( 0 \)」), 수식 바로 뒤 단위 글자(「\( R=5 \)Ω」). 갈리면 점역기가 식을 셋으로 읽는다
    text = re.sub(r'(?<![\w.])(\d+(?:\.\d+)?)\\\(\s*((?:\\text\{)?[A-Za-zΩ°℃][A-Za-z/·]*\}?(?:\^\{\d\})?)\s*\\\)',
                  lambda m: f'\\( {m[1]}' + (m[2] if m[2].startswith('\\text') else '\\text{' + re.sub(r'\^\{\d\}$', '', m[2]) + '}'
                                            + (re.search(r'\^\{\d\}$', m[2])[0] if re.search(r'\^\{\d\}$', m[2]) else '')) + ' \\)', text)
    for _ in range(3):
        text = re.sub(r'\\\(\s*([^()]*?)\s*\\\)[ \t]*\\\(\s*(=|<|>|\\leq|\\geq|\+|-)\s*\\\)[ \t]*\\\(\s*([^()]*?)\s*\\\)',
                      r'\\( \1\2\3 \\)', text)
    text = re.sub(r'\s*\\\)[Ω\u2126]', r'\\Omega \\)', text)        # Ω 는 옴 기호(U+2126)로도 온다
    # 수식 뒤 조사·「배」는 붙여 쓴다 — 분수 개체 뒤 여백이 넓어 OCR 이 띄운 것 (한글 맞춤법 제41항, 수학 제11항)
    # OCR 이 위 첨자를 떨어뜨린 가속도 단위 「10m/s2」(뒤에 같은 수식이 겹쳐 나오기도 한다) → 수식 단위
    text = re.sub(r'm/s2[ \t]*\\\((?:(?!\\\)).)*?\^\{\s*2\s*\}[ \t]*\\\)', 'm/s2', text)
    text = re.sub(r'(\d+(?:\.\d+)?)[ \t]*m/s2(?!\d)', r'\\( \1\\text{m/s}^{2} \\)', text)
    text = re.sub(r'[ \t]*\\\)[ \t]*m/s2(?!\d)', r'\\text{m/s}^{2} \\)', text)
    text = re.sub(r'(\\\))[ \t]+(배)(?=이|가|를|로|보다|만큼|와|과|\s|[.,)]|$)', r'\1\2', text)
    return re.sub(r'(\\\))[ \t]+(?=(?:이다|이고|이며|이면|이므로|의|을|를|은|는|이|가|에서|에게|에|와|과|으로|로|보다|만큼|까지|부터|도|일|인|라)'
                  r'(?![가-힣])|[,.?])', r'\1', text)

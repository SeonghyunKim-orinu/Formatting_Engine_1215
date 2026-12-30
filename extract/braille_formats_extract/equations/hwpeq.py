"""한글 수식 스크립트 → LaTeX.

ponytail: 다뤄 본 한글 수식 문법 + 흔한 기호만 다룬다.
새 문서에서 warns 가 나오면 표를 늘린다.

한글 수식 규칙 메모
- 명령어 아닌 글자 묶음(ab, ar, mn)은 변수 곱 — LaTeX 와 같게 그대로 둔다.
- 낱말 머리의 가장 긴 명령어를 떼고 나머지를 다시 읽는다(cdotscdots, rmX → rm X, note → not e).
  머리가 명령어가 아니면 낱말 그대로(mcsup2).
- rm/it/bold 는 그 묶음 끝까지 글꼴을 바꾼다.
- 수식 안 한글은 \\text{} 로 감싼다.
"""
import re

from .mathtex import GREEK_UP, join_tex, one_group, text_escape, wrap

SYM = {"rarrow": r"\to", "le": r"\le", "leq": r"\le", "ge": r"\ge", "geq": r"\ge",
       "neq": r"\ne", "times": r"\times", "cdot": r"\cdot", "cdots": r"\cdots",
       "therefore": r"\therefore", "because": r"\because", "alpha": r"\alpha",
       "beta": r"\beta", "gamma": r"\gamma", "delta": r"\delta", "theta": r"\theta",
       "pi": r"\pi", "inf": r"\infty", "infinity": r"\infty", "pm": r"\pm", "mp": r"\mp",
       "div": r"\div", "circ": r"\circ", "angle": r"\angle", "perp": r"\perp",
       "sim": r"\sim", "approx": r"\approx", "in": r"\in", "notin": r"\notin",
       "subset": r"\subset", "cup": r"\cup", "cap": r"\cap", "lrarrow": r"\leftrightarrow",
       "larrow": r"\leftarrow", "lim": r"\lim", "log": r"\log", "ln": r"\ln",
       "sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "sum": r"\sum", "prod": r"\prod",
       "int": r"\int", "max": r"\max", "min": r"\min"}
# 그리스 소문자 (위 표에 없는 것). 한글 수식은 대문자로 쓰면 대문자 그리스 문자
SYM.update({g: "\\" + g for g in ("epsilon", "zeta", "eta", "iota", "kappa", "lambda", "mu",
                                   "nu", "xi", "rho", "sigma", "tau", "upsilon", "phi", "chi",
                                   "psi", "omega")})
# 기호·연산자·함수 (한글 수식 기호 목록에서 나온 것 포함)
SYM.update({
    "prime": "'", "emptyset": r"\emptyset", "deg": r"\deg", "partial": r"\partial",
    "nabla": r"\nabla", "forall": r"\forall", "exist": r"\exists", "exists": r"\exists",
    "lnot": r"\neg", "not": r"\not", "vee": r"\vee", "wedge": r"\wedge", "oplus": r"\oplus",
    "ominus": r"\ominus", "otimes": r"\otimes", "odot": r"\odot", "oint": r"\oint",
    "dint": r"\iint", "tint": r"\iiint", "bigcup": r"\bigcup", "bigcap": r"\bigcap",
    "smallsum": r"\sum", "ldots": r"\ldots", "vdots": r"\vdots",
    "ddots": r"\ddots", "dagger": r"\dagger", "hbar": r"\hbar", "aleph": r"\aleph",
    "ell": r"\ell", "box": r"\square", "triangle": r"\triangle", "star": r"\bigstar",
    "bullet": r"\bullet", "simeq": r"\simeq", "cong": r"\cong", "equiv": r"\equiv",
    "propto": r"\propto", "subseteq": r"\subseteq", "supset": r"\supset",
    "supseteq": r"\supseteq", "uparrow": r"\uparrow", "downarrow": r"\downarrow",
    "rightarrow": r"\rightarrow", "leftarrow": r"\leftarrow", "lbrace": r"\{", "rbrace": r"\}",
    "vert": "|", "notvert": r"\nmid", "vdash": r"\vdash", "prec": r"\prec", "succ": r"\succ",
    "omicron": "o", "sinh": r"\sinh", "cosh": r"\cosh", "tanh": r"\tanh", "coth": r"\coth",
    "sec": r"\sec", "csc": r"\csc", "cot": r"\cot", "cosec": r"\operatorname{cosec}",
    "exp": r"\exp", "det": r"\det", "gcd": r"\gcd", "arcsin": r"\arcsin",
    "arccos": r"\arccos", "arctan": r"\arctan", "smallprod": r"\prod", "smallint": r"\int",
    "langle": r"\langle", "rangle": r"\rangle", "lfloor": r"\lfloor", "rfloor": r"\rfloor",
    "lceil": r"\lceil", "rceil": r"\rceil", "centigrade": r"^{\circ}\mathrm{C}",
    # 집합 기호 — small 은 첨자 없는 작은 기호
    "union": r"\bigcup", "inter": r"\bigcap", "smallunion": r"\cup", "smallinter": r"\cap",
    # 늘 로만체인 기본 함수·낱말
    "divide": r"\div", "lg": r"\lg", "mod": r"\bmod", "arc": r"\mathrm{arc}", "dim": r"\dim", "ker": r"\ker", "hom": r"\hom",
    "arg": r"\arg", "if": r"\mathrm{if}", "for": r"\mathrm{for}", "and": r"\mathrm{and}", "or": r"\mathrm{or}",
    # 한컴 기호 목록 그림대로 (IDENTICAL ∷, STAR ★)
    "imath": r"\imath", "jmath": r"\jmath", "ohm": r"\Omega", "liter": r"\ell", "wp": r"\wp", "imag": r"\Im",
    "angstrom": r"\mathring{A}", "vartheta": r"\vartheta", "varpi": r"\varpi", "varsigma": r"\varsigma",
    "varphi": r"\varphi", "varepsilon": r"\varepsilon", "coprod": r"\coprod", "sqcap": r"\sqcap", "sqcup": r"\sqcup",
    "oslash": r"\oslash", "owns": r"\ni", "sqsubset": r"\sqsubset", "sqsupset": r"\sqsupset",
    "sqsubseteq": r"\sqsubseteq", "sqsupseteq": r"\sqsupseteq", "lll": r"\lll", "uplus": r"\uplus",
    "plusminus": r"\pm", "minusplus": r"\mp", "ast": r"\ast", "bigcirc": r"\bigcirc", "identical": r"\mathrel{::}",
    "ne": r"\ne", "doteq": r"\doteq", "asymp": r"\asymp", "diamond": r"\diamond", "dsum": r"\dotplus",
    "xor": r"\veebar", "ddagger": r"\ddagger", "udarrow": r"\updownarrow", "nwarrow": r"\nwarrow",
    "searrow": r"\searrow", "nearrow": r"\nearrow", "swarrow": r"\swarrow", "hookleft": r"\hookleftarrow",
    "hookright": r"\hookrightarrow", "mapsto": r"\mapsto", "msangle": r"\measuredangle",
    "sangle": r"\sphericalangle", "bot": r"\bot", "top": r"\top", "models": r"\models", "laplace": r"\mathcal{L}",
    "fahrenheit": r"^{\circ}\mathrm{F}", "varupsilon": r"\Upsilon", "iso": r"\Bumpeq", "triangled": r"\triangledown",
    "hleft": r"\dashv", "lslant": "/", "rslant": r"\backslash", "att": r"\text{※}", "hund": r"\text{‰}",
    "thou": r"\text{‱}", "well": r"\#", "image": r"\fallingdotseq", "reimage": r"\risingdotseq", "mho": r"\mho"})
# 점역기(korean_rbmt)가 명령으로 읽지 못하는 함수 이름은 로만체 글자로 낸다 — 한글도 로만체 글자로 그린다
SYM.update({f: r"\mathrm{" + f + "}" for f in ("max", "min", "coth", "cosec", "exp", "det", "gcd", "arccos", "arctan",
                                             "lg", "dim", "ker", "hom", "arg", "deg", "mod")})
# 대소문자를 가리는 기본 함수·낱말 — 이 꼴만 함수다(SIN·OR 은 글자). Lim·Exp·Pr 은 CASED
BASIC_FUNCS = {"if", "for", "and", "or", "hom", "ker", "arg", "dim", "ln",
               "sin", "cos", "coth", "log", "tan", "cot", "lg", "sec", "cosec", "max", "min", "csc", "arcsin", "lim",
               "arccos", "arctan", "exp", "arc", "sinh", "det", "gcd", "cosh", "tanh", "mod"}
# DEG 는 도 기호, deg 는 로만체 낱말
CASED = {"Lim": r"\mathrm{Lim}", "Exp": r"\mathrm{Exp}", "Pr": r"\mathrm{Pr}", "DEG": r"^{\circ}"}
# 화살표는 첫 글자를 대문자로 쓰면 겹화살표 (Rarrow ⇒)
ARROW_UP = {"rarrow": r"\Rightarrow", "larrow": r"\Leftarrow", "lrarrow": r"\Leftrightarrow",
            "uparrow": r"\Uparrow", "downarrow": r"\Downarrow", "rightarrow": r"\Rightarrow",
            "leftarrow": r"\Leftarrow", "udarrow": r"\Updownarrow", "vert": r"\|"}
# 함수 이름 — 변수를 붙여 쓰면(sinx) 함수와 변수로 나눈다
FUNC_NAMES = ("sin", "cos", "tan", "sec", "csc", "cot", "sinh", "cosh", "tanh", "coth", "cosec",
              "log", "ln", "lg", "exp", "arcsin", "arccos", "arctan")
# 한글 수식 명령어지만 아직 옮기지 않은 것 — 글자로 두되 경고 (조용히 깨지지 않게)
# 옮기지 않은 명령 — 경고: col·lcol·rcol(칸 단위 행렬), scale·phantom(한컴이 더는 안 씀), rtangle·base·benzene(LaTeX 기호 없음)
UNSUPPORTED = {"ocint", "odint", "otint", "col", "lcol", "rcol", "scale", "phantom", "rtangle", "base", "benzene"}
ACCENT = {"overline": r"\overline", "underline": r"\underline", "bar": r"\bar",
          "vec": r"\vec", "hat": r"\hat", "dot": r"\dot", "tilde": r"\tilde",
          "under": r"\underline", "arch": r"\overset{\frown}",
          "dyad": r"\overleftrightarrow", "acute": r"\acute", "grave": r"\grave",
          "check": r"\check", "ddot": r"\ddot"}
# 세로 쌓기·행렬·경우 — 묶음 하나를 받아 LaTeX 환경으로 (# 은 줄 바꿈, & 은 칸)
ENVS = {"pile": "matrix", "lpile": "matrix", "rpile": "matrix", "matrix": "matrix",
        "pmatrix": "pmatrix", "bmatrix": "bmatrix", "dmatrix": "vmatrix", "cases": "cases",
        "eqalign": "aligned"}
FONT = {"rm": r"\mathrm", "bold": r"\mathbf", "rmbold": r"\mathbf", "it": ""}
KEYS = set(SYM) | set(ACCENT) | set(FONT) | set(ENVS) | {"left", "right", "sqrt", "root", "over",
                                                         "of", "atop", "choose", "binom", "rel", "buildrel",
                                                         "sup", "sub", "bigg"}
# 낱말 첨자 sup·sub, 크기만 바꾸는 bigg(점자에 크기 없음 — 뺌)
WORD_TOKENS = {"sup": "^", "sub": "_", "bigg": None}
# from·to 로 범위를 다는 큰 연산자 (sum from {k=1} to n). 그 밖의 from·to 는 글자
BIG_OPS = {"sum", "smallsum", "prod", "smallprod", "int", "smallint", "oint", "dint", "tint",
           "lim", "bigcup", "bigcap", "union", "inter", "max", "min"}
# 붙여 쓴 낱말 쪼개기·함수 이름 떼기는 긴 이름부터 맞춘다
# 미구현 명령도 이름으로 맞춘다 — 다른 명령으로 쪼개지 않게
_NAMES = KEYS | UNSUPPORTED
_KEYS_LONG = sorted((k for k in _NAMES if len(k) > 1), key=len, reverse=True)
_FUNCS_LONG = sorted(FUNC_NAMES, key=len, reverse=True)
DELIM = {"{": r"\{", "}": r"\}", "∥": r"\|", "‖": r"\|"}
# left·right 뒤에 올 수 있는 괄호 명령어 (left lbrace → \left\{)
DELIM_WORDS = {"lbrace", "rbrace", "langle", "rangle", "lfloor", "rfloor", "lceil", "rceil", "vert"}
TOK = re.compile(r'\s+|"[^"]*"|[A-Za-z]+|[가-힣]+|\d+(?:\.\d+)?|\+-|-\+|!=|==|<->|<<|>>>|>>|<=|>=|->|.')
OPS = {"+-": r"\pm", "-+": r"\mp", "!=": r"\ne", "<=": r"\le", ">=": r"\ge", "->": r"\to", "<->": r"\leftrightarrow",
       "<<": r"\ll", ">>": r"\gg", ">>>": r"\ggg", "==": r"\equiv"}
# 띄어쓰지 않은 첨자 덩어리를 끊는 기호 (a_5, a_9 / x^2 = 3)
SCRIPT_STOP = {"=", ",", "<", ">", "~", "`", "|", "}", "!=", "==", "<=", ">=", "->", "<->", "<<", ">>", ">>>", "&", "#"}
CLOSE = {r"\(": ")", r"\[": "]", r"\{": r"\}", r"\|": "|", "(": ")", "[": "]", "|": "|",
         r"\langle": r"\rangle", r"\lfloor": r"\rfloor", r"\lceil": r"\rceil"}


def _split_keys(w):
    """명령어를 붙여 쓴 낱말 → 명령어 목록 (cdotscdots → cdots, cdots). 못 쪼개면 None."""
    if not w:
        return []
    for k in (k for k in _KEYS_LONG if w.lower().startswith(k)):
        rest = _split_keys(w[len(k):])
        if rest is not None:
            return [w[:len(k)]] + rest
    return None


def _split_word(w, warns):
    """명령어가 아닌 영문 낱말 → 토큰 목록. 명령어로만 쪼개지면 명령어들(cdotscdots), 함수 이름 + 짧은 변수면 둘(sinx),
    머리가 명령어면 가장 긴 머리 명령어 + 나머지를 같은 규칙으로(rmX → rm X, note → not e). 그 밖은 낱말 그대로."""
    parts = _split_keys(w)
    if parts:
        if len(set(parts)) > 1:
            warns.append(f"붙은 낱말 {w} → {' '.join(parts)} 로 쪼갬")
        return parts
    fn = next((f for f in _FUNCS_LONG if w.lower().startswith(f) and 1 <= len(w) - len(f) <= 2), None)
    if fn:                                            # sinx → sin x (함수 이름 + 변수)
        warns.append(f"붙은 함수 이름 {w} → {w[:len(fn)]} {w[len(fn):]} 로 나눔")
        return [w[:len(fn)], w[len(fn):]]
    head = next((k for k in _KEYS_LONG if w.lower().startswith(k) and len(w) > len(k)), None)
    if head:
        out = [w[:len(head)]] + _split_word(w[len(head):], [])
        warns.append(f"붙은 낱말 {w} → {' '.join(out)} 로 쪼갬")
        return out
    return [w]


def _is_cmd(t):
    """명령어 토큰인가 — 대소문자가 다른 기본 함수 이름(SIN·LIM)은 글자다."""
    lo = t.lower()
    return lo in KEYS and (lo not in BASIC_FUNCS or t == lo or t in CASED)


def _is_op(t):
    """연산자 토큰 (+, -, *, / …) — 글자·숫자·괄호·명령어가 아닌 것."""
    return not re.match(r'[A-Za-z0-9가-힣(\[)\]{}"\\]', t)


def _base_start(toks, i, j):
    """toks[j] 첨자의 밑이 시작하는 자리 (i 이상). 밑이 닫는 괄호면 여는 괄호까지."""
    b = j - 1
    if toks[b] in (")", "]"):
        depth = 0
        while b >= i:
            depth += toks[b] in (")", "]")
            depth -= toks[b] in ("(", "[")
            if depth == 0:
                break
            b -= 1
        if b - 1 >= i and re.fullmatch(r"[A-Za-z]+", toks[b - 1]):   # 함수 이름도 밑: g(x)^2
            b -= 1
    return max(b, i)


def _has_script(s, op):
    """s 바깥 수준에 첨자 op 가 이미 있는가 — 또 붙이면 x^{2}^{3} (LaTeX 이중 첨자 오류)."""
    depth = 0
    for k, c in enumerate(s):
        depth += c == "{"
        depth -= c == "}"
        if depth == 0 and c == op and (k == 0 or s[k - 1] != "\\"):
            return True
    return False


# \left·\right 와 괄호 — \rightarrow·\leftarrow 의 앞머리를 괄호 명령으로 읽지 않게(읽으면 「arrow」 만 남아 깨진다)
_LR = re.compile(r"\\(left|right)(?![A-Za-z])(\\\{|\\\}|\\\||\\[A-Za-z]+|.)")


def _strip(a):
    """겉 묶음 {…} 하나만 벗긴다 ({a+b}^{2} 는 그대로)."""
    return a[1:-1] if a.startswith("{") and one_group(a) else a


def _fix_delims(tex):
    """짝 없는 \\left·\\right 정리. 한글은 짝 없이도 그리지만 LaTeX 는 오류.
    쌍 안에 갇힌 짝 없는 \\left| 는 \\middle| (집합 조건 막대), 나머지는 보통 괄호로."""
    toks = list(re.finditer(_LR, tex))
    stack, unmatched = [], []
    for m in toks:
        if m.group(1) == "left":
            stack.append(m)
            continue
        # 같은 종류 괄호의 left 와 짝짓는다 — 사이에 낀 left 는 짝 없음
        k = next((k for k in range(len(stack) - 1, -1, -1)
                  if CLOSE.get(stack[k].group(2), stack[k].group(2)) == m.group(2)), None)
        if k is None:
            k = len(stack) - 1 if stack else None
        if k is None:
            unmatched.append(m)
        else:
            unmatched += stack[k + 1:]
            del stack[k:]
    unmatched += stack
    if not unmatched:
        return tex
    # 짝 없는 \left 가 다른 쌍 안에 있으면 middle
    pairs, st = [], []
    for m in toks:
        if m in unmatched:
            continue
        if m.group(1) == "left":
            st.append(m)
        elif st:
            pairs.append((st.pop().start(), m.end()))
    out, last = [], 0
    for m in sorted(unmatched, key=lambda m: m.start()):
        inside = any(a < m.start() < b for a, b in pairs)
        rep = (r"\middle" + m.group(2)) if (m.group(1) == "left" and m.group(2) == "|" and inside) \
            else m.group(2)
        out.append(tex[last:m.start()] + rep); last = m.end()
    return "".join(out) + tex[last:]


def _tokenize(src, warns):
    """스크립트 → (토큰, 앞 공백 여부). 붙여 쓴 명령어·함수 이름은 여기서 쪼갠다."""
    toks, sp = [], []
    gap = True
    for t in TOK.findall(src):
        if t.isspace():
            gap = True
            continue
        parts = _split_word(t, warns) if t.isascii() and t.isalpha() and t.lower() not in _NAMES else [t]
        parts = [WORD_TOKENS.get(x.lower(), x) for x in parts if WORD_TOKENS.get(x.lower(), x)]
        if not parts:            # 뺀 bigg — 앞 빈칸은 다음 토큰의 것
            continue
        for k, x in enumerate(parts):
            toks.append(x); sp.append(gap and k == 0)
        gap = False
    return toks, sp


def _chunk_end(toks, sp, i, op, warns):
    """첨자 op 뒤 toks[i] 부터 띄어 쓰지 않은 덩어리의 끝 (3 ^3+1 → 3^{3+1})."""
    j, depth, nest = i, 0, False
    while j < len(toks) and (j == i or not sp[j]) and toks[j] not in SCRIPT_STOP:
        if toks[j] in ("(", "["):
            depth += 1
        elif toks[j] in (")", "]"):
            if depth == 0:
                break
            depth -= 1
        if j > i and _is_cmd(toks[j]):
            while j - 1 > i and _is_op(toks[j - 1]):   # sin x^2+cos x → 연산자는 덩어리 밖
                j -= 1
            break
        if j > i and toks[j] in ("^", "_") and depth == 0 and not nest:
            # 덩어리 안 첨자: 다음 밑과 그 앞 연산자는 덩어리 밖 (x^2+y^2 → x^{2}+y^{2}, 이중 첨자 방지)
            k = _base_start(toks, i, j)
            while k > i and _is_op(toks[k - 1]):
                k -= 1
            if k > i:
                warns.append(f"붙여 쓴 첨자 덩어리 안에 첨자 {toks[j]} — 다음 밑 앞에서 끊음")
                return k
            if toks[j] != op:     # a_1^2 → a_{1}^{2}: 한 밑에 아래·위 첨자
                break
            # 끊을 자리가 없는 같은 첨자(x^y^2, x^-y^2) — 첨자 안 첨자로
            warns.append(f"붙여 쓴 첨자 덩어리 안에 같은 첨자 {op} — 안쪽 첨자로 봄")
            nest = True
        j += 1
    return j


class _Parser:
    """토큰 열을 읽는 재귀 하강 파서. i 는 다음에 읽을 토큰 자리, sp[k] 는 토큰 k 앞에 공백이 있었나(첨자 덩어리 판정)."""

    def __init__(self, toks, sp, warns):
        self.toks, self.sp, self.warns, self.i = toks, sp, warns, 0

    def peek(self):
        """다음 토큰 (끝이면 빈 글)."""
        return self.toks[self.i] if self.i < len(self.toks) else ""

    def atom(self, stop):
        """다음 원자 하나 → LaTeX 문자열 (None = 끝)."""
        if self.i >= len(self.toks) or self.toks[self.i] == stop:
            return None
        t = self.toks[self.i]; self.i += 1
        lo = t.lower()
        if t == "{":
            return self._group()
        if lo in ("left", "right"):
            return self._delim(lo)
        if lo in ("rel", "buildrel"):
            return self._rel(lo, stop)
        if lo in ("sqrt", "root"):
            return self._sqrt(stop)
        if lo == "binom":
            return self._binom(stop)
        if t in CASED or (lo in BASIC_FUNCS and t != lo) or lo in SYM:
            return _symbol(t, lo, self.warns)
        if lo in ACCENT:                                  # overline {AB}
            return ACCENT[lo] + "{" + _strip(self.atom(stop) or "") + "}"
        if lo in FONT:
            return self._font(lo, stop)
        if lo in ENVS:
            return self._env(lo, stop)
        return _literal(t, lo, self.warns)

    def _group(self):
        """{ 다음부터 묶음 하나."""
        body = self.seq("}")
        if self.peek() == "}":
            self.i += 1
        else:
            self.warns.append("닫는 } 없음 — 끝에서 자동으로 닫음")
        opened = []                                       # 묶음 안에서 짝 없이 남은 left
        for m in re.finditer(_LR, body):
            if m.group(1) == "left":
                opened.append(m.group(2))
            elif opened:
                opened.pop()
        if not opened:
            return "{" + body + "}"
        # 묶음 안에서 연 left{ — 묶음 밖 right} 가 닫거나, 없으면 이 } 가 닫는다
        if self.peek().lower() == "right":
            return body
        self.warns.append("left 를 묶음 } 가 닫음 — right 로 봄")
        return body + r"\right" + CLOSE.get(opened[-1], opened[-1])

    def _delim(self, lo):
        """left·right: 다음 글자는 괄호 그 자체."""
        d = self.toks[self.i] if self.i < len(self.toks) else "."; self.i += 1   # 끝이면 「.」 = 보이지 않는 괄호
        dw = d.lower()   # VERT 는 ‖ (첫 글자 대문자 = 겹 기호)
        word = (ARROW_UP[dw] if d[:1].isupper() and dw in ARROW_UP else SYM[dw]) if dw in DELIM_WORDS else None
        return "\\" + lo + (DELIM.get(d) or word or d)

    def _rel(self, lo, stop):
        """A REL <-> {위} {아래} B — 화살표 위·아래 관계식 (buildrel 은 위만)."""
        arrow, top = self.atom(stop), self.atom(stop)
        low = self.atom(stop) if lo == "rel" else ""
        if arrow is None or top is None or low is None:
            self.warns.append(f"{lo} 인자 빠짐 — 빈칸으로 둠")
        arrow, top, low = arrow or "", _strip(top or ""), _strip(low or "")
        core = r"\underset{" + low + "}{" + arrow + "}" if low else arrow
        return r"\overset{" + top + "}{" + core + "}"

    def _sqrt(self, stop):
        a = self.atom(stop) or "{}"
        if self.peek() == "of":                           # sqrt {n} of {x} → n제곱근
            self.i += 1
            return r"\sqrt[" + _strip(a) + "]{" + _strip(self.atom(stop) or "") + "}"
        return r"\sqrt{" + _strip(a) + "}"

    def _binom(self, stop):
        """binom n r (앞쓰기). 가운데쓰기는 choose."""
        n, r = self.atom(stop), self.atom(stop)
        if n is None or r is None:
            self.warns.append("binom 인자 빠짐 — 빈칸으로 둠")
        return r"\binom{" + _strip(n or "") + "}{" + _strip(r or "") + "}"

    def _font(self, lo, stop):
        """rm A B → 묶음 끝 또는 it 까지 로만체."""
        if lo not in ("rm", "rmbold"):
            rest = self.seq(stop)
            return FONT[lo] + "{" + rest + "}" if FONT[lo] and rest else rest
        # rm 은 it 까지 — \left·\right 앞에서 묶음을 닫고 뒤에서 다시 연다(묶음이 괄호를 가로지르면 LaTeX 오류).
        # 이 rm 이 연 \left 의 \right 만 먹는다
        parts, opened = [], 0
        while True:
            rest = self.seq(stop, until_it=True)
            if rest:
                parts.append(FONT[lo] + "{" + rest + "}")
            nxt = self.peek().lower()
            if nxt not in ("left", "right") or (nxt == "right" and not opened):
                return join_tex(parts)
            opened += 1 if nxt == "left" else -1
            parts.append(self.atom(stop))
            while nxt == "right" and self.peek() in ("^", "_"):   # Ca(OH)_2
                self.script(parts, stop)

    def _env(self, lo, stop):
        """pile{a#b}·cases{…}·matrix{…} → 환경."""
        body = _strip(self.atom(stop) or "")
        if not re.sub(r"\\\\|\s|&", "", body):          # 빈 칸만 쌓은 pile{ it#it } → 없음
            self.warns.append(f"빈 {lo} — 뺌")
            return ""
        return r"\begin{" + ENVS[lo] + "}" + body + r"\end{" + ENVS[lo] + "}"

    def attach(self, out, op, arg):
        """out[-1] 에 첨자 op{arg}. 빈 첨자(_{} ^{})는 아무것도 그리지 않는다."""
        if arg:
            if _has_script(out[-1], op):                  # x^2 ^3 → {x^{2}}^{3}
                self.warns.append(f"같은 밑에 첨자 {op} 두 번 — 앞 첨자째 밑으로 묶음")
                out[-1] = "{" + out[-1] + "}"
            out[-1] += op + "{" + arg + "}"

    def script(self, out, stop):
        """toks[i] 의 ^·_ 첨자를 out[-1] 에 붙인다."""
        toks = self.toks
        op = toks[self.i]; self.i += 1
        while len(out) > 1 and out[-1] in (r"\,", r"\ "):    # a_1` ^2 → a_{1}^{2}
            out.pop()
        if out[-1] in (r"\,", r"\ "):                 # 앞첨자(` _n P_r) — 밑이 빈칸뿐이면 빈 밑 {}
            out[-1] = "{}"
        if self.i < len(toks) and toks[self.i] not in ("{", "~", "`") and toks[self.i] not in SCRIPT_STOP:
            j = _chunk_end(toks, self.sp, self.i, op, self.warns)
            arg = self._sub_convert(j)
        else:
            if self.peek() in ("~", "`"):
                self.warns.append(f"{op} 다음이 공백 기호 — 첨자가 빈칸이 됨")
            arg = _strip(self.atom(stop) or "")
        self.attach(out, op, arg)

    def _sub_convert(self, j):
        """toks[i:j] 를 따로 변환하고 i 를 j 로."""
        arg, w = convert(" ".join(self.toks[self.i:j])); self.i = j
        self.warns.extend(w)
        return arg

    def term(self, stop):
        """원자 하나와 그 첨자 — over 의 분모, from·to 의 범위 (1 over x^2)."""
        a = self.atom(stop)
        if a is None:
            return None
        out = [a]
        while self.peek() in ("^", "_"):
            self.script(out, stop)
        return out[0]

    def bound(self, stop):
        """from·to 범위: {묶음} 이거나 다음 공백 전까지 (from k=1 to n)."""
        toks, sp = self.toks, self.sp
        if self.peek() == "{":
            return _strip(self.term(stop) or "")
        j, depth = self.i, 0
        while j < len(toks) and (j == self.i or not sp[j] or depth) and toks[j] != stop \
                and toks[j].lower() not in ("from", "to"):
            depth += (toks[j] == "{") - (toks[j] == "}")
            if depth < 0:
                break
            j += 1
        return self._sub_convert(j)

    def seq(self, stop, until_it=False):
        """stop 또는 끝까지 원자를 읽어 잇는다. until_it: it·left·right 앞에서 멈춤(rm 글꼴 범위)."""
        out, big = [], -1                 # big: out 안 큰 연산자 자리 (from·to 를 붙일 곳)
        while True:
            t0 = self.peek()
            lo = t0.lower()
            if t0 in ("^", "_") and out:
                self.script(out, stop)
            elif lo in ("from", "to"):    # sum from {k=1} to n
                self._range(out, big, stop)
            elif lo in ("over", "atop", "choose") and out:
                self._frac(out, stop)
            elif until_it and lo in ("it", "left", "right"):   # rm A it x → \mathrm{A}x
                return join_tex(out)
            else:
                a = self.atom(stop)
                if a is None:
                    return join_tex(out)
                if lo in BIG_OPS and _is_cmd(t0):
                    big = len(out)
                _push(out, a)

    def _range(self, out, big, stop):
        """from·to: 바로 앞이 큰 연산자면 아래·위 첨자, 아니면 글자."""
        t = self.toks[self.i]; self.i += 1
        if out and big == len(out) - 1:
            self.attach(out, "_" if t.lower() == "from" else "^", self.bound(stop))
            return
        self.warns.append(f"{t} 앞이 큰 연산자 아님 — 글자로 둠")
        out.append(t)

    def _frac(self, out, stop):
        """앞 원자 over·atop·choose 다음 원자."""
        kind = self.toks[self.i].lower(); self.i += 1
        num, den = _strip(out.pop()), _strip(self.term(stop) or "{}")
        out.append(r"\frac{" + num + "}{" + den + "}" if kind == "over"
                   else r"\genfrac{}{}{0pt}{}{" + num + "}{" + den + "}" if kind == "atop"
                   else r"\binom{" + num + "}{" + den + "}")


def _symbol(t, lo, warns):
    """기호·함수 이름 명령어. 대소문자로 뜻이 갈린다."""
    if t in CASED:
        return CASED[t]
    if lo in BASIC_FUNCS and t != lo:                     # 기본 함수는 대소문자를 가린다 — SIN·Sin 은 글자
        warns.append(f"대소문자가 다른 함수 이름 {t} — 글자로 둠")
        return t
    if t[0].isupper() and lo in GREEK_UP:                # GAMMA·Gamma → Γ (첫 글자 대문자 = 대문자)
        return GREEK_UP[lo]
    if t[0].isupper() and lo in ARROW_UP:                # Rarrow → ⇒
        return ARROW_UP[lo]
    if t != lo and not t.isupper():                      # In·Partial — 명령어로 보되 변수일 수 있어 알림
        warns.append(f"대소문자 섞인 명령어 {t} — {lo} 로 봄")
    return SYM[lo]


# 그대로 옮기는 낱개 기호: # 줄 바꿈, ~ ` 빈칸, $ % 는 $…$ 구분·LaTeX 주석이 되지 않게
_PLAIN = {"#": r"\\", "~": r"\ ", "`": r"\,", "$": r"\$", "%": r"\%", "\\": r"\backslash"}


def _literal(t, lo, warns):
    """명령어가 아닌 토큰 — 연산자·기호·한글·따옴표 글·글자."""
    if t in OPS:
        return OPS[t]
    if t == "}":                                          # 짝 없는 } (원본 오타)
        warns.append("남는 } — 뺌")
        return ""
    if t in _PLAIN:
        return _PLAIN[t]
    if re.fullmatch(r"[가-힣]+", t):
        return r"\text{" + t + "}"
    if t.startswith('"'):                                 # "글자 그대로" — 공백까지
        return r"\text{" + text_escape(t.strip('"')) + "}"
    if len(t) == 1 and 0xE000 <= ord(t) <= 0xF8FF:       # 수식 글꼴 사설 영역 글자 — 정체 미확인
        warns.append(f"모르는 기호 U+{ord(t):04X} — 글자로 둠")
        return r"\text{" + t + "}"
    if t.isascii() and t.isalpha():
        if lo in UNSUPPORTED:
            warns.append(f"미구현 명령어 {t} — 글자로 둠")
        elif len(t) >= 4 and t.islower():
            warns.append(f"모르는 낱말 {t} — 글자로 둠")
    return t                                              # 변수 곱(ab) 포함 — 그대로


def _push(out, a):
    """원자를 out 에 잇는다. 프라임·도 기호는 앞 밑에 붙는다."""
    if a == "'":                                          # x` prime → x' (프라임은 밑에 붙는다)
        while out and out[-1] in (r"\,", r"\ "):
            out.pop()
        if not out:
            a = "{}'"
    if a.startswith("^") and out and _has_script(out[-1], "^"):   # x^2 DEG — 이중 첨자가 되지 않게
        out[-1] = "{" + out[-1] + "}"
    out.append(a)


def convert(src):
    """한글 수식 스크립트 → (LaTeX, warns)."""
    warns = []
    toks, sp = _tokenize(src, warns)
    tex = _Parser(toks, sp, warns).seq(None)
    # 한쪽 극한: x rarrow 1 - → x\to 1^{-} (lim 아래·단독 모두)
    tex = re.sub(r"(\\to ?-?[0-9A-Za-z]+)([+-])(?=$|\})", r"\1^{\2}", tex)
    return _fix_delims(tex), warns


def inline(script, notes=None):
    """한글 수식 스크립트 → `$LaTeX$`."""
    return wrap(*convert(script), notes)

"""Word 수식(OMML, <m:oMath>) → LaTeX.

OMML 은 분수·첨자·근호·괄호가 XML 구조로 나뉘어 있어 한글 수식(hwpeq)처럼 글을 읽어
문법을 추측할 일이 없다. 구조를 그대로 LaTeX 명령으로 옮기고, 글자 조각(m:r)의 기호만
LaTeX 명령으로 바꾼다. 모르는 요소·기호는 내용을 살린 채 warns 로 남긴다(조용히 고치지 않음).

ponytail: 국내 수학 문서에 흔한 요소만 다룬다. 새 문서에서 warns 가 나오면 표를 늘린다.
"""
import re
import unicodedata

from .mathtex import GREEK_UP, join_tex, one_group, text_escape, wrap
from ..parsing import attr, child, local_name

# 글자 조각 안 기호 → LaTeX
SYM = {"×": r"\times", "÷": r"\div", "±": r"\pm", "∓": r"\mp", "≤": r"\le", "≥": r"\ge",
       "≠": r"\ne", "→": r"\to", "←": r"\leftarrow", "↔": r"\leftrightarrow",
       "⇒": r"\Rightarrow", "⇔": r"\Leftrightarrow", "⋯": r"\cdots", "…": r"\ldots",
       "·": r"\cdot", "⋅": r"\cdot", "∞": r"\infty", "∴": r"\therefore", "∵": r"\because",
       "∈": r"\in", "∉": r"\notin", "∋": r"\ni", "⊂": r"\subset", "⊃": r"\supset",
       "⊆": r"\subseteq", "⊇": r"\supseteq", "∪": r"\cup", "∩": r"\cap", "∠": r"\angle",
       "⊥": r"\perp", "∼": r"\sim", "≈": r"\approx", "≡": r"\equiv", "≒": r"\fallingdotseq",
       "△": r"\triangle", "°": r"^{\circ}", "∘": r"\circ", "′": "'", "″": "''",
       "∅": r"\emptyset", "∀": r"\forall", "∃": r"\exists", "∂": r"\partial", "∇": r"\nabla",
       "−": "-", "∣": "|", "‖": r"\|", "∥": r"\parallel", "¬": r"\neg", "∧": r"\wedge",
       "∨": r"\vee", "⊕": r"\oplus", "⊗": r"\otimes", "∝": r"\propto", "≅": r"\cong",
       "⟨": r"\langle", "⟩": r"\rangle", "⌊": r"\lfloor", "⌋": r"\rfloor", "⌈": r"\lceil",
       "⌉": r"\rceil", "{": r"\{", "}": r"\}", "%": r"\%", "#": r"\#", "&": r"\&", "$": r"\$",
       "_": r"\_", "\\": r"\backslash", " ": r"\ ", "\u00a0": r"\ ",
       # 유니코드 간격 문자 (Word·pandoc 이 \, 나 \  자리에 넣는다)
       "\u2009": r"\,", "\u200a": r"\,", "\u2006": r"\,", "\u2005": r"\ ", "\u2004": r"\ ",
       "\u2007": r"\ ", "\u2008": r"\ ", "\u2002": r"\enspace", "\u2003": r"\quad"}
SYM.update({"^": '\\char"5E ', "~": r"\sim"})   # 글자 조각 안 ^ ~ 가 LaTeX 문법이 되지 않게
FUNCS = {"lim", "log", "ln", "sin", "cos", "tan", "sec", "csc", "cot", "max", "min", "exp",
         "det", "gcd", "sinh", "cosh", "tanh", "arcsin", "arccos", "arctan", "lg", "sup", "inf"}
NARY = {"∑": r"\sum", "∏": r"\prod", "∐": r"\coprod", "∫": r"\int", "∬": r"\iint",
        "∭": r"\iiint", "∮": r"\oint", "⋃": r"\bigcup", "⋂": r"\bigcap"}
ACCENT = {"̂": r"\hat", "̃": r"\tilde", "̄": r"\bar", "̅": r"\overline",
          "⃗": r"\vec", "̇": r"\dot", "̈": r"\ddot", "̌": r"\check",
          "́": r"\acute", "̀": r"\grave", "̆": r"\breve", "^": r"\hat",
          "~": r"\tilde", "¯": r"\bar", "→": r"\vec"}
DELIM = {"{": r"\{", "}": r"\}", "‖": r"\|", "⟨": r"\langle", "⟩": r"\rangle", "〈": r"\langle",
         "〉": r"\rangle", "⌊": r"\lfloor", "⌋": r"\rfloor", "⌈": r"\lceil", "⌉": r"\rceil",
         "": "."}
# m:scr 글꼴 → LaTeX (ℝ 같은 겹선체 등)
SCR = {"double-struck": r"\mathbb", "script": r"\mathcal", "fraktur": r"\mathfrak"}
# 내용만 이어 붙이는 틀
_CONTAINERS = {"oMath", "e", "num", "den", "sub", "sup", "deg", "lim", "fName", "box", "phant"}


def _pr(el, name, default=None):
    """<m:xxxPr><m:name m:val=…/> 값. 요소만 있고 val 이 없으면 'on'(OMML 켜짐 기본)."""
    pr = next((c for c in el if local_name(c).endswith("Pr")), None)
    x = child(pr, name) if pr is not None else None
    return default if x is None else attr(x, "val", "on")


def _on(el, name, default="off"):
    """켜짐/꺼짐 속성 (degHide·subHide·grow 등)."""
    return _pr(el, name, default) in ("on", "1", "true")


def _greek(ch):
    """α → \\alpha, Γ → \\Gamma, Α → A (LaTeX 에 대문자 명령이 없으면 모양이 같은 라틴 글자)."""
    name = unicodedata.name(ch, "")
    m = re.fullmatch(r"GREEK (SMALL|CAPITAL) LETTER (\w+)", name)
    if not m:
        return None
    w = m.group(2).lower().replace("lamda", "lambda")
    if m.group(1) == "SMALL":
        return "\\" + w if w != "omicron" else "o"
    return GREEK_UP.get(w)


def _arg(s):
    """첨자 밑(base)은 한 덩어리여야 한다 — ab^2 와 {ab}^2 는 다르다."""
    if re.fullmatch(r"\d+(\.\d+)?|[^\\{}\s]|\\[A-Za-z]+|\\mathrm\{[^{}]*\}", s) or one_group(s):
        return s
    return "{" + s + "}"


class _Converter:
    """<m:oMath> 아래 요소를 LaTeX 로. warns 에 경고를 모은다."""

    def __init__(self, warns):
        self.warns = warns

    def run(self, r):
        """글자 조각 m:r."""
        t = "".join(x.text or "" for x in r if local_name(x) == "t")
        rpr = child(r, "rPr")
        nor = rpr is not None and child(rpr, "nor") is not None
        plain = nor or (rpr is not None and child(rpr, "sty") is not None
                        and attr(child(rpr, "sty"), "val") in ("p", "b"))
        if any(local_name(x) == "del" for x in r.iter()):        # 변경 추적으로 지운 글
            return ""
        scr = attr(child(rpr, "scr"), "val") if rpr is not None and child(rpr, "scr") is not None else None
        if scr in SCR and t.isascii() and t.isalpha():
            return SCR[scr] + "{" + t + "}"
        if nor:                                           # 수식 안 일반 글자 (\text)
            return r"\text{" + text_escape(t) + "}"
        if plain and t in FUNCS:
            return "\\" + t
        return join_tex([self._chunk(c, plain) for c in re.findall(r"[가-힣ㄱ-ㅎㅏ-ㅣ]+|[A-Za-z]+|.", t, re.S)])

    def _chunk(self, chunk, plain):
        """글자 조각 안 한 덩어리: 한글 낱말·영문 낱말·글자 하나."""
        if re.match(r"[가-힣ㄱ-ㅎㅏ-ㅣ]", chunk):
            return r"\text{" + chunk + "}"
        if chunk.isascii() and chunk.isalpha():
            return r"\mathrm{" + chunk + "}" if plain else chunk
        if chunk in SYM:
            return SYM[chunk]
        if (g := _greek(chunk)) is not None:
            return g
        if chunk.isascii() or unicodedata.category(chunk)[0] in "NP":   # 숫자·문장부호
            return chunk
        self.warns.append(f"모르는 기호 {chunk} (U+{ord(chunk):04X}) — 그대로 둠")
        return chunk

    def body(self, el):
        return join_tex([self.conv(c) for c in el])

    def part(self, el, name):
        x = child(el, name)
        return self.body(x) if x is not None else ""

    def conv(self, el):
        n = local_name(el)
        if n.endswith("Pr"):
            return ""
        if "wordprocessingml" in el.tag:                  # 수식 안 Word 요소: 책갈피·교정 표시 등
            return self.body(el) if n == "ins" else ""
        if n == "r":
            return self.run(el)
        if n in _CONTAINERS:
            return self.body(el)
        handler = _ELEMENTS.get(n)
        if handler is not None:
            return handler(self, el)
        self.warns.append(f"모르는 수식 요소 {n} — 내용만 둠")
        return self.body(el)

    def _script(self, el, op, name):
        """밑 e 에 첨자 op{name} (sSup·sSub·limLow·limUpp)."""
        return _arg(self.part(el, "e")) + op + "{" + self.part(el, name) + "}"

    def _sub_sup(self, el):
        """아래·위 첨자를 함께 단 밑 (sSubSup)."""
        return _arg(self.part(el, "e")) + "_{" + self.part(el, "sub") + "}^{" + self.part(el, "sup") + "}"

    def _pre(self, el):
        """밑 앞에 붙는 첨자 (sPre)."""
        return "{}_{" + self.part(el, "sub") + "}^{" + self.part(el, "sup") + "}" + self.part(el, "e")

    def _frac(self, el):
        num, den = self.part(el, "num"), self.part(el, "den")
        kind = _pr(el, "type", "bar")
        if kind == "lin":
            return _arg(num) + "/" + _arg(den)
        if kind == "noBar":
            return r"\genfrac{}{}{0pt}{}{" + num + "}{" + den + "}"
        return r"\frac{" + num + "}{" + den + "}"

    def _rad(self, el):
        deg = self.part(el, "deg")
        if _on(el, "degHide") or not deg:
            return r"\sqrt{" + self.part(el, "e") + "}"
        return r"\sqrt[" + deg + "]{" + self.part(el, "e") + "}"

    def _delim(self, el):
        """괄호 m:d — 칸(e)마다 구분 기호 sepChr, grow 면 \\left·\\right."""
        beg, end = _pr(el, "begChr", "("), _pr(el, "endChr", ")")
        sep = _pr(el, "sepChr", "|")
        items = [self.body(e) for e in el if local_name(e) == "e"]
        grow = _on(el, "grow", "on")
        sep_tex = "" if not sep else (r"\middle" if grow and sep in "|‖" else "") + DELIM.get(sep, sep)
        inner = sep_tex.join(items)
        if not grow:
            return join_tex([DELIM.get(beg, beg).replace(".", ""), inner, DELIM.get(end, end).replace(".", "")])
        return join_tex([r"\left" + DELIM.get(beg, beg), inner, r"\right" + DELIM.get(end, end)])

    def _nary(self, el):
        op = _pr(el, "chr", "∫")
        tex = NARY.get(op)
        if tex is None:
            self.warns.append(f"모르는 큰 연산자 {op} — 그대로 둠")
            tex = op
        if not _on(el, "subHide") and self.part(el, "sub"):
            tex += "_{" + self.part(el, "sub") + "}"
        if not _on(el, "supHide") and self.part(el, "sup"):
            tex += "^{" + self.part(el, "sup") + "}"
        return join_tex([tex, self.part(el, "e")])

    def _bar(self, el):
        """OMML 기본 위치는 아래."""
        cmd = r"\overline" if _pr(el, "pos", "bot") == "top" else r"\underline"
        return cmd + "{" + self.part(el, "e") + "}"

    def _accent(self, el):
        ch = _pr(el, "chr", "̂")
        cmd = ACCENT.get(ch)
        if cmd is None:
            self.warns.append(f"모르는 악센트 {ch!r} — 내용만 둠")
            return self.part(el, "e")
        return cmd + "{" + self.part(el, "e") + "}"

    def _group_chr(self, el):
        """기본은 아래 중괄호 ⏟."""
        top = _pr(el, "pos", "bot") == "top"
        ch = _pr(el, "chr", "⏟")
        if ch in ("⏞", "⏟"):
            return (r"\overbrace{" if top else r"\underbrace{") + self.part(el, "e") + "}"
        return ((r"\overset{" if top else r"\underset{") + SYM.get(ch, ch) + "}{"
                + self.part(el, "e") + "}")

    def _matrix(self, el):
        rows = ["&".join(self.body(e) for e in mr if local_name(e) == "e") for mr in el if local_name(mr) == "mr"]
        return r"\begin{matrix}" + r"\\".join(rows) + r"\end{matrix}"

    def _eq_arr(self, el):
        rows = [self.body(e) for e in el if local_name(e) == "e"]
        return r"\begin{gathered}" + r"\\".join(rows) + r"\end{gathered}"


# 구조 요소 이름 → 처리 함수
_ELEMENTS = {
    "sSup": lambda c, el: c._script(el, "^", "sup"),
    "sSub": lambda c, el: c._script(el, "_", "sub"),
    "sSubSup": _Converter._sub_sup,
    "sPre": _Converter._pre,
    "f": _Converter._frac,
    "rad": _Converter._rad,
    "d": _Converter._delim,
    "nary": _Converter._nary,
    "func": lambda c, el: join_tex([c.part(el, "fName"), c.part(el, "e")]),
    "limLow": lambda c, el: c._script(el, "_", "lim"),
    "limUpp": lambda c, el: c._script(el, "^", "lim"),
    "bar": _Converter._bar,
    "acc": _Converter._accent,
    "groupChr": _Converter._group_chr,
    "borderBox": lambda c, el: r"\boxed{" + c.part(el, "e") + "}",
    "m": _Converter._matrix,
    "eqArr": _Converter._eq_arr,
}


def convert(om):
    """<m:oMath> 요소 → (latex, warns)."""
    warns = []
    tex = _Converter(warns).conv(om)
    # 조각이 나뉘어 들어온 바른 글자 이어 붙임 (\mathrm{i}\mathrm{i} → \mathrm{ii})
    return re.sub(r"(\\mathrm\{[^{}]*)\}\\mathrm\{", r"\1", tex), warns


def inline(om, notes=None):
    """<m:oMath> → 본문 글자 자리에 끼울 `$LaTeX$` (집계는 mathtex.wrap)."""
    return wrap(*convert(om), notes)

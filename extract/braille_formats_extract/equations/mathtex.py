"""수식 LaTeX 공용 — `$…$` 약속(MATH_SPAN·escape_dollar)과 hwpeq·omml 변환 도구."""
import re

from ..common import tally

# 게이트웨이 계약(korean_rbmt v1.4.2): 수식은 $…$, 본문의 진짜 $ 는 \$ (달러 점자 ⠴⠈⠎).
# 수식 덩어리 찾기는 \$ 를 구분자로 보지 않는다 — 조판·조립·점역 감싸기가 모두 이것을 쓴다.
MATH_SPAN = re.compile(r"(?<!\\)\$(?:\\.|[^$\\])*\$")


def escape_dollar(text: str) -> str:
    """원본 글의 $ → \\$. 파서가 원문 글을 읽는 자리에서만 부른다(수식 $…$ 는 그 뒤에 끼운다).
    그대로 두면 점자 ASCII 예문·가격의 $ 끼리 짝지어 사이 글이 수식 엔진으로 간다."""
    return text.replace("$", r"\$") if "$" in text else text


def wrap(latex, warns, notes=None):
    """변환 결과 → 본문 글자 자리에 끼울 `$LaTeX$`. 게이트웨이가 `$…$` 를 수학 엔진으로 보낸다.
    notes 에 변환 수와 경고를 센다 (파서 notes 와 같은 꼴). HWP·HWPX·DOCX 공용."""
    tally(notes, "수식 → $LaTeX$")
    for w in warns:
        tally(notes, f"수식 변환 경고 — {w}")
    return f"${latex}$"


def join_tex(parts):
    """LaTeX 조각을 붙이되 명령어 뒤에 글자가 오면 한 칸 (\\to x). hwpeq·omml 공용."""
    s = ""
    for p in parts:
        if re.search(r"\\[A-Za-z]+$", s) and re.match(r"[A-Za-z0-9]", p):
            s += " "
        s += p
    return s


def one_group(s):
    """s 전체가 {…} 하나 또는 \\left…\\right… 짝 하나인가 ({a}{b}, {a}^{2} 는 아님)."""
    if s.startswith("{"):
        depth, esc = 0, False
        for i, ch in enumerate(s):
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i == len(s) - 1
        return False
    if s.startswith(r"\left"):
        depth = 0
        for m in re.finditer(r"\\(left|right)(?![A-Za-z])", s):
            depth += 1 if m.group(1) == "left" else -1
            if depth == 0:
                return re.fullmatch(r"\\right(\\[A-Za-z]+|\\.|.)", s[m.start():]) is not None
    return False


# 대문자 그리스 문자 → LaTeX (hwpeq·omml 공용). LaTeX 에 대문자 명령이 없는 것은 라틴 대문자와 모양이 같다 (ALPHA → A)
GREEK_UP = {**{g: "\\" + g.capitalize() for g in ("gamma", "delta", "theta", "lambda", "xi", "pi",
                                                   "sigma", "upsilon", "phi", "psi", "omega")},
            "alpha": "A", "beta": "B", "epsilon": "E", "zeta": "Z", "eta": "H", "iota": "I",
            "kappa": "K", "mu": "M", "nu": "N", "omicron": "O", "rho": "P", "tau": "T", "chi": "X"}


_TEXT_ESC = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "%": r"\%", "&": r"\&",
             "#": r"\#", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}


def text_escape(s):
    """\\text{…} 안에 넣을 글 — LaTeX 특수 문자를 글자로."""
    return "".join(_TEXT_ESC.get(c, c) for c in s)


__all__ = ["MATH_SPAN", "escape_dollar", "wrap", "join_tex", "one_group", "GREEK_UP", "text_escape"]

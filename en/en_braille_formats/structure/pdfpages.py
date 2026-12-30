"""[층 5] 인쇄 PDF 대조로 원본 쪽 경계 찾기, 문단 분할(cont·join). 할 일 4-2 (2차 기획서 4.7).

구조는 원고(DOCX)에서, 원본 쪽 경계는 같은 원고의 인쇄 PDF에서 얻는다.
1. PDF 쪽마다 글을 뽑고 머리말·꼬리말(여러 쪽에 되풀이되는 위·아래 줄)과 쪽 번호 줄을 걷는다(R01-013).
   쪽 번호 줄(숫자만, 또는 여러 쪽에 되풀이되는 꾸민 꼴 `- 3 -`·`Page 3 of 10` …)의 번호는 원본 쪽 번호로 쓴다.
   하나도 읽지 못해 세어서 붙이면 PAGE_COUNT_MISMATCH로 묻는다(12-23 W45).
2. 각주 글은 인쇄본에서 쪽 아래에 있으므로 쪽 글에서 빼고, 그 쪽에 각주를 둔다(R16-012).
3. IR 본문 글(각주 제외)과 PDF 쪽 글을 같은 방식(글자·숫자만 소문자)으로 정규화해, 각 쪽 첫머리 글을
   IR 글에서 차례로 찾는다. 찾은 자리가 단락 안이면 단락을 나눠 cont 단락을 만든다.
   낱말 경계면 join="space", 낱말 안이면 join="none"(인쇄본대로 나눔, R01-091).
4. 찾지 못한 쪽, Word 쪽 수와 PDF 쪽 수가 다른 경우는 PAGE_COUNT_MISMATCH로 묻는다.
PDF 글은 pypdfium2(Apache-2.0 / BSD-3, PDFium BSD-3 — extract · ko와 같음)로 읽는다. 대조 함수(place_pages)는 쪽 글 목록만 받으므로 PDF 없이 시험한다.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

from .. import ir

Alert = tuple[str, str, tuple[str, ...], str]          # (코드, 위치, 규칙, 설명) — api가 Alerts에 넣는다

_NUM_LINE = re.compile(r"^\s*(\d{1,4}|[ivxlcdm]{1,8})\s*$", re.I)
# 꾸민 쪽 번호 (12-23 W45): 숫자 앞뒤 줄표, 괄호, Page·p.(뒤 of N·문서 이름), N of M, 「| 문서 이름」, 「문서 이름 N」.
# 로마 숫자는 바른 꼴만. 어느 꼴이든 여러 쪽에 되풀이되고 쪽마다 번호가 달라야 쪽 번호로 읽는다(strip_furniture).
_ROMAN = r"m{0,4}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})"
_N = rf"(?P<n>\d{{1,4}}|(?=[ivxlcdm]){_ROMAN})"
_SEP = r"[|•·]"
_FORMS = [re.compile(p, re.I) for p in (
    rf"[-–—]\s*{_N}\s*[-–—]",                         # - 3 -, — 3 —
    rf"\[\s*{_N}\s*\]", rf"\(\s*{_N}\s*\)",          # [3], (3)
    rf"(?:page|pg\.?|p\.)\s*{_N}(?:\s*(?:of|/)\s*\d+)?(?:\s+\S.*)?",  # Page 3, p. 3, Page 3 of 10 문서 이름
    rf"{_N}\s*(?:of|/)\s*\d+",                         # 3 of 10
    rf"{_N}\s*{_SEP}\s*\S.*", rf".*\S\s*{_SEP}\s*{_N}",   # 3 | Annual Report, Annual Report | 3
    rf".*\S\s+(?:page|pg\.?|p\.)\s*{_N}(?:\s*(?:of|/)\s*\d+)?(?:\s+\S.*)?",   # 문서 이름 Page 3 of 27 (12-28 W23)
    rf".*\S\s+{_N}\s*(?:of|/)\s*\d+",              # 문서 이름 3 of 27
    rf".*[^\W\d_].*(?<!\bof)(?<!/)\s{_N}",           # 법령 머리말 「Workplace Gender Equality Act 2012 i」(「of 27」의 27은 아님)
)]
_ROMAN_ONLY = re.compile(rf"(?=[ivxlcdm]){_ROMAN}", re.I)
_EDGE_FORMS = 6                                       # 꾸민 쪽 번호는 되풀이로 거르므로 위·아래 6줄까지(머리말 4줄 법령, 12-28 W23)
_OPENERS = "“‘\"'([{«"                                # 새 쪽 첫 낱말 앞에 붙은 여는 부호는 새 쪽으로
_EDGE = 3                                             # 머리말·꼬리말을 찾을 위·아래 줄 수
_ANCHORS = (32, 20, 14)
_OFFSETS = (0, 12, 24, 48, 96, 160)


_PDFIUM_TEXT = str.maketrans({"\r": None, "\ufffe": "-\n", "\x02": "-\n"})


def read_pdf_pages(path: str | Path) -> list[str]:
    """인쇄 PDF → 쪽마다 글 (pypdfium2 — extract · ko와 같은 라이브러리, 12-28 검토 의견 1).

    PDFium은 줄 끝을 \\r\\n으로, 줄 끝에서 나눈 낱말의 하이픈을 U+FFFE(옛 판은 U+0002)로 준다. 앞의 것은 \\n으로,
    뒤의 것은 「하이픈 + 줄바꿈」으로 바꿔 전에 쓰던 pypdf와 같은 꼴로 맞춘다. 없거나 읽지 못하면 원인을 말하는
    ValueError (12-17 7차 R2).
    """
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(path))
    except Exception as e:
        raise ValueError(f"인쇄 PDF 읽기 실패 ({Path(path).name}): {type(e).__name__}: {e}") from e
    try:
        out = []
        for i in range(len(doc)):
            page = doc[i]
            tp = page.get_textpage()
            try:
                out.append(tp.get_text_range().translate(_PDFIUM_TEXT))
            finally:
                tp.close()
                page.close()
        return out
    except Exception as e:
        raise ValueError(f"인쇄 PDF 읽기 실패 ({Path(path).name}): {type(e).__name__}: {e}") from e
    finally:
        doc.close()


def _key(line: str) -> str:
    """머리말·꼬리말 비교용: 숫자는 쪽마다 바뀌므로 #로(쪽 번호·인쇄소 꼬리표의 날짜)."""
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line).strip().lower())


def _decorated(line: str) -> tuple[str, str] | None:
    """꾸민 쪽 번호 줄이면 (꼴, 번호). 꼴은 번호 자리를 #로 바꾼 머리말·꼬리말 열쇠 (12-23 W45)."""
    s = line.strip()
    for pat in _FORMS:
        m = pat.fullmatch(s)
        if m:
            return _key(s[:m.start("n")] + "#" + s[m.end("n"):]), m.group("n")
    return None


def _roman_value(x: str) -> int | None:
    """바른 로마 숫자면 값, 아니면 None (`Did`·`Civil`·`Mix`처럼 글자만 로마 숫자인 낱말을 거름)."""
    if not x or not _ROMAN_ONLY.fullmatch(x):
        return None
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    t = [vals[c] for c in x.lower()]
    return sum(-v if k + 1 < len(t) and v < t[k + 1] else v for k, v in enumerate(t))


def _number_like(t: str) -> bool:
    """숫자, 또는 대소문자가 한결같은 바른 로마 숫자(`iv`·`IV`) — `Did`·`Mix` 같은 낱말은 아님."""
    return t.isdigit() or (_roman_value(t) is not None and (t.islower() or t.isupper()))


def _accept_bare(cands: list[list[tuple[int, str]]]) -> dict[int, tuple[int, str]]:
    """숫자만 있는 줄 후보(쪽마다 [(줄, 글)]) 가운데 쪽 번호로 받을 것 → {쪽: (줄, 글)} (12-28 W23·W31).

    숫자만 있는 줄은 되풀이로 거를 수 없으므로(쪽마다 다름) 앞뒤 쪽과 이어질 때만 쪽 번호로 본다:
    아라비아 숫자는 「번호 − 쪽 순서」가 같은 후보가 다른 쪽에도 있거나, 받은 앞뒤 번호 사이에 3 이하로 들어갈 때,
    로마 숫자는 바른 꼴이고 받은 첫 아라비아 숫자 쪽보다 앞이며, 같은 셈의 후보가 다른 쪽에도 있거나 소문자로 첫 쪽부터 센 값일 때.
    로마 숫자 머리말 바로 뒤 아라비아 숫자는 혼자여도 본문 첫머리(1 …)로 받는다.
    장 제목 `II`·`1939`, 쪽 첫 낱말 `Did`처럼 한 번 나온 숫자 줄은 본문에 남긴다. 한 쪽짜리 PDF는 거를 것이 없어 그대로 받는다.
    """
    if len(cands) == 1:
        return {0: cands[0][0]} if cands[0] else {}
    arab: dict[int, list[tuple[int, int, str]]] = {}      # 셈(번호 − 쪽) → [(쪽, 줄, 글)]
    rom: dict[int, list[tuple[int, int, str]]] = {}
    for pi, cs in enumerate(cands):
        for li, t in cs:
            if t.isdigit():
                arab.setdefault(int(t) - pi, []).append((pi, li, t))
            elif _number_like(t) and (v := _roman_value(t)) is not None:
                rom.setdefault(v - pi, []).append((pi, li, t))
    got: dict[int, tuple[int, str]] = {}
    for grp in arab.values():
        if len({pi for pi, _, _ in grp}) >= 2:
            for pi, li, t in grp:
                got.setdefault(pi, (li, t))
    for grp in arab.values():                          # 혼자인 후보: 받은 앞뒤 번호 사이에 들어가면(쪽 건너뜀)
        for pi, li, t in grp:
            if pi in got:
                continue
            prev = max((q for q in got if q < pi and got[q][1].isdigit()), default=None)
            nxt = min((q for q in got if q > pi and got[q][1].isdigit()), default=None)
            v = int(t)
            ok_prev = prev is not None and 0 < v - int(got[prev][1]) <= (pi - prev) + 3
            ok_next = nxt is not None and 0 < int(got[nxt][1]) - v <= (nxt - pi) + 3
            if (ok_prev and (nxt is None or ok_next)) or (ok_next and prev is None):
                got[pi] = (li, t)
    if not any(t.isdigit() for _, t in got.values()):   # 아라비아 번호가 하나만 찍힌 짧은 글(§1.11.5 b, R01-105):
        lone = [(pi, li, t) for grp in arab.values() for pi, li, t in grp   # 쪽 순서보다 크고 쪽 수에 견줄 만한 값이면 받는다
                if int(t) > pi and int(t) <= 2 * len(cands) + 20]          # — 연도(2012·1939)는 아님(12-28 W23)
        if len(lone) == 1:
            pi, li, t = lone[0]
            got[pi] = (li, t)
    first_arab = min((q for q in got if got[q][1].isdigit()), default=len(cands))
    for grp in rom.values():
        pis = {pi for pi, _, _ in grp if pi < first_arab}
        if len(pis) >= 2:
            for pi, li, t in grp:
                if pi < first_arab:
                    got.setdefault(pi, (li, t))
    for v0, grp in rom.items():                        # 혼자인 앞쪽 로마 숫자: 소문자이고 첫 쪽부터 센 값(표제지 + ii)
        for pi, li, t in grp:
            if v0 == 1 and t.islower() and pi < first_arab:
                got.setdefault(pi, (li, t))
    for grp in arab.values():                          # 로마 숫자 머리말 뒤 본문 1쪽부터(혼자여도)
        for pi, li, t in grp:
            prev = max((q for q in got if q < pi), default=None)
            if pi not in got and prev is not None and not got[prev][1].isdigit() and 1 <= int(t) <= pi - prev:
                got[pi] = (li, t)
    return got


def strip_furniture(pages: list[str], body_lines: set[str] | frozenset[str] = frozenset(),
                    body_text: str = "", body_heads: frozenset[str] = frozenset()) -> tuple[list[str], list[str | None]]:
    """쪽 글에서 머리말·꼬리말과 쪽 번호 줄을 걷는다 (R01-013). (걷은 글, 쪽마다 찾은 쪽 번호).

    쪽 번호는 여러 쪽에 되풀이되는 꾸민 꼴(`- 3 -`, `[3]`, `Page 3 of 10`, `3 | 문서 이름` …)의 번호이거나
    (§1.11.1·§1.1.11, 12-23 W45 — 꾸밈은 꼬리말로 보고 번호만, 사용자 결정), 앞뒤 쪽과 이어지는 숫자만 있는 줄이다
    (12-28 W23 — 장 제목 `II`·연도 `1939`는 쪽 번호가 아니라 본문). 한 쪽에만 있는 꼴(`(3)` 조항 번호 등)은 읽지 않는다.
    body_lines: 원고(DOCX) 본문에 단락·제목 하나로 있는 글 — 숫자만 있는 줄이 이것과 같으면 쪽 번호 후보가 아니다
    (쪽 번호는 원고 본문에 없고 꼬리말 필드에 있다).

    꾸민 쪽 번호 꼴에 맞아도 원고 본문 줄이면 쪽 번호가 아니다 — 아래처럼 옆 줄과 이어지거나, 원고의 짧은 제목·단락
    하나와 같은 줄(body_heads, 정규화 글: 장 제목과 같은 머리말 `Lesson 3`).
    머리말·꼬리말 줄(12-28 W15 2단계·W12): 쪽 가장자리(위·아래 3줄)에 되풀이되는 줄 — 전체 쪽의 60% 이상, 또는
    홀수 쪽·짝수 쪽 따로 60% 이상(홀수·짝수 머리말), 또는 잇단 3쪽 이상(장마다 바뀌는 머리말). 다만 원고 본문에 있는
    줄은 걷지 않는다: body_text(원고 본문 정규화 글)에 그 줄과 바로 옆 줄이 이어져 있으면 본문이다 — 쪽마다 같은 꼴의
    제목(`Lesson 1`·`Lesson 2`)·후렴, 머리말과 같은 글의 본문 제목. 머리말은 옆 줄(본문 가운데)과 원고에서 이어지지 않는다.
    """
    lines = [[ln for ln in p.splitlines()] for p in pages]

    def near(ls, k):
        nonblank = [i for i, ln in enumerate(ls) if ln.strip()]
        return set(nonblank[:k] + nonblank[-k:])

    edge, forms, values = Counter(), Counter(), {}
    keys_of: list[set[str]] = []                       # 쪽마다 가장자리 줄 열쇠
    for ls in lines:
        nr = near(ls, _EDGE)
        keys_of.append({_key(ls[i]) for i in nr if not _NUM_LINE.match(ls[i])})
        edge.update(keys_of[-1])
        found = dict(d for i in sorted(near(ls, _EDGE_FORMS), reverse=True)
                     if (d := _decorated(ls[i])) and not _is_body(ls, i, body_text, body_heads))   # 본문 제목 `Lesson 2`는 쪽 번호 아님
        forms.update(found.keys())
        for k, n in found.items():
            values.setdefault(k, set()).add(n.lower())
    need = max(2, (len(pages) * 3 + 4) // 5)          # 60% 이상 쪽에 되풀이
    furniture = {k for k, c in edge.items() if c >= need and k} | _parity_or_run_keys(keys_of)
    numbered = {k for k, c in forms.items() if c >= need and len(values[k]) > 1}   # 모든 쪽 같은 숫자(연도)는 아님

    strong: list[tuple[int, str] | None] = []          # 쪽마다 꾸민 쪽 번호 (줄, 번호)
    bare: list[list[tuple[int, str]]] = []             # 쪽마다 숫자만 있는 줄 후보
    for ls in lines:
        n3, n6 = near(ls, _EDGE), near(ls, _EDGE_FORMS)
        st = None
        for i in sorted(n6):
            d = _decorated(ls[i])
            if d and d[0] in numbered and not _is_body(ls, i, body_text, body_heads):
                st = st or (i, d[1])
        strong.append(st)
        bare.append([(i, m.group(1)) for i in sorted(n3)
                     if (m := _NUM_LINE.match(ls[i])) and m.group(1) not in body_lines])   # 대소문자 그대로(쪽 ii ≠ 장 II)
    accepted = _accept_bare([[] if st else bs for st, bs in zip(strong, bare)])

    out, nums = [], []
    for pi, ls in enumerate(lines):
        n3, n6 = near(ls, _EDGE), near(ls, _EDGE_FORMS)
        num = strong[pi][1] if strong[pi] else (accepted[pi][1] if pi in accepted else None)
        num_line = accepted.get(pi, (None,))[0]
        keep = []
        for i, ln in enumerate(ls):
            d = _decorated(ln) if i in n6 else None
            if d and d[0] in numbered and not _is_body(ls, i, body_text, body_heads):
                continue
            if i in n3 and _key(ln) in furniture and not _in_body(ls, i, body_text):
                continue
            if i == num_line or (i in n3 and (m := _NUM_LINE.match(ln)) and _number_like(m.group(1))
                                 and m.group(1) not in body_lines):
                continue                              # 쪽 번호로 받지 않은 숫자 줄도 원고 본문 줄이 아니면 걷는다(전처럼)
            keep.append(ln)
        out.append("\n".join(keep).strip())
        nums.append(num)
    return out, nums


def _parity_or_run_keys(keys_of: list[set[str]]) -> set[str]:
    """홀수 쪽끼리·짝수 쪽끼리 60% 이상, 또는 잇단 3쪽 이상 가장자리에 되풀이되는 줄 열쇠 (12-28 W15 2단계).

    홀수·짝수 쪽 머리말(책 제목 / 장 제목)은 전체로는 50%라 60%에 못 미치고, 장 제목 머리말은 그 장의 쪽에만 나온다."""
    found: set[str] = set()
    if len(keys_of) >= 4:
        for par in (0, 1):
            group = keys_of[par::2]
            need = max(2, (len(group) * 3 + 4) // 5)
            found |= {k for k, c in Counter(k for ks in group for k in ks).items() if c >= need and k}
    run: Counter = Counter()
    for ks in keys_of:
        run = Counter({k: run[k] + 1 for k in ks if k})
        found |= {k for k, c in run.items() if c >= 3}
    return found


def _is_body(ls: list[str], i: int, body_text: str, body_heads: frozenset[str]) -> bool:
    """꾸민 쪽 번호 꼴의 줄이 원고 본문인가: 옆 줄과 원고에서 이어지거나(_in_body), 원고의 짧은 제목·단락과 같다 (12-28 W12)."""
    return _in_body(ls, i, body_text) or _norm(ls[i]) in body_heads


def _in_body(ls: list[str], i: int, body_text: str) -> bool:
    """가장자리 줄 ls[i]가 원고 본문인가: 그 줄과 바로 옆 줄(다음 줄, 없으면 앞 줄)이 원고 본문 글에 이어져 있다 (12-28 W12).
    옆 줄이 없거나 원고 글을 모르면 아니다(전처럼 걷음). 글자가 셋보다 적은 줄(`- 3 -`, `1946`)은 우연히 이어 보일 수
    있어 이것으로 가리지 않는다 — 숫자 줄은 body_lines 로 따로 가린다."""
    line = _norm(ls[i])
    if not body_text or sum(c.isalpha() for c in line) < 3:
        return False
    nxt = next((_norm(x) for x in ls[i + 1:] if _norm(x)), "")
    if nxt:
        return (line + nxt[:16]) in body_text
    prv = next((_norm(x) for x in reversed(ls[:i]) if _norm(x)), "")
    return bool(prv) and (prv[-16:] + line) in body_text


def _norm(s: str) -> str:
    """대조용 글: NFKC 뒤 글자·숫자만 소문자로."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", s).lower() if ch.isalnum())


_GREEK = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau "
          "upsilon phi chi psi omega").split()


def _greek(name: str) -> str | None:
    """LaTeX 그리스 문자 명령 이름 → 인쇄 글자 (`beta` → β, `Gamma` → Γ, `varphi` → φ)."""
    base = name[3:] if name.startswith("var") else name
    if base.lower() not in _GREEK:
        return None
    case = "CAPITAL" if base[0].isupper() else "SMALL"
    return unicodedata.lookup(f"GREEK {case} LETTER {base.upper().replace('LAMBDA', 'LAMDA')}")


# 인쇄본에 글자 그대로 찍히는 연산자 이름 (sin x, log n …)
_OPERATOR_NAMES = set("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth log ln lg exp lim limsup "
                      "liminf max min sup inf det dim gcd deg arg ker hom Pr mod bmod pmod".split())
_COMMAND = re.compile(r"\\([A-Za-z]+)")


def _print_chars(seg: str) -> list[tuple[int, str]]:
    """IR 글 → 인쇄본에 보이는 글자와 그 원래 자리 (12-17 6차 P).

    수식 구간은 LaTeX 소스가 아니라 인쇄된 모양으로: 구간 표시 `\\(` `\\)`와 명령 이름은 빼고, 그리스 문자 명령은
    그 글자로, 연산자 이름(sin·log …)은 글자 그대로. 명령에서 나온 첫 글자의 자리는 역빗금 자리 — 쪽 경계가
    명령 이름 가운데로 가지 않게 한다 (§1.10.1·R01-091 인쇄본 자리).
    """
    spans = ir.math_spans(seg) or []
    out: list[tuple[int, str]] = []
    prev = 0
    for a, b in spans + [(len(seg), len(seg))]:
        out += [(o, seg[o]) for o in range(prev, a)]
        i, end = a + 2, b - 2
        while i < end:
            m = _COMMAND.match(seg, i)
            if m:
                name = m.group(1)
                g = _greek(name)
                if g:
                    out.append((i, g))
                elif name in _OPERATOR_NAMES:
                    out += [(i if k == 0 else i + 1 + k, c) for k, c in enumerate(name)]
                i = m.end()
            elif seg[i] == "\\":
                i += 2                                     # \\ \{ \, 같은 기호 명령
            else:
                out.append((i, seg[i]))
                i += 1
        prev = b
    return out


def _norm_ir(s: str) -> str:
    """IR 글의 대조용 글: 인쇄된 모양(_print_chars)을 _norm처럼."""
    return "".join(c for _, ch in _print_chars(s) for c in unicodedata.normalize("NFKC", ch).lower() if c.isalnum())


def _segments(node: dict) -> list[str]:
    """IR 노드에서 PDF 쪽 글과 대조할 글 조각들 (단락·제목은 글, 목록은 항목마다, 표는 칸 글)."""
    t = node["type"]
    if t in ("para", "heading"):
        return [node.get("text", "")]
    if t == "list":
        return [it.get("text", "") for it in node.get("items", [])]
    if t == "table":
        return [" ".join(node.get("cells", []))]
    return []


def _stream(nodes: list[dict]) -> tuple[str, list[tuple[int, int, int]]]:
    """본문 노드 → 정규화 글과 글자마다 (노드 번호, 조각 번호, 원래 글 자리)."""
    chars, owner = [], []
    for i, node in enumerate(nodes):
        for s, seg in enumerate(_segments(node)):
            for o, ch in _print_chars(seg):
                for c in unicodedata.normalize("NFKC", ch).lower():
                    if c.isalnum():
                        chars.append(c)
                        owner.append((i, s, o))
    return "".join(chars), owner


def _candidates(S: str, page: str) -> list[int]:
    """쪽 글이 원고 글 S에서 시작할 수 있는 자리들. 첫머리 말고도 조금 뒤 글로 찾아(그림 속 글·순서 다른 글),
    찾은 자리에서 쪽 글과 같은 글자만큼 앞으로 넓힌다. 고르는 일은 _chain이 한다."""
    out: set[int] = set()
    for off in _OFFSETS:
        if off >= len(page):
            break
        for n in _ANCHORS:
            a = page[off:off + n]
            whole = off == 0 and len(a) == len(page)      # 아주 짧은 쪽은 쪽 글 전체로
            if (len(a) < 6 and not whole) or (len(a) < n and off + len(a) < len(page)):
                continue
            hits, at = [], S.find(a)
            while at != -1 and len(hits) < 8:
                hits.append(at)
                at = S.find(a, at + 1)
            if n < _ANCHORS[0]:                           # 짧은 글로 찾은 자리는 뒤로도 긴 글만큼 맞아야 (12-28 검토 의견 1)
                hits = [h for h in hits if _agrees(S, h, page, off)]
            for h in hits:
                k = 0
                while k < off and h - k > 0 and S[h - k - 1] == page[off - k - 1]:
                    k += 1
                out.add(h - k)
            if hits:
                break                                     # 이 자리에서는 가장 긴 글로 찾은 것만
    if not out and len(page) >= 8:                        # 짧은 쪽이 원고에 없는 글(본문으로 남긴 장 제목 머리말 `III`)로
        for n in _ANCHORS:                                # 시작해 앞에서 못 찾으면 끝 글로 (12-28 W23 뒤 정리)
            a = page[-n:]
            if len(a) < 8:
                continue
            off, at = len(page) - len(a), S.find(a)
            while at != -1 and len(out) < 8:
                k = 0
                while k < off and at - k > 0 and S[at - k - 1] == page[off - k - 1]:
                    k += 1
                out.add(at - k)
                at = S.find(a, at + 1)
            if out:
                break
    return sorted(out)


def _agrees(S: str, h: int, page: str, off: int) -> bool:
    """짧은 글로 찾은 자리 S[h]가 쪽 글 page[off]와 앞뒤로 이어 맞는 글이 가장 긴 찾기 글(_ANCHORS[0])만큼 되는가
    (쪽 글이 그보다 짧으면 쪽 글 길이만큼).

    짧은 글(14·20자)은 되풀이되는 구절(그림책의 「It's okay even if you can't see」)에 잘못 걸린다. 앞뒤 어느 쪽으로도
    원고와 이어지지 않으면 그 자리는 버린다. 그림 속 글(간판)이 끼어 한쪽에서 끊겨도 다른 쪽으로 이어지면 남는다
    (12-28: 인쇄 PDF를 pypdfium2로 읽자 판권 쪽이 본문 구절에 걸림).
    """
    fwd = 0
    while h + fwd < len(S) and off + fwd < len(page) and S[h + fwd] == page[off + fwd]:
        fwd += 1
    back = 0
    while back < off and back < h and S[h - back - 1] == page[off - back - 1]:
        back += 1
    return back + fwd >= min(_ANCHORS[0], len(page), len(S))


def _chain(cands: dict[int, list[int]], P: list[str]) -> dict[int, int]:
    """쪽마다 후보 자리 가운데, 쪽 순서와 글 순서가 함께 커지는 가장 긴 사슬을 고른다.
    길이가 같으면 앞 쪽 글 길이만큼 떨어진 자리(기대 자리)에 가까운 것."""
    items = sorted((pi, pos) for pi, ps in cands.items() for pos in ps)
    best: list[tuple[int, int, int]] = []           # (사슬 길이, -어긋남, 앞 항목)
    for j, (pi, pos) in enumerate(items):
        cur = (1, 0, -1)
        for i in range(j):
            qi, qpos = items[i]
            if qi < pi and qpos < pos:
                L, cost, _ = best[i]
                gap = abs(pos - (qpos + len(P[qi])))
                cand = (L + 1, cost - gap, i)
                if cand[:2] > cur[:2]:
                    cur = cand
        best.append(cur)
    if not items:
        return {}
    j = max(range(len(items)), key=lambda k: best[k][:2])
    out = {}
    while j != -1:
        out[items[j][0]] = items[j][1]
        j = best[j][2]
    return out


def _cut(text: str, o: int) -> tuple[int, str] | None:
    """원래 글 자리 o(새 쪽 첫 글자) → (자르는 자리, join). 단락 첫머리면 None."""
    j = o
    k = o                                             # 새 쪽 첫 낱말에 붙은 기호 묶음(`—and`, `$5`, `…and`, `£20`)
    while k > 0 and not text[k - 1].isspace() and not text[k - 1].isalnum():
        k -= 1
    if k < o and (k == 0 or text[k - 1].isspace()):  # 빈칸·단락 첫머리 뒤에서 시작하면 묶음째 새 쪽으로 (12-28 W41)
        j = k
    while j > 0 and text[j - 1] in _OPENERS:
        j -= 1
    if not text[:j].strip() or not any(ch.isalnum() for ch in text[:o]):
        return None                                   # 단락 첫머리가 기호뿐(`- the …`)이어도 단락째 새 쪽 (12-28 W41)
    if text[j - 1].isspace():
        return j, "space"
    return j, "none"


def place_pages(data: dict, pages: list[str], *, expected: int | None = None) -> tuple[dict, list[Alert]]:
    """IR(쪽 노드는 무시)과 인쇄 PDF 쪽 글로 원본 쪽 경계를 넣은 새 IR을 만든다 (2차 기획서 4.7).

    순서: 노드 가르기 → 각주 쪽 찾기 → 쪽 첫머리 자리 → 쪽 번호 → 노드 자르기 → 각주 놓기.
    """
    alerts: list[Alert] = []
    body = _unbox(data.get("body", []))           # 상자 안 글도 쪽 글과 대조한다 (12-29, 끝에서 다시 묶음)
    notes, main, main_of = _split_nodes([n for n in body if n.get("type") != "page"])
    S, owner = _stream(main)
    texts, nums = strip_furniture(pages, frozenset(seg.strip() for n in body for seg in _segments(n)
                                                   if _NUM_LINE.match(seg)),
                                  S + "".join(_norm(n.get("text", "")) for _, n in notes),
                                  frozenset(_norm(seg) for n in main for seg in _segments(n) if len(seg) <= 80))
    first_n = next((n.get("n") for n in body if n.get("type") == "page"), None) or "1"

    P = [_norm(t) for t in texts]
    _check_text_layer(P, len(pages), alerts)
    note_page = _find_note_pages(P, notes)
    starts = _page_starts(S, P, alerts)
    if expected is not None and expected != len(pages):
        alerts.append(("PAGE_COUNT_MISMATCH", "문서 전체", ("R01-092",),
                       f"원고 쪽 수({expected})와 인쇄 PDF 쪽 수({len(pages)})가 다름"))
    labels = _page_labels(nums, len(P), first_n)
    alerts.extend(_skipped_numbers(nums))
    if len(pages) > 1 and not any(nums) and not any(a[1] == "문서 전체" and "글 층" in a[3] for a in alerts):
        alerts.append(("PAGE_COUNT_MISMATCH", "문서 전체", ("R01-092",),
                       f"인쇄 PDF에서 쪽 번호를 읽지 못해 원고 첫 쪽 번호({first_n})부터 하나씩 셈 — 인쇄본과 대조 필요"))

    made: dict[int, int] = {}
    out = _cut_nodes(main, starts, owner, len(S), labels, made)
    _breaks_to_page_start(out, texts, made)
    _insert_notes(out, notes, note_page, main_of, labels, len(P))
    result = [n for n, _ in out]
    body = _order_notes(result, [n for _, n in notes])                   # 같은 자리 각주는 원고 순서대로
    return {**data, "body": _rebox(body)}, alerts


_OPEN, _CLOSE = "_box_open", "_box_close"       # 펴 둔 상자의 앞뒤 표지 (place_pages 안에서만)


def _unbox(body: list[dict]) -> list[dict]:
    """상자를 펴서 안의 노드를 본문 차례에 둔다. 상자 자리는 표지 노드로 남긴다 — 표지에는 대조할 글이 없어 쪽 경계는
    글 노드에만 붙고, 상자 첫 글 앞에서 쪽이 바뀌면 page 노드가 상자 안 맨 앞에 온다(ir.validate가 상자 밖으로 뺌)."""
    out: list[dict] = []
    for n in body:
        if n.get("type") == "box":
            out += [{"type": _OPEN}, *_unbox(n.get("children", [])), {"type": _CLOSE}]
        else:
            out.append(n)
    return out


def _rebox(nodes: list[dict]) -> list[dict]:
    """_unbox의 표지로 상자를 다시 묶는다."""
    root: list[dict] = []
    stack = [root]
    for n in nodes:
        t = n.get("type")
        if t == _OPEN:
            kids: list[dict] = []
            stack[-1].append({"type": "box", "children": kids})
            stack.append(kids)
        elif t == _CLOSE:
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].append(n)
    return root


def _split_nodes(nodes: list[dict]) -> tuple[list[tuple[int, dict]], list[dict], dict[int, int]]:
    """쪽 노드를 뺀 노드 → (각주 목록, 본문 노드, 각주 → 바로 앞 본문 노드 번호(main 기준, 없으면 -1))."""
    notes = [(i, n) for i, n in enumerate(nodes) if n["type"] == "footnote"]
    main = [n for n in nodes if n["type"] != "footnote"]
    main_of = {}
    k = -1
    for n in nodes:
        if n["type"] == "footnote":
            main_of[id(n)] = k
        else:
            k += 1
    return notes, main, main_of


def _check_text_layer(P: list[str], n_pages: int, alerts: list[Alert]) -> None:
    """글 층 없는 PDF(스캔본): 글이 읽히는 쪽이 절반보다 적으면 PAGE_COUNT_MISMATCH (12-17 P1, R01-092)."""
    with_text = sum(1 for t in P if t)
    if n_pages and with_text * 2 < n_pages:
        alerts.append(("PAGE_COUNT_MISMATCH", "문서 전체", ("R01-092",),
                       f"인쇄 PDF {n_pages}쪽 중 {with_text}쪽에서만 글을 읽음 — 글 층이 없는 스캔본으로 보여 "
                       "원본 쪽 경계를 정할 수 없음. 쪽 경계를 사람이 확인해야 함"))


def _find_note_pages(P: list[str], notes: list[tuple[int, dict]]) -> dict[int, int]:
    """각주 글을 쪽 글(P, 그 자리에서 고침)에서 빼고 각주가 인쇄된 쪽 번호(0부터)를 돌려준다 (R16-012)."""
    note_page: dict[int, int] = {}
    for _, note in notes:
        key = _norm_ir(note.get("text", ""))
        for pi in range(len(P)):
            if key and key in P[pi]:
                P[pi] = P[pi].replace(key, "", 1)
                note_page[id(note)] = pi
                break
    return note_page


def _align_to_previous_end(S: str, s: int, prev: str, page: str) -> int:
    """쪽 첫머리 자리 s를 앞 인쇄 쪽 글이 원고에서 끝나는 자리에 맞춘다 (12-23 W40, §1.10.1·R01-091 인쇄본 자리).

    인쇄 쪽 첫머리의 Word 자동 번호(`2. Method`의 `2.`, `9.2.3`)는 원고 글에 없다. 대조 글은 글자·숫자만 이어 붙이므로
    앞 쪽 끝 `page 12.` + 제목 `Method` = `page12method`에서 쪽 글 `2method`가 `12`의 `2`에 맞거나(숫자를 먹음),
    `Figure 33.` 뒤 `9.2.3`이 없어 거꾸로 넓히기가 `33` 가운데서 멈춘다. 앞 쪽 글의 끝이 원고에서
    s 바로 뒤(1~4자를 지나서 — 숫자, 또는 머리말 끝 글자 때문에 앞당겨진 글자 12-28 W15)거나
    s 조금 앞(쪽 글이 그 사이 글로 시작할 때)이면 그 자리로 옮긴다.
    """
    tail = prev[-16:]
    if len(tail) < 6 or S[:s].endswith(tail):
        return s
    t = s
    while t < len(S) and t - s < 4:                  # 숫자(W40)·글자(12-28 W15: 머리말 끝 글자로 앞당겨진 자리)
        t += 1
        if S[:t].endswith(tail):
            return t
    for e in range(s - 1, max(s - 9, 0) - 1, -1):
        if S[:e].endswith(tail) and page.startswith(S[e:s]):
            return e
    return s


def _page_starts(S: str, P: list[str], alerts: list[Alert]) -> list[int]:
    """쪽마다 첫머리 글이 본문 글 S의 어느 자리에서 시작하는가. 못 찾은 쪽은 알리고 다음 찾은 쪽 자리로 (R01-092)."""
    found: list[Alert] = []
    chosen = _chain({pi: _candidates(S, P[pi]) for pi in range(1, len(P)) if P[pi]}, P)
    starts: list[int | None] = [0] + [chosen.get(pi) for pi in range(1, len(P))]
    for pi in range(1, len(P)):
        prev = next((P[q] for q in range(pi - 1, -1, -1) if P[q]), "")
        if starts[pi] is not None and prev:
            starts[pi] = _align_to_previous_end(S, starts[pi], prev, P[pi])
    if P and P[0] and 0 not in _candidates(S, P[0]):
        found.append(("PAGE_COUNT_MISMATCH", "원본 쪽 1", ("R01-092",),
                      "인쇄 PDF 첫 쪽 글이 원고 첫머리와 맞지 않음 — 앞부분 쪽을 사람이 확인해야 함"))
    for pi in range(len(P) - 1, 0, -1):               # 빈 쪽·찾지 못한 쪽: 다음 찾은 쪽과 같은 자리
        if starts[pi] is None:
            if P[pi]:
                found.append(("PAGE_COUNT_MISMATCH", f"원본 쪽 {pi + 1}", ("R01-092",),
                              "인쇄 PDF 쪽 글을 원고 차례에서 찾지 못함 — 뺀 쪽(결합 번호)으로 두었으니 사람이 확인해야 함"))
            starts[pi] = next((starts[q] for q in range(pi + 1, len(P)) if starts[q] is not None), len(S))
    alerts.extend(found)
    alerts.sort(key=lambda a: int(a[1].split()[-1]) if a[1].split()[-1].isdigit() else 0)
    return starts  # type: ignore[return-value]


def _to_roman(v: int) -> str:
    out = ""
    for n, r in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
                 (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while v >= n:
            out, v = out + r, v - n
    return out


def _page_labels(nums: list[str | None], n_pages: int, first_n: str) -> list[str]:
    """쪽마다 원본 쪽 번호 (R01-092·104·105).

    인쇄된 번호는 그대로 쓴다(건너뛰어도 — 12-28 W31). 빈 쪽은 앞뒤 인쇄 번호로 채운다:
    앞뒤 번호 사이가 쪽 수와 맞으면 그 사이 값, 아니면 앞 번호에서 이어 셈(같은 종류 — 로마는 로마로).
    첫 인쇄 번호 앞 쪽은 거꾸로 세어 1 이상이면 그 값(그림에 가린 번호·인쇄되지 않은 앞쪽 번호, R01-104·105),
    1보다 작아지면(표제지 + 본문 1부터) 암시된 로마 숫자 i, ii …. 인쇄 번호가 하나도 없으면 첫 page 노드부터 하나씩.
    """
    def val(x):
        return (int(x), False) if str(x).isdigit() else ((_roman_value(str(x)), True) if _roman_value(str(x)) else None)

    known = {i: val(x) for i, x in enumerate(nums[:n_pages]) if x and val(x)}
    if not known:
        base = int(first_n) if str(first_n).isdigit() else 1
        return [str(base + i) for i in range(n_pages)]
    out: list[str] = []
    for i in range(n_pages):
        if i in known:
            out.append(str(nums[i]))
            continue
        prev = max((q for q in known if q < i), default=None)
        nxt = min((q for q in known if q > i), default=None)
        if prev is not None:
            v, rom = known[prev]
            v += i - prev
        else:
            v, rom = known[nxt]
            v -= nxt - i
            if v < 1 and not rom:
                v, rom = i + 1, True                 # 표제지 등 본문 1쪽 앞의 쪽: 암시된 로마 숫자
            v = max(v, 1)
        out.append(_to_roman(v) if rom else str(v))
    return out


def _skipped_numbers(nums: list[str | None]) -> list[Alert]:
    """이웃한 두 쪽에 인쇄된 아라비아 번호가 건너뛰면(2 → 4) 묻는다 — 번호는 인쇄본대로 둔다 (12-28 W31, R01-092)."""
    found = []
    for i in range(1, len(nums)):
        a, b = nums[i - 1], nums[i]
        if a and b and str(a).isdigit() and str(b).isdigit() and int(b) > int(a) + 1:
            found.append(("PAGE_COUNT_MISMATCH", f"원본 쪽 {i + 1}", ("R01-092",),
                          f"인쇄 PDF 쪽 번호가 건너뜀({a} → {b}) — 빠진 쪽이 있는지 인쇄본과 대조 필요"))
    return found


def _cut_nodes(main: list[dict], starts: list[int], owner: list[tuple[int, int, int]], end: int,
               labels: list[str], made: dict[int, int] | None = None) -> list[tuple[dict, int]]:
    """쪽 첫머리 자리에서 본문 노드를 자르고 page 노드를 끼운다 → [(노드, main 번호 또는 -1)].

    단락 안이면 cont 단락으로 나누고(join은 _cut), 목록은 항목 사이에서, 그 밖의 노드는 그 앞에서 쪽이 바뀐다.
    """
    def page(pi):
        """pi번째 인쇄 PDF 쪽의 page 노드. made에 (노드 id → 쪽 번호)를 적는다(장면 전환 자리 맞추기용)."""
        node = {"type": "page", "n": labels[pi]}
        if made is not None:
            made[id(node)] = pi
        return node

    at_node: dict[int, list[tuple[int, int, int]]] = {}     # 노드 → [(쪽, 조각, 원래 자리)]
    tail: list[int] = []
    for pi in range(1, len(starts)):
        s = starts[pi]
        if s is None:
            continue
        if s >= end:
            tail.append(pi)
            continue
        i, seg, o = owner[s]
        at_node.setdefault(i, []).append((pi, seg, o))

    out: list[tuple[dict, int]] = [(page(0), -1)]
    for i, node in enumerate(main):
        cuts = sorted(at_node.get(i, []), key=lambda c: (c[1], c[2]))
        t = node["type"]
        if t == "para":
            _cut_para(node, i, cuts, page, out)
        elif t == "list":
            items, from_ = node["items"], 0
            for pi, seg, _ in cuts:                      # 항목 사이에서 나눔(항목 안이면 그 항목 앞)
                if seg > from_:
                    out.append(({**node, "items": items[from_:seg]}, i))
                    from_ = seg
                out.append((page(pi), -1))
            out.append(({**node, "items": items[from_:]}, i))
        else:
            for pi, _, _ in cuts:
                out.append((page(pi), -1))
            out.append((node, i))
    out += [(page(pi), -1) for pi in tail]
    return out


def _symbols(t: str) -> str:
    """빈칸을 뺀 NFKC 글 — 장면 전환 기호 맞대기용."""
    return "".join(unicodedata.normalize("NFKC", t).split())


def _breaks_to_page_start(out: list[tuple[dict, int]], texts: list[str], made: dict[int, int]) -> None:
    """인쇄 쪽 첫 줄이 바로 앞 장면 전환의 기호와 같으면 쪽 경계를 장면 전환 앞으로 옮긴다 (12-28 W43).

    장면 전환에는 대조할 글자가 없어 쪽 경계가 늘 그 뒤(다음 글 앞)에 왔다. 쪽 바뀜 표시는 새 인쇄 쪽이 시작하는
    곳(§1.11.3)이므로, 쪽 글 첫 줄이 기호와 같을 때만 앞으로 옮긴다. 기호가 없는(빈 줄) 장면 전환은 그대로.
    """
    k = 1
    while k < len(out):
        pi = made.get(id(out[k][0]))
        j = k
        if pi is not None and pi < len(texts):
            first = next((ln for ln in texts[pi].splitlines() if ln.strip()), "")
            prev = out[k - 1][0]                              # 바로 앞 하나만 (쪽 첫 줄은 기호 하나)
            if prev.get("type") == "break" and prev.get("symbol") and _symbols(prev["symbol"]) == _symbols(first):
                j = k - 1
        if j < k:
            out.insert(j, out.pop(k))
        k += 1


def _cut_para(node: dict, i: int, cuts: list[tuple[int, int, int]], page, out: list[tuple[dict, int]]) -> None:
    """단락 하나를 쪽 첫머리 자리에서 나눠 out에 더한다: 앞 조각, (page, cont 단락)… (R01-091)."""
    text, splits = node["text"], []              # [(자르는 자리, 쪽, join)]
    for pi, _, o in cuts:
        c = _cut(text, o)
        if c is None or (splits and c[0] <= splits[-1][0]):
            out.append((page(pi), -1))          # 단락 앞에서 쪽이 바뀜
        else:
            splits.append((c[0], pi, c[1]))
    if not splits:
        out.append((node, i))
        return
    out.append(({**node, "text": text[:splits[0][0]].rstrip()}, i))
    for k, (at, pi, join) in enumerate(splits):
        end = splits[k + 1][0] if k + 1 < len(splits) else len(text)
        out.append((page(pi), -1))
        out.append(({"type": "para", "style": node.get("style", "indented"),
                     "text": text[at:end].rstrip(), "cont": True, "join": join}, i))


def _insert_notes(out: list[tuple[dict, int]], notes: list[tuple[int, dict]], note_page: dict[int, int],
                  main_of: dict[int, int], labels: list[str], n_pages: int) -> None:
    """각주를 out에 끼운다: 인쇄된 쪽의 끝(다음 page 노드 앞)에, 못 찾았으면 앞 본문 조각 뒤에 (R16-012)."""
    page_pos = {}
    for idx, (n, _) in enumerate(out):
        if n["type"] == "page":
            page_pos.setdefault(labels.index(n["n"]) if n["n"] in labels else -1, idx)
    inserts: list[tuple[int, int, dict]] = []
    for order, (_, note) in enumerate(notes):
        pi = note_page.get(id(note))
        if pi is not None:
            nxt = [page_pos[q] for q in range(pi + 1, n_pages) if q in page_pos]
            pos = nxt[0] if nxt else len(out)
        else:
            pred = main_of[id(note)]
            pos = max((idx + 1 for idx, (_, src) in enumerate(out) if src == pred), default=1)
        inserts.append((pos, order, note))
    for pos, _, note in sorted(inserts, key=lambda x: (x[0], x[1]), reverse=True):
        out.insert(pos, (note, -2))


def _order_notes(body: list[dict], order: list[dict]) -> list[dict]:
    """이어진 각주 묶음 안에서 원고 순서를 지킨다."""
    rank = {id(n): k for k, n in enumerate(order)}
    out, run = [], []
    for n in body + [None]:
        if n is not None and n["type"] == "footnote":
            run.append(n)
            continue
        out += sorted(run, key=lambda x: rank.get(id(x), 0))
        run = []
        if n is not None:
            out.append(n)
    return out

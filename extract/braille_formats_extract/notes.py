"""각주·미주 (지침 2장 2절 4, p.38·41): 주석 내용 → 조립 항목, 주석 번호 서식.

본문 표시 자리는 파서가 parsing.NOTE_REF(⁎)+번호로 남기고, 조판이 별표 ⠐⠔로 바꾼다.
각주는 주석이 위치한 본문 문단 바로 다음, 미주는 원본과 같은 자리(문서 끝)에 둔다.
"""
from .common import tally
from .parsing import NOTE_REF


# HWPX autoNumFormat·numFormat type → note_number 서식 이름
HWPX_FMT = {"DIGIT": "decimal", "CIRCLED_DIGIT": "decimalEnclosedCircle",
            "ROMAN_CAPITAL": "upperRoman", "ROMAN_SMALL": "lowerRoman",
            "LATIN_CAPITAL": "upperLetter", "LATIN_SMALL": "lowerLetter",
            "HANGUL_SYLLABLE": "ganada", "HANGUL_JAMO": "chosung"}


def note_number(n, fmt) -> str:
    """주석 번호 서식. 이름은 Word w:numFmt 기준 (HWPX 는 HWPX_FMT 로 맞춘다). 모르면 숫자."""
    if fmt in ("lowerRoman", "upperRoman"):
        r, x = "", n
        for v, sym in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                       (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
            while x >= v:
                r, x = r + sym, x - v
        return r if fmt == "lowerRoman" else r.upper()
    if fmt in ("lowerLetter", "upperLetter") and n <= 26:
        return chr((96 if fmt == "lowerLetter" else 64) + n)
    if fmt == "decimalEnclosedCircle" and n <= 20:
        return chr(0x245F + n)
    if fmt == "ganada" and n <= 14:
        return "가나다라마바사아자차카타파하"[n - 1]
    if fmt == "chosung" and n <= 14:
        return "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"[n - 1]
    if fmt == "decimalFullWidth":
        return "".join(chr(ord(d) + 0xFEE0) for d in str(n))
    if fmt == "chicago":
        return "*†‡§"[(n - 1) % 4] * ((n - 1) // 4 + 1)
    return str(n)


def note_items(kind, mark, pieces, notes=None, literal=True):
    """주석 내용 조각 → build_body 항목 (지침 2장 2절 4, p.38·41). HWPX·HWP·DOCX 공용.

    첫 글 조각 앞에 주석 표시: 원본 내용이 표시(「1)」)로 시작하면 그대로, 아니면 붙인다
    — 본문 표시와 주석 쪽 표시는 같게 적는다(5). literal=False 면 내용에 번호 글자가
    없는 형식(DOCX)이라 늘 붙인다 — 「1950년」을 번호 1로 오인하지 않게.
    각주(foot): 글은 footnote 항목(둘째 문단부터 이어짐), 표·그림은 그 자리 그대로.
    미주(end): endnote 항목 → 일반 문단 — 원본과 같은 자리(문서 끝)에 그대로 적는다(8)."""
    out, first = [], True
    for k, v in pieces:
        if k == "text":
            t = v[0]
            if first:
                rest = t[len(mark):len(mark) + 1]
                own = (literal and mark and t.startswith(mark)
                       and (not mark[-1].isalnum() or rest in ("", " ")))
                t = NOTE_REF + (t if own or not mark else f"{mark} {t.lstrip()}")
            out.append(("footnote", (t, not first), None) if kind == "foot"
                       else ("endnote", (t,), None))
            first = False
        else:
            out.append((k, v, None))
    if first:   # 글이 없는 주석(그림만 등)도 표시는 남긴다
        out.insert(0, ("footnote", (NOTE_REF + mark, False), None) if kind == "foot"
                   else ("endnote", (NOTE_REF + mark,), None))
    tally(notes, "각주 → 본문 문단 뒤" if kind == "foot" else "미주 → 문서 끝 (원본 자리)")
    return out


__all__ = ["HWPX_FMT", "note_items", "note_number"]

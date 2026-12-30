"""기호 글꼴 코드·한컴 사용자 영역 글자 해독(depua)과 글자 겹치기 풀이(compose_text). HWPX·HWP·DOCX 파서와
parsing.plain_result 가 함께 쓴다 — 글꼴이 그린 글리프를 유니코드 글자로 되돌리는 인코딩 해독만 모은다.
"""
import re

from .common import tally

# 기호 글꼴(Symbol·Wingdings 등)은 글자를 한 바이트 코드로 그린다. 문서에는 F000+바이트(기본 다국어 면 F020~F0FF)로,
# 또는 그 글꼴을 건 ASCII·라틴-1 글자로 남는다. 코드의 정체는 그 코드를 그리는 글꼴이 정한다 (font_kind·depua).
#
# Wingdings — 글리프 정체는 wingding.ttf cmap 글리프명 기준. 일반 글꼴(맑은 고딕·휴먼명조 등)에는 이 코드의 글리프가 없어
# 한글은 Wingdings 글리프로 그린다(붙여 넣으며 글꼴 이름이 일반 글꼴로 바뀐 경우). 치환 문자는 같은 점형으로 읽히고
# 점역 엔진이 아는 글자로 (➢→▶, 굵은·흰·원 속 화살표 → 방향 화살표, 꾸민 마름모 ⬧⧫❖⬥ → ◆ — 조판 엔진 글머리 표가 ◆ 를 안다).
# 그림 문자(손·시계·잎·봉투 등)는 넣지 않는다.
# 9E 의 글리프는 작은 검은 원(circle2)이지만 문서에서는 낱말 사이 가운뎃점 자리에 쓰인다(「수집·이용」) — 글리프가 아니라
# 쓰임새를 따라 가운뎃점으로 푼다. 9F(circle4)는 6C(circle6, ●)의 절반 크기라 글머리 점 • 이다 (A7 square4 → ▪ 과 같은 셈)
_WINGDINGS = {
    0x6C: "●", 0x6D: "❍", 0x6E: "■", 0x6F: "□", 0x70: "□", 0x71: "□", 0x72: "□",
    0x73: "◆", 0x74: "◆", 0x75: "◆", 0x76: "◆", 0x77: "◆", 0x7D: "“", 0x7E: "”",
    **{0x80 + n: c for n, c in enumerate("⓪①②③④⑤⑥⑦⑧⑨⑩")},
    **{0x8B + n: c for n, c in enumerate("⓿❶❷❸❹❺❻❼❽❾❿")},
    0x9E: "·", 0x9F: "•", 0xA0: "▪", 0xA1: "○", 0xA2: "○", 0xA3: "○", 0xA4: "◉", 0xA5: "◎",
    0xA6: "❍", 0xA7: "▪", 0xA8: "□", **{c: "★" for c in range(0xA9, 0xB0)},
    0xD7: "◀", 0xD8: "▶", 0xD9: "▲", 0xDA: "▼", **dict(zip(range(0xDB, 0xDF), "←→↑↓")),
    **dict(zip(range(0xDF, 0xE7), "←→↑↓↖↗↙↘")), **dict(zip(range(0xE7, 0xEF), "←→↑↓↖↗↙↘")),
    **dict(zip(range(0xEF, 0xF9), "←→↑↓↔↕↖↗↙↘")),
    0xFB: "✘", 0xFC: "✔", 0xFD: "☒", 0xFE: "☑"}

# Symbol — Adobe Symbol 인코딩(Symbol 호환 글꼴의 내장 인코딩 글리프명 → 유니코드). 그리스 글자 Δ·Ω·μ 는 증분·옴·마이크로
# 기호가 아니라 그리스 글자로. 큰 괄호·적분 조각과 ®©™ 글꼴 변형은 유니코드 조각 글자·®©™ 로. 근호 윗줄(60)은 뺀다
_SYMBOL = {
    **dict(zip(range(0x21, 0x60), "!∀#∃%&∋()∗+,−./0123456789:;<=>?≅ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ[∴]⊥_")),
    **dict(zip(range(0x61, 0x7F), "αβχδεφγηιϕκλμνοπθρστυϖωξψζ{|}∼")),
    **dict(zip(range(0xA1, 0xF0), "ϒ′≤⁄∞ƒ♣♦♥♠↔←↑→↓°±″≥×∝∂•÷≠≡≈…⏐⎯↵ℵℑℜ℘⊗⊕∅∩∪⊃⊇⊄⊂⊆∈∉∠∇®©™∏√⋅¬∧∨⇔⇐⇑⇒⇓◊〈®©™∑⎛⎜⎝⎡⎢⎣⎧⎨⎩⎪")),
    **dict(zip(range(0xF1, 0xFF), "〉∫⌠⎮⌡⎞⎟⎠⎤⎥⎦⎫⎬⎭"))}

# 정체를 모르는 기호 글꼴 — 이 글꼴의 코드는 Wingdings 표로 풀지 않는다
_OTHER_SYMBOL_FONT = re.compile(r"wingdings\s*[23]|webdings|dingbat|marlett|mt extra|bookshelf symbol|ms outlook"
                                r"|ms reference specialty", re.I)

# 15면 F0000~ 은 한컴 글꼴(함초롬 바탕·돋움) 사용자 영역이다 — Wingdings 와 바이트가 같아도 글리프가 다르다
# (F007E 는 검은 네모 속 화살표, F0095 는 원 「우」). 글꼴 cmap 의 글리프로 확인한 것만
_HNC_PUA = {0xF0832: "═"}   # 겹 가로 괘선


def font_kind(name, symbol=False):
    """글꼴 이름 → "wingdings" | "symbol" | "other"(정체 모르는 기호 글꼴) | None(일반 글꼴·모름).
    symbol: 기호 글꼴임이 이미 알려진 자리(docx w:sym) — 이름을 모르는 글꼴도 "other"."""
    n = " ".join((name or "").lower().split())
    if n == "wingdings":
        return "wingdings"
    if n == "symbol":
        return "symbol"
    if n and (symbol or _OTHER_SYMBOL_FONT.search(n)):
        return "other"
    return None


def _byte(o):
    """기호 글꼴 코드 → 바이트. F020~F0FF 와 그 글꼴을 건 ASCII·라틴-1 글자(빈칸·소프트 하이픈 제외). 아니면 None."""
    if 0xF020 < o <= 0xF0FF:
        return o - 0xF000
    if 0x20 < o < 0x7F or (0xA0 < o <= 0xFF and o != 0xAD):
        return o
    return None


def depua(txt: str, notes=None, font=None, latin=None, symbol=False) -> str:
    """기호 글꼴 코드와 한컴 사용자 영역 글자를 그 글리프의 유니코드로 되돌린다 — 편집 판단이 아니라 인코딩 해독이다.

    font: 사용자 영역 글자(F0xx)를 그리는 글꼴 이름, latin: ASCII·라틴-1 글자를 그리는 글꼴 이름(없으면 font).
    symbol: 글꼴이 기호 글꼴임이 알려진 자리(font_kind).
    Wingdings·Symbol 은 그 표로 푼다. 일반 글꼴이거나 글꼴을 모르면 F0xx 는 Wingdings 글리프다(한글이 그리는 글리프).
    정체 모르는 기호 글꼴의 글자와 표에 없는 코드는 그대로 둔다 — 장식이라 지울지는 점역 엔진 전처리의 몫이다.
    기호 글꼴의 ASCII·라틴-1 글자는 표에 없으면 F000+바이트 코드로 둔다(글자가 아니라 기호 글꼴 코드다).
    옛한글 한양 PUA 와 겹칠 수 있는 범위는 F020~F0FF 한 줄에 한정."""
    kinds = font_kind(font, symbol), font_kind(latin if latin is not None else font, symbol)
    out = []
    for ch in txt:
        o = ord(ch)
        if o in _HNC_PUA:
            out.append(_HNC_PUA[o])
            tally(notes, "한컴 글꼴 사용자 영역 글자 → 유니코드")
            continue
        b = _byte(o)
        kind = kinds[0] if o >= 0xF000 else kinds[1]
        if b is None or (o < 0xF000 and kind is None):
            if 0xF0000 <= o <= 0xF00FF:
                tally(notes, "한컴 글꼴 사용자 영역 글자 보존 — 정체 미확인(전처리로 넘김)")
            out.append(ch)
            continue
        table = {"symbol": _SYMBOL, "other": {}}.get(kind, _WINGDINGS)
        if b in table:
            out.append(table[b])
            if table[b] != ch and (o < 0xF000 or kind is not None):
                tally(notes, f"{'Symbol' if kind == 'symbol' else 'Wingdings'} 글꼴 글자 → 유니코드")
        else:
            out.append(chr(0xF000 + b))
            tally(notes, "기호 글꼴 글자 보존 — 정체 미확인(전처리로 넘김)")
    return "".join(out)


# 글자 겹치기 테두리 모양 — OWPML circleType 열거 순서. HWP 글자 겹침 컨트롤의 테두리 종류 값과 같다
COMPOSE_FRAMES = ("CHAR", "SHAPE_CIRCLE", "SHAPE_REVERSAL_CIRCLE", "SHAPE_RECTANGLE",
                  "SHAPE_REVERSAL_RECTANGLE", "SHAPE_TRIANGLE", "SHAPE_REVERSAL_TIRANGLE", "SHAPE_LIGHT",
                  "SHAPE_RHOMBUS", "SHAPE_REVERSAL_RHOMBUS", "SHAPE_ROUNDED_RECTANGLE",
                  "SHAPE_EMPTY_CIRCULATE_TRIANGLE", "SHAPE_THIN_CIRCULATE_TRIANGLE",
                  "SHAPE_THICK_CIRCULATE_TRIANGLE")

# 한컴 글꼴의 두 자리 원문자 반쪽 — 십의 자리(원 왼쪽, 시작+숫자)와 일의 자리(원 오른쪽)를 겹쳐 ⑩ 을 그린다.
# 십의 자리 시작 → (일의 자리 시작, 검은 원인가)
_CIRCLE_HALVES = {0xF0288: (0xF0292, False), 0xF029C: (0xF02A6, True)}
_CIRCLED_JAMO, _CIRCLED_SYLLABLE = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ", "가나다라마바사아자차카타파하"


def _circled_number(n: int, black: bool):
    """번호 → 유니코드 원문자(⓪①…㊿, 검은 원 ⓿❶…⓴). 없으면 None."""
    if black:
        return "⓿" if n == 0 else chr(0x2775 + n) if n <= 10 else chr(0x24EA + n - 10) if n <= 20 else None
    return ("⓪" if n == 0 else chr(0x245F + n) if n <= 20 else chr(0x3250 + n - 20) if n <= 35
            else chr(0x32B1 + n - 36) if n <= 50 else None)


def _circled(txt: str, black: bool):
    """원 안에 든 글 → 유니코드 원문자 (번호·한글 자음·가나다·로마자). 없으면 None."""
    if txt.isascii() and txt.isdigit():
        return _circled_number(int(txt), black)
    if black or len(txt) != 1:
        return None
    if txt in _CIRCLED_JAMO:
        return chr(0x3260 + _CIRCLED_JAMO.index(txt))
    if txt in _CIRCLED_SYLLABLE:
        return chr(0x326E + _CIRCLED_SYLLABLE.index(txt))
    if "a" <= txt <= "z" or "A" <= txt <= "Z":
        return chr((0x24D0 if txt.islower() else 0x24B6) + ord(txt.lower()) - ord("a"))
    return None


def compose_text(txt: str, frame=None, notes=None) -> str:
    """글자 겹치기(HWPX hp:compose, HWP 글자 겹침) → 글. frame 은 테두리 모양(COMPOSE_FRAMES, CHAR 는 테두리 없음).

    두 자리 원문자 반쪽 짝과 원·검은 원 안의 번호·자음·글자는 같은 유니코드 원문자로 적는다
    (원본 기호를 그대로 옮기고 점형은 점자 규정이 정한다). 그 밖은 겹친 글자를 차례대로 둔다."""
    if len(txt) == 2:
        tens = next(((b, ones, black) for b, (ones, black) in _CIRCLE_HALVES.items()
                     if 0 <= ord(txt[0]) - b <= 9), None)
        if tens and 0 <= ord(txt[1]) - tens[1] <= 9:
            got = _circled_number((ord(txt[0]) - tens[0]) * 10 + ord(txt[1]) - tens[1], tens[2])
            if got:
                tally(notes, "글자 겹치기 → 원문자")
                return got
    if frame in ("SHAPE_CIRCLE", "SHAPE_REVERSAL_CIRCLE"):
        got = _circled(txt, frame == "SHAPE_REVERSAL_CIRCLE")
        if got:
            tally(notes, "글자 겹치기 → 원문자")
            return got
    if frame in (None, "CHAR") and len(txt) <= 1:
        tally(notes, "글자 겹치기 → 겹친 글자")
    else:
        tally(notes, "글자 겹치기 → 겹친 글자 차례대로 (겹침·테두리 모양 미반영)")
    return txt


__all__ = ["depua", "font_kind", "COMPOSE_FRAMES", "compose_text"]

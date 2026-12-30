"""줄 만들기 (층 2, 할 일 1-6·2-1·2-2).

쪽 채우기가 줄마다 「시작 칸, 그 줄에 쓸 수 있는 칸 수」를 정해 make_line을 부릅니다.
줄 만들기는 쪽을 알지 못합니다(3차 계획서 4.2). 점역된 점자의 모양은 바꾸지 않습니다(R01-002).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from ..brf import BLANK, CONTINUATION, NEM_CLOSE, NEM_OPEN
from ..translate import Translator


@dataclass(frozen=True)
class Split:
    """나눈 꼴 기록: 원래 낱말 점자와 윗조각(끝 ⠤ 포함)·아랫조각. forced면 강제 분할."""

    original: str
    upper: str
    lower: str
    forced: bool = False
    note: str = ""          # forced일 때 그 까닭 (FORCED_SPLIT 설명)


@dataclass(frozen=True)
class Line:
    """한 줄의 결과.

    text: 줄 첫 칸부터의 내용(시작 칸 앞 빈칸 포함), rest: 다음 줄로 넘길 점자 글,
    joiner: 이 줄 끝과 rest 사이에서 빠진 글자(빈칸에서 바꾸면 U+2800, 그 밖은 ""),
    split: 나눈 꼴을 썼으면 그 기록.
    """

    text: str
    rest: str
    joiner: str = ""
    split: Split | None = None
    note: str = ""          # 규칙이 허락한 자리가 없어 다른 자리에서 바꾼 까닭 (FORCED_SPLIT 설명, 12-17 M4)


SLASH = "⠸⠌"          # 빗금 (UEB §7.4.1): 뒤에서 줄을 바꿀 수 있음, 하이픈은 붙이지 않음
HYPHEN = "⠤"          # 하이픈 (점 3-6)
DASH_PREFIX = "⠠"     # 줄표 ⠠⠤ 의 앞 칸: 줄표에서는 바꾸지 않음 (피드백 B-5)
# ⠤ 앞이 낱말 첫머리이면(빈칸·여는 따옴표 ⠦·여는 괄호 ⠣·대문자 표시 ⠠) 하이픈이 아니라 com 약자 (12-15 검토 G7)
WORD_START = (BLANK, "⠦", "⠣", DASH_PREFIX)


# ---- 수식(Nemeth) 구간과 컴퓨터 주소 (12-17 M4·U1) -----------------------------------------------
# Nemeth 비교 기호(Rule 21·22) 가운데 ueb 엔진이 내는 꼴: = < > ≤ ≥ ≠ ≈ → ∈ ⊂ ≡. 앞뒤에 빈칸이 있다.
# 이 목록에 없는 비교 기호 앞에서는 바꾸지 않는다(덜 바꾸는 쪽, 그때는 FORCED_SPLIT로 알림).
NEMETH_COMPARISON = frozenset({"⠨⠅", "⠐⠅", "⠨⠂", "⠐⠅⠱", "⠨⠂⠱", "⠌⠨⠅", "⠈⠱⠈⠱", "⠫⠕", "⠈⠑", "⠸⠐⠅", "⠸⠇"})
MATH_NOTE = "[확인 필요] Nemeth 수식 안에서 비교 기호 앞·switch 지시자 옆이 아닌 자리에서 줄을 바꿈 (Nemeth 26.2 b~e 미구현)"
# 컴퓨터 주소(URL·이메일·파일 경로)로 보는 낱말: // · www. · @ · 역빗금이 든 낱말 (GTM 17.1: 이메일·URL·파일 이름).
# 앞 줄에서 ⠐로 나눈 주소의 나머지도 주소 (make_line의 cont_address). 빗금만 든 경로(/usr/…)는 R01-088 빗금 뒤
# 줄 바꿈을 따른다 — 낱말 사슬(and/or)과 구별할 수 없어서 [확인 필요]
ADDRESS_MARKS = ("⠸⠌⠸⠌", "⠺⠺⠺⠲", "⠈⠁", "⠸⠡")
# 주소를 나눌 자리: 이 기호 뒤 (/ @ \ _). 하이픈 ⠤ 뒤도(앞이 기호 앞 칸이 아닐 때). 마침표 ⠲는 dd·dis 약자와 같아 쓰지 않음
ADDRESS_BREAK_AFTER = ("⠸⠌", "⠈⠁", "⠸⠡", "⠨⠤")
ADDRESS_NOTE = "주소 안에 / @ \\ _ - 자리가 없어 글자 사이에서 나눔 (GTM 17.2: 되도록 글자 사이는 피함)"


def _nemeth_regions(text: str) -> list[tuple[int, int]]:
    """Nemeth 수식 구간 (시작, 끝) — 여는 지시자부터 닫는 지시자 끝까지. 글이 수식 안에서 시작하면(앞 줄에서
    넘어온 나머지) 처음부터 첫 닫는 지시자까지, 닫히지 않으면 글 끝까지."""
    regions, i = [], 0
    o, c = text.find(NEM_OPEN), text.find(NEM_CLOSE)
    if c >= 0 and (o < 0 or c < o):
        regions.append((0, c + 2))
        i = c + 2
    while True:
        o = text.find(NEM_OPEN, i)
        if o < 0:
            break
        c = text.find(NEM_CLOSE, o + 2)
        if c < 0:
            regions.append((o, len(text)))
            break
        regions.append((o, c + 2))
        i = c + 2
    return regions


def _address_tokens(text: str, regions: list[tuple[int, int]], full: int, cont: bool = False) -> list[tuple[int, int]]:
    """수식 밖, 빈칸으로 나눈 낱말 가운데 컴퓨터 주소인 것의 (시작, 끝). cont면 첫 낱말은 앞 줄 주소의 나머지."""
    out, s = [], 0
    for part in text.split(BLANK):
        e = s + len(part)
        address = any(m in part for m in ADDRESS_MARKS) or (cont and s == 0)
        if part and address and not any(a <= s < b for a, b in regions):
            out.append((s, e))
        s = e + 1
    return out


def _math_point_ok(text: str, p: int, s: int, e: int, centered: bool = False) -> bool:
    """수식 구간 (s, e) 안 빈칸 p에서 바꿔도 되는가: 여는 지시자 바로 뒤, 닫는 지시자 바로 앞 (4.8.2),
    비교 기호 바로 앞 (26.2 a). 가운데 제목에서는 여는 지시자를 줄 끝에 두지 않는다 (4.8.1, 12-17 N3)."""
    if text[s:s + 2] == NEM_OPEN and p == s + 2:
        return not centered
    if p == e - 3 and text[e - 2:e] == NEM_CLOSE:
        return True
    nxt = text.find(BLANK, p + 1)
    token = text[p + 1:nxt if nxt >= 0 else len(text)]
    return token in NEMETH_COMPARISON


def _glued_switch_points(text: str, s: int, e: int, centered: bool) -> set[int]:
    """한 줄에 들어가는 수식 구간이 앞뒤 구간과 지시자로 붙어 있을 때(ueb의 ⠸⠱⠸⠩) 쓸 수 있는 자리 (4.8.2, 12-17 N4).

    구간을 통째로 옮길 빈칸이 없으므로 「닫는 지시자는 다음 줄, 여는 지시자는 앞 줄」을 허용한다. 수식은 나누지 않는다.
    """
    out = set()
    if text[e:e + 2] == NEM_OPEN and e >= 3 and text[e - 3] == BLANK:
        out.add(e - 3)                                     # 이 구간의 닫는 지시자를 다음 줄로
    if not centered and s >= 2 and text[s - 2:s] == NEM_CLOSE and text[s + 2:s + 3] == BLANK:
        out.add(s + 2)                                     # 이 구간의 여는 지시자를 앞 줄 끝에
    return out


def _respect_regions(text: str, points: list[tuple[int, int, str]], full: int,
                     regions: list[tuple[int, int]], addrs: list[tuple[int, int]], centered: bool = False):
    """줄 바꿀 자리 후보에서 수식·주소 규칙에 맞지 않는 자리를 뺀다 → (남은 자리, 억지로 쓸 수식 안 빈칸 자리).

    수식: 한 줄(full)에 들어가는 구간은 안에서 바꾸지 않고 통째로 넘긴다(4.8.2). 더 길면 _math_point_ok 자리만.
    주소: 안에서는 빗금·하이픈 뒤에서도 바꾸지 않는다 — 꼭 나눠야 하면 _address_split이 ⠐을 붙여 나눈다(GTM 17.2).
    """
    removed, better = [], []
    for s, e in regions:
        inner = [p for p in points if s < p[0] < e]
        if not inner:
            continue
        if s > 0 and e - s <= full:
            glued = _glued_switch_points(text, s, e, centered)
            keep = [p for p in inner if p[2] == BLANK and p[0] in glued]
        else:
            keep = [p for p in inner if p[2] == BLANK and _math_point_ok(text, p[0], s, e, centered)]
        points = [p for p in points if p not in inner or p in keep]
        out = [p for p in inner if p not in keep and p[2] == BLANK]
        removed += out
        # 억지로 바꿔야 할 때도 4.8.2·26.2 a 자리(지시자 옆·비교 기호 앞)를 먼저 (12-17 N4)
        better += [p for p in out if _math_point_ok(text, p[0], s, e, centered)]
    for s, e in addrs:
        points = [p for p in points if not s < p[0] < e]
    forced = max(better or removed) if removed and not points else None
    return points, forced


def _address_split(text: str, pad: str, cap: int) -> Line:
    """한 줄보다 긴 컴퓨터 주소: / @ \\ _ - 뒤 가운데 가장 뒤 자리에서 나누고 줄 끝에 줄 이음 지시자 ⠐ (GTM 17.2,
    UEB Technical 2023 Practice N). 그런 자리가 없으면 글자 사이(여러 칸 기호 첫 칸 뒤는 피함) + FORCED_SPLIT."""
    end = text.find(BLANK)
    word = text if end < 0 else text[:end]
    tail = "" if end < 0 else text[end:]
    best = None
    for p in range(1, min(len(word), cap)):              # 윗조각 word[:p] + ⠐ ≤ cap
        if word[:p].endswith(ADDRESS_BREAK_AFTER) or (word[p - 1] == HYPHEN and p >= 2
                                                      and word[p - 2] not in PREFIX_CELLS):
            best = p
    forced = best is None
    if forced:
        best = next((p for p in range(cap - 1, 0, -1) if word[p - 1] not in PREFIX_CELLS), max(cap - 1, 1))
    upper, lower = word[:best] + CONTINUATION, word[best:]
    return Line(pad + upper, lower + tail, "", Split(word, upper, lower, forced, ADDRESS_NOTE if forced else ""))


def _math_cut(text: str, pad: str, cap: int, skip: int = 0) -> Line:
    """수식 안 낱말이 한 줄보다 길 때: 원문을 다시 점역하지 않고(LaTeX 조각은 다른 점자가 됨) 점자 칸 경계에서
    나눈다. ⠤는 붙이지 않는다(Nemeth에서 빼기). 여러 칸 기호 첫 칸 뒤는 피함. FORCED_SPLIT [확인 필요].
    skip: 앞의 이만큼(여는 지시자와 빈칸)은 다음 낱말과 함께 한 덩이로 본다 — 가운데 제목 (Nemeth 4.8.1)."""
    end = text.find(BLANK, skip)
    word = text if end < 0 else text[:end]
    tail = "" if end < 0 else text[end:]
    cut = next((p for p in range(cap, skip, -1) if word[p - 1] not in PREFIX_CELLS), cap)
    return Line(pad + word[:cut], word[cut:] + tail, "", Split(word, word[:cut], word[cut:], True, MATH_NOTE))


def _break_points(text: str, cap: int, hyphen_break: bool) -> list[tuple[int, int, str]]:
    """줄을 바꿀 수 있는 자리 (내용 끝, 다음 글 시작, 빠진 글자). 내용 끝 ≤ cap."""
    out = []
    for p in range(1, min(cap, len(text) - 1) + 1):
        if text[p] == BLANK:                                         # R01-088 빈칸
            out.append((p, p + 1, BLANK))
    for p in range(2, min(cap, len(text) - 1) + 1):
        if text[p - 2:p] == SLASH and text[p] != BLANK:              # 빗금 뒤
            out.append((p, p, ""))
        elif (hyphen_break and text[p - 1] == HYPHEN and text[p - 2] not in WORD_START + (HYPHEN,)
              and text[p] not in (BLANK, HYPHEN)):                   # R01-089 하이픈 뒤 (켰을 때만)
            out.append((p, p, ""))
    return out


def make_line(text: str, start_col: int, width: int, *, hyphen_break: bool = False,
              divide: Callable[[str, int], tuple[str, str] | None] | None = None,
              full_width: int | None = None, cont_address: bool = False, centered: bool = False) -> Line:
    """남은 점자 글에서 한 줄을 만든다. start_col은 1부터, width는 그 줄에 쓸 수 있는 칸 수.

    줄은 빈칸·빗금 뒤에서만, hyphen_break가 켜졌을 때만 하이픈 뒤에서 바꾼다(R01-088·089).
    한 줄보다 긴 낱말은 divide(낱말 점자, 쓸 수 있는 칸)로 나눈 꼴을 얻고, 못 얻으면 강제 분할한다(2-2).
    full_width(한 줄 최대 칸 수)를 주면, 이 줄에만 못 들어가는 낱말(쪽 번호 자리 때문 등)은 나누지 않고
    빈 줄(text는 시작 칸 앞 빈칸뿐, rest는 그대로)을 돌려준다 — 다음 줄에 놓는다(R01-088).
    수식(Nemeth) 구간과 컴퓨터 주소는 _respect_regions의 규칙을 따른다(12-17 M4·U1). cont_address: 앞 줄을 주소
    줄 이음 ⠐로 끝냈으면 참 — 이 글의 첫 낱말은 그 주소의 나머지. centered: 가운데 제목 줄(여는 지시자를 줄 끝에
    두지 않음, Nemeth 4.8.1).
    """
    if start_col < 1 or start_col > width:
        raise ValueError(f"시작 칸 {start_col}이 그 줄에 쓸 수 있는 칸 수 {width}를 벗어납니다")
    text = text.lstrip(BLANK)
    pad = BLANK * (start_col - 1)
    cap = width - (start_col - 1)
    if len(text) <= cap:
        return Line(pad + text, "")
    full = (full_width if full_width is not None else width) - (start_col - 1)
    regions = _nemeth_regions(text)
    addrs = _address_tokens(text, regions, full, cont_address)
    points, forced = _respect_regions(text, _break_points(text, cap, hyphen_break), full, regions, addrs, centered)
    if points:
        end, nxt, joiner = max(points)
        return Line(pad + text[:end], text[nxt:].lstrip(BLANK), joiner)
    if centered and forced is not None and text[forced[0] - len(NEM_OPEN):forced[0]] == NEM_OPEN:
        # 가운데 제목 줄 끝에는 억지로라도 여는 지시자를 두지 않는다: 지시자를 다음 수식과 한 덩이로
        # (Nemeth 4.8.1, 12-17 H — 줄이 ⠸⠱⠸⠩로 시작하는 경우도, 12-17 F3)
        return _math_cut(text, pad, cap, skip=forced[1])
    if forced is not None:                         # 수식 안 다른 빈칸에서라도 (12-17 M4)
        end, nxt, joiner = forced
        return Line(pad + text[:end], text[nxt:].lstrip(BLANK), joiner, note=MATH_NOTE)
    first = text.split(BLANK, 1)[0]
    if full_width is not None and len(first) <= full:
        return Line(pad, text)
    if any(s == 0 for s, _ in regions):            # 수식 안 긴 낱말 (12-17 M4)
        return _math_cut(text, pad, cap)
    if addrs and addrs[0][0] == 0:                 # 긴 컴퓨터 주소 (12-17 U1)
        return _address_split(text, pad, cap)
    return _long_word(text, pad, cap, divide)


def rejoin(contents: list[str], joiners: list[str], splits: list[Split | None]) -> str | None:
    """한 블록의 줄들을 원래 점자로 되돌린다 (점자 보존). 마지막 줄의 joiner·split은 보지 않는다.

    뒤에서 앞으로 잇는다: 아랫조각이 다시 나뉘어 여러 줄에 걸쳐도(12-17 L1) 뒤쪽을 먼저 되돌려 두면
    나눈 꼴마다 「다음 글이 아랫조각으로 시작」을 확인할 수 있다. 기록이 맞지 않으면 None.
    """
    tail = contents[-1]
    for k in range(len(contents) - 2, -1, -1):
        sp = splits[k]
        if sp is None:
            tail = contents[k] + joiners[k] + tail
        elif contents[k].endswith(sp.upper) and tail.startswith(sp.lower):
            tail = contents[k][: len(contents[k]) - len(sp.upper)] + sp.original + tail[len(sp.lower):]
        else:
            return None
    return tail


# 여러 칸 기호의 첫 칸 (UEB: 대문자 ⠠, 약자·기호 앞 칸 ⠨ ⠸ ⠐ ⠘ ⠰ ⠈, 숫자 표시 ⠼). 원문 대응이 없어 점자를
# 칸 경계에서 나눌 때 이 칸 바로 뒤는 피한다 — 기호가 두 줄로 갈리지 않게.
PREFIX_CELLS = "⠠⠨⠸⠐⠘⠰⠈⠼"
# 낱말 첫머리에서만 쓰는 약자 be ⠆ · con ⠒ · dis ⠲ · com ⠤ (UEB §10.6). 아랫조각을 새 낱말로 다시 점역하면 생길 수 있다.
WORD_START_SIGNS = "⠆⠒⠲⠤"


class Divided(tuple):
    """divide 결과 (윗조각 끝 ⠤ 포함, 아랫조각). forced면 원문 글자 경계까지 간 강제 분할, note는 그 설명.

    두 값 튜플과 같게 비교된다(예전 약속 (upper, lower)와 맞음).
    """

    def __new__(cls, upper: str, lower: str, forced: bool = False, note: str = ""):
        """윗조각·아랫조각 튜플을 만들고 forced·note 속성을 단다."""
        obj = super().__new__(cls, (upper, lower))
        obj.forced, obj.note = forced, note
        return obj


def _long_word(text: str, pad: str, cap: int, divide) -> Line:
    """한 줄보다 긴 낱말 (2차 기획서 4.2, 12-17 L1).

    divide가 원문을 나눠 다시 점역한 나눈 꼴을 주면 그대로 쓴다. 못 주면(원문 대응이 없음) 점자를 칸 경계에서
    나누되 여러 칸 기호의 첫 칸 뒤는 피하고 끝에 ⠤를 둔다(FORCED_SPLIT, 12-17 사용자 결정).
    """
    end = text.find(BLANK)
    word = text if end < 0 else text[:end]
    tail = "" if end < 0 else text[end:]
    got = divide(word, cap) if divide is not None else None
    if got is not None:
        upper, lower = got
        if len(upper) <= cap and upper.endswith(HYPHEN) and lower:
            return Line(pad + upper, lower + tail, "",
                        Split(word, upper, lower, getattr(got, "forced", False), getattr(got, "note", "")))
    note = "원문 대응이나 원문에서 나눌 자리를 찾지 못해 점자 칸 경계에서 나눔"
    if cap < 2:                                          # ⠤ 자리도 없음: 칸 수에서 자름 (설정 검사로 거의 없음)
        return Line(pad + word[:cap], word[cap:] + tail, "", Split(word, word[:cap], word[cap:], True, note))
    cut = next((p for p in range(cap - 1, 0, -1)
                if word[p - 1] not in PREFIX_CELLS and word[p] != HYPHEN), cap - 1)
    upper, lower = word[:cut] + HYPHEN, word[cut:]
    return Line(pad + upper, lower + tail, "", Split(word, upper, lower, True, note))


def _loose(braille: str) -> str:
    """대응 확인용: 대문자 표시(⠠)·1급 표시(⠰)를 빼고 앞뒤 문장부호 칸을 걷은 모양."""
    return braille.replace("⠠", "").replace("⠰", "").strip("⠦⠴⠣⠜⠂⠆⠲⠖⠄⠐⠘⠸⠨⠈")


def _split_affixes(word: str) -> tuple[str, str, str]:
    """원문 낱말 → (앞 문장부호, 가운데, 뒤 문장부호). 글자·숫자가 없으면 가운데가 전부."""
    i, j = 0, len(word)
    while i < j and not word[i].isalnum():
        i += 1
    while j > i and not word[j - 1].isalnum():
        j -= 1
    if i == j:
        return "", word, ""
    return word[:i], word[i:j], word[j:]


def make_divider(translator: Translator, candidates: dict[str, list[str]] | None = None, *,
                 sources: Iterable[tuple[str, str]] = ()) -> Callable[[str, int], Divided | None]:
    """긴 낱말을 나눌 함수를 만든다 (2차 기획서 4.2 ①~④, 12-17 L1~L4).

    candidates: 원문 낱말 → 음절 목록(나눌 자리 후보). 하이픈 사전(C-7)이 정해지기 전에는 시험 데이터로 준다.
    sources: 블록 점역 단위의 (원문, 점자) 쌍. 빈칸으로 나눈 낱말 수가 같으면 낱말끼리 짝짓고, 원문 낱말을 따로
    점역해 맞는지 확인한 뒤 쓴다(대문자·1급 표시와 앞뒤 문장부호는 떼고 비교).

    divide(낱말 점자, 쓸 칸)은 원문 낱말을 찾아 **원문 글자 경계**에서 나누고 조각마다 다시 점역한다.
    나눌 자리 순서: ① 사전 음절 자리 ② 원문 하이픈 뒤(L4) ③ 원문 글자 경계(forced, FORCED_SPLIT).
    각 순서 안에서는 윗조각이 그 줄에 들어가는 가장 뒤 자리. 버리는 자리:
    - 조각이 단독 낱말 축약(한 칸)과 같아짐(④)
    - 아랫조각이 (대문자·1급 표시 뒤) 낱말 첫머리 약자(⠆⠒⠲⠤)로 시작하는데 원래 낱말 점자의 그 자리는 그렇지 않음(L3) —
      UEB §10.13: 줄 끝에서 나눈 낱말은 나누기 전의 축약을 지키고, 나눈 자리 때문에 새 약자를 쓰지 않는다
      (unbecoming → un-/becoming, ⠆ 아님. 14_section10_contractions.md:4320-4321)
    원문 낱말을 찾지 못하면 None(make_line이 점자 칸 경계에서 나눔). 번역기에 없는 조각(KeyError)은 그 자리만 버린다.
    ② 하이픈 자리는 조각을 다시 점역하지 않고 통째 점자를 그 ⠤ 뒤에서 자른다(UEB §10.13.2 「retain the normal braille
    form」, 12-22 F1). 조각이 홀로 서서 생기는 1급 표시 ⠰만 더한다(예시 Al-Azar). ⠤를 짝짓지 못하거나 조각이 아래 칸
    낱말 약자뿐이면(§10.13.2 단서) 조각을 다시 점역하고 FORCED_SPLIT로 알린다.
    대문자 낱말·구간(원문 글자가 모두 대문자)이면 다시 점역한 조각의 대문자 표시를 나누기 전 점자에 맞춘다: 윗조각 첫머리는
    통째와 같게(⠠⠠⠠·⠠⠠·없음), 아랫조각은 첫머리 ⠠⠠·⠠를 떼고(UEB §8.4.4) 통째가 구간 끝 표시 ⠠⠄로 끝나면 남긴다(§8.5.3, 12-22 F2).
    """
    return _Divider(translator, candidates or {}, sources)


FETCH_POINTS = 100      # 한 번에 묶어 보낼 나눌 자리 수의 위 한도 (조각은 두 배). 아주 긴 글자열에서 요청이 너무 커지지 않게
FETCH_SPARE = 8         # 들어갈 것으로 어림한 자리보다 더 받아 두는 자리 수. 어림이 모자라면 이만큼씩 두 배로 늘려 더 받음
MAX_LETTERS_PER_CELL = 5   # 점자 한 칸이 줄여 적는 원문 글자 수의 넉넉한 위 한도 (낱말 안 약자는 많아야 4: with ⠾, 12-29 W30)
MERGE_CELLS = 8            # 글자·숫자 조각 끝에 글자를 더해 줄어드는 칸 수의 넉넉한 위 한도 (afternoo → afternoon ⠁⠋⠝ 4칸, W30)
PROBE_STEPS = (8, 16, 32, 64, 128, 256)   # 어림한 첫 자리에서 긴 쪽으로 떨어진 탐색 자리 (W30)


def _cannot_fit(up_t: str, cap: int) -> bool:
    """윗조각 원문이 번역하지 않아도 그 줄(cap칸)에 못 들어감이 확실한가 (12-29 W30).

    글자·숫자만 든 조각은 낱말 안 약자로만 줄어들어 한 칸이 많아야 글자 넷을 대신한다. 그래서 MAX_LETTERS_PER_CELL × cap
    글자보다 길면 점자가 cap칸을 넘는다. 하이픈·빗금·문장부호가 든 조각은 낱말마다 낱말 약자(knowledge ⠅)가 붙을 수 있어
    번역해 본다. 이런 자리는 전에도 「윗조각이 줄에 안 들어감」으로 버려지던 자리라, 건너뛰어도 고르는 자리는 같다.
    """
    return len(up_t) > MAX_LETTERS_PER_CELL * cap and up_t.isalnum()


class _Divider:
    """make_divider가 돌려주는 나누기 함수. 원문 ↔ 점자 낱말 대응을 들고 있다가 divide(낱말 점자, 쓸 칸)을 한다."""

    def __init__(self, translator: Translator, candidates: dict[str, list[str]],
                 sources: Iterable[tuple[str, str]]) -> None:
        """사전 낱말 자체를 미리 점역해 두고(확인된 대응), 블록 점역 단위의 낱말 짝은 확인 전 후보로 모은다."""
        self.translator = translator
        self.memo: dict[str, str] = {}                # 보낸 글 → 받은 점자 (같은 조각을 다시 보내지 않음)
        self.cands = {k.lower(): v for k, v in candidates.items() if len(v) > 1}
        self.known: dict[str, str] = {}               # 낱말 점자 → 원문 낱말 (확인됨)
        self.pending: dict[str, list[str]] = {}       # 낱말 점자 → 원문 낱말 후보 (아직 확인 전)
        self.tokens: list[tuple[str, str]] = []       # (원문 낱말, 점자 낱말): 빗금 뒤 조각 찾기용
        forms = list(dict.fromkeys(f for k in candidates if k.lower() in self.cands for f in (k.lower(), k)))
        self._fetch(forms)
        for form in forms:                            # 예전 약속: 사전 낱말 자체 (소문자 원형)
            got = self._T([form])
            if got is not None:
                self.known.setdefault(got[0], form)
        for src, brl in sources:
            sw, bw = src.split(), [b for b in brl.split(BLANK) if b]
            if len(sw) != len(bw):
                continue
            for s, b in zip(sw, bw):
                self.pending.setdefault(b, []).append(s)
                self.tokens.append((s, b))

    def _T(self, texts: list[str]) -> list[str] | None:
        """번역기를 부르되 사전에 없는 글(KeyError)은 None으로 — 그 나눌 자리만 버리게. 이미 받은 글은 다시 보내지 않는다."""
        new = [t for t in dict.fromkeys(texts) if t not in self.memo]
        if new:
            try:
                self.memo.update(zip(new, self.translator.translate(new)))
            except KeyError:
                return None
        return [self.memo[t] for t in texts]

    def _fetch(self, texts: Iterable[str]) -> None:
        """곧 써 볼 글을 한 번에 점역해 둔다 (ueb-api에서는 translate 한 번이 요청 하나, 12-24).

        하나라도 점역되지 않으면 묶음 전체가 실패하므로 아무것도 남기지 않는다. 그러면 전처럼 _T가 필요한 글만 보내고,
        쓰지 않을 조각의 실패는 드러나지 않으며 쓸 조각의 실패는 _T에서 그대로 오류가 된다.
        """
        new = [t for t in dict.fromkeys(texts) if t and t not in self.memo]
        if len(new) < 2:
            return
        try:
            self.memo.update(zip(new, self.translator.translate(new)))
        except Exception:  # noqa: BLE001 — 미리 받기일 뿐, 진짜 오류는 _T가 다시 낸다
            return

    def source_of(self, word: str) -> str | None:
        """낱말 점자 → 원문 낱말. 확인된 대응 → 같은 자리 원문을 따로 점역해 확인 → 빗금 뒤 나머지 순으로 찾고, 못 찾으면 None."""
        if word in self.known:
            return self.known[word]
        pending = self.pending.pop(word, [])
        self._fetch(pending)
        for s in pending:
            got = self._T([s])
            if got is not None and (got[0] == word or _loose(got[0]) == _loose(word)):
                self.known[word] = s
                return s
        for s, b in self.tokens:                      # 빗금 뒤에서 줄을 바꾼 나머지: 원문도 빗금 뒤부터
            if b != word and b.endswith(word):
                for j in [k + 1 for k, ch in enumerate(s) if ch == "/"]:
                    got = self._T([s[j:]])
                    if got is not None and got[0] == word:
                        self.known[word] = s[j:]
                        return s[j:]
        return None

    def _with_grade1(self, piece: str, piece_t: str) -> str:
        """통째 점자에서 자른 조각 + 조각이 홀로 서서 생기는 1급 표시 ⠰ (UEB §10.13.2 예시 Al-Azar ⠰⠠⠁⠇⠤).

        조각 원문을 따로 점역한 결과가 ⠰만 더한 꼴일 때만 그것을 쓴다. 그 밖의 차이(go- → ⠛⠕⠤ 등)는 받지 않는다.
        """
        got = self._T([piece_t])
        if got is None:
            return piece
        alone = got[0].replace(" ", BLANK)
        return alone if len(alone) > len(piece) and alone.replace("⠰", "") == piece.replace("⠰", "") else piece

    def _past_line(self, src: str, word: str, points: list, n_soft: int, likely: int, cap: int) -> int | None:
        """글자·숫자뿐인 낱말에서, 윗조각 점자가 cap + MERGE_CELLS칸 이상인 글자 경계 자리(points 번호) 가운데 어림한 첫
        자리에 가장 가까운 것. 그보다 긴 윗조각은 글자를 더해도 MERGE_CELLS칸 넘게 줄지 않으므로 줄에 못 들어간다 (12-29 W30).

        어림한 자리에서 긴 쪽으로 PROBE_STEPS만큼 떨어진 자리들을 한 번에 받아 본다. 찾지 못하면 None(전처럼 모두 시험).
        """
        if not src.isalnum() or likely - n_soft <= PROBE_STEPS[0]:
            return None
        probes = [q for q in (likely - g for g in PROBE_STEPS) if q >= n_soft]
        self._fetch([src[:points[q][0]] for q in probes])
        for q in probes:                                     # 어림한 자리에 가까운 것부터
            got = self._T([src[:points[q][0]]])
            if got is None:
                continue
            up_b = _caps_as_whole(got[0], word) if _all_caps(src) else got[0]
            if len(up_b) >= cap + MERGE_CELLS:
                return q
        return None

    def __call__(self, word: str, cap: int) -> Divided | None:
        """낱말 점자를 그 줄 칸 수(cap) 안에 들어가게 원문 경계에서 나눈 꼴(Divided). 쓸 자리가 없으면 None."""
        src = self.source_of(word)
        if src is None:
            return None
        points = [(i, f) for i, f in _split_points(src, self.cands) if not _cannot_fit(src[:i], cap)]   # W30
        n_soft = sum(not forced for _, forced in points)     # 사전·하이픈 자리에서 끝나면 글자 경계 조각은 보내지 않음
        # 점자/원문 길이 비로 어림해 윗조각이 줄에 안 들어갈 자리 수 — 이만큼은 지나가야 하므로 첫 묶음에 넣는다
        too_long = sum(f and j * len(word) > (cap - 1) * len(src) for j, f in points)
        cut = self._past_line(src, word, points, n_soft, n_soft + too_long, cap)
        if cut is not None:                                  # 그 자리와 더 긴 쪽 글자 경계는 줄에 못 들어감이 확실 (W30)
            points = points[:n_soft] + points[cut + 1:]
            too_long = sum(f and j * len(word) > (cap - 1) * len(src) for j, f in points)
        likely = n_soft + too_long                           # 이 자리부터 윗조각이 들어갈 것으로 어림 — 아랫조각은 여기부터 받음
        fetched, step = 0, FETCH_SPARE
        for k, (i, forced) in enumerate(points):
            if k == fetched:
                size = n_soft if k < n_soft else too_long + step if k == n_soft else step
                step *= 2
                fetched = min(k + min(size, FETCH_POINTS), n_soft if k < n_soft else len(points))
                self._fetch([src[:j] for j, _ in points[k:fetched]]                       # 윗조각은 모두,
                            + [src[j:] for m, (j, _) in enumerate(points[k:fetched], k)     # 아랫조각은 들어갈 법한
                               if m < n_soft or m >= likely])                             # 자리만 (W30)
            up_t, low_t = src[:i], src[i:]
            lower_only = False
            if up_t.endswith("-"):                           # 하이픈 자리: 통째 점자를 그 ⠤ 뒤에서 (F1)
                cut = _hyphen_cell(word, src, i)
                lower_only = cut is not None and (_lower_wordsign_only(word[:cut]) or _lower_wordsign_only(word[cut:]))
                if cut is not None and not lower_only:
                    up_b, low_b = self._with_grade1(word[:cut], up_t), self._with_grade1(word[cut:], low_t)
                    if len(up_b) > cap:
                        continue
                    self.known[low_b] = low_t
                    return Divided(up_b, low_b)
            got = self._T([up_t])                            # 윗조각이 줄에 들어갈 때만 아랫조각을 번역한다 (W30)
            if got is None:
                continue
            up_b = _caps_as_whole(got[0], word) if _all_caps(src) else got[0]
            if len((up_b if up_t.endswith("-") and up_b.endswith(HYPHEN) else up_b + HYPHEN)) > cap:
                continue                                     # 아래 len(upper) > cap 과 같은 판정을 앞당김
            got = self._T([low_t])
            if got is None:
                continue
            low_b = got[0]
            if _all_caps(src):                               # 대문자 낱말·구간 (F2, UEB §8.4.4·§8.5.3)
                low_b = _caps_continued(low_b, word)
            if not up_b or not low_b:
                continue
            if (len(up_b) == 1 and len(up_t) > 1) or (len(low_b) == 1 and len(low_t) > 1):
                continue                                     # ④ 단독 낱말 축약과 같아짐
            if low_b.lstrip("⠠⠰")[:1] in WORD_START_SIGNS and not word.endswith(low_b):
                continue                                     # L3 새 낱말 첫머리 약자
            upper = up_b if up_t.endswith("-") and up_b.endswith(HYPHEN) else up_b + HYPHEN
            if len(upper) > cap:
                continue
            self.known[low_b] = low_t                        # 아랫조각이 또 길면 이 원문으로 다시 나눈다
            note = "사전·하이픈 자리가 없어 원문 글자 경계에서 나눔" if forced else ""
            if lower_only:                                   # §10.13.2 단서 — 어느 낱말까지인지 [확인 필요]
                forced, note = True, "하이픈 자리 조각이 아래 칸 기호뿐이라(UEB §10.13.2 단서) 조각을 다시 점역함 — 확인 필요"
            elif up_t.endswith("-") and upper + low_b != word:  # 하이픈 칸을 못 찾았고 꼴도 바뀜 (§10.13.2)
                forced, note = True, "하이픈 자리의 점자 칸을 찾지 못해 조각을 다시 점역했고, 점자 꼴이 나누기 전과 다름"
            return Divided(upper, low_b, forced, note)
        return None


def _hyphen_cell(word: str, src: str, i: int) -> int | None:
    """원문 src를 하이픈 뒤 i에서 나눌 때, 낱말 점자 word에서 같은 하이픈 ⠤ 칸 바로 뒤 자리 (UEB §10.13.2).

    이미 있는 하이픈에서 나누면 나누기 전 점자 꼴을 그대로 쓰므로 조각을 다시 점역하지 않고 통째 점자를 자른다.
    원문 하이픈 수와 점자의 홀로 선 ⠤ 수가 같을 때만 짝짓는다(⠤가 com 약자이거나 여러 칸 기호의 일부면 None).
    """
    cells = [k for k, c in enumerate(word) if c == HYPHEN and (k == 0 or word[k - 1] not in PREFIX_CELLS)]
    if len(cells) != src.count("-") or len(cells) != word.count(HYPHEN):
        return None
    k = cells[src[:i].count("-") - 1] + 1
    return k if 0 < k < len(word) else None


CAPS = "⠠"
CAPS_END = "⠠⠄"            # 대문자 끝 표시 (UEB §8.5.3)


def _all_caps(src: str) -> bool:
    """원문 낱말의 글자가 두 개 이상이고 모두 대문자인지 — 대문자 낱말 표시나 구간 아래에서 점역되는 낱말."""
    letters = [c for c in src if c.isalpha()]
    return len(letters) >= 2 and all(c.isupper() for c in letters)


def _caps_run(braille: str, at: int) -> int:
    """braille[at:]가 대문자 표시 ⠠ 몇 개로 시작하는지 (⠠⠄ 끝 표시는 셈에서 뺌)."""
    n = 0
    while at + n < len(braille) and braille[at + n] == CAPS and braille[at + n:at + n + 2] != CAPS_END:
        n += 1
    return n


def _caps_as_whole(up_b: str, word: str) -> str:
    """윗조각 첫머리 대문자 표시를 나누기 전 낱말 점자와 같게 — ⠠⠠⠠(구간 시작)·⠠⠠(낱말)·없음(구간 안)."""
    at = up_b.find(CAPS)
    if at < 0 or not word.startswith(up_b[:at]):
        return up_b
    return up_b[:at] + CAPS * _caps_run(word, at) + up_b[at + _caps_run(up_b, at):]


def _caps_continued(low_b: str, word: str) -> str:
    """아랫조각: 대문자 모드가 이어지므로 첫머리 ⠠⠠·⠠를 떼고(UEB §8.4.4, 1급 표시 ⠰는 남김),
    나누기 전 낱말이 구간 끝 표시 ⠠⠄로 끝나면 그 표시를 남긴다(§8.5.3)."""
    at = 1 if low_b.startswith("⠰") else 0
    n = _caps_run(low_b, at)
    if n in (1, 2):
        low_b = low_b[:at] + low_b[at + n:]
    if word.endswith(CAPS_END) and not low_b.endswith(CAPS_END):
        low_b += CAPS_END
    return low_b


LOWER_WORDSIGNS = "⠆⠦⠴⠶"    # be·his·was·were — 낱말 약자로만 쓰는 아래 칸 기호 (UEB §10.5)


def _lower_wordsign_only(piece: str) -> bool:
    """조각이 아래 칸 기호(1·4점 없음)뿐이고 아래 칸 낱말 약자가 들었는지 — UEB §10.13.2 단서.

    「in-depth」 ⠔⠤·「had-enough」 ⠢는 예시에서 그대로 쓰므로(묶음 약자로도 쓰는 기호) 넣지 않는다.
    """
    cells = piece.replace(BLANK, "")
    return bool(cells) and all((ord(c) - 0x2800) & 0x09 == 0 for c in cells) and any(c in LOWER_WORDSIGNS for c in cells)


def _split_points(src: str, cands: dict[str, list[str]]) -> list[tuple[int, bool]]:
    """원문 낱말에서 나눌 자리 (자리, forced) — 시도할 순서대로: 사전 음절 → 하이픈 뒤(L4) → 글자 경계(forced)."""
    lead, core, _ = _split_affixes(src)
    base = len(lead)
    out: list[tuple[int, bool]] = []
    syl = cands.get(core.lower())
    if syl and "".join(syl).lower() == core.lower():
        acc = [sum(len(x) for x in syl[:k]) for k in range(1, len(syl))]
        out += [(base + a, False) for a in reversed(acc)]
    out += [(base + k + 1, False) for k in range(len(core) - 2, 0, -1) if core[k] == "-"]
    chars = [k for k in range(len(core) - 1, 0, -1) if core[k - 1] != "-" and core[k] != "-"]
    # 한 글자 조각은 홀로 점역되면 1급 표시(⠰)나 낱말 축약이 붙기 쉬워(u → ⠰⠥) 글자 경계 중 마지막에
    out += [(base + k, True) for k in chars if 2 <= k <= len(core) - 2]
    out += [(base + k, True) for k in chars if not 2 <= k <= len(core) - 2]
    seen, uniq = set(), []
    for p in out:
        if p[0] not in seen:
            seen.add(p[0])
            uniq.append(p)
    return uniq

"""줄 배치 신호 — 작성자가 문단을 나눈(Enter) 자리에서 앞 문단 끝 줄이 줄 너비를 채웠는지 본다.

끝 줄이 차서 다음 문단 첫 글자(어절 단위 줄 나눔이면 첫 어절)가 들어갈 자리가 없으면 그 나눔은 줄 너비 탓일 수 있다(FULL).
자리가 넉넉히 남았거나 사이에 빈 문단을 두었으면 작성자가 일부러 나눈 것이다(SHORT). 가운데·균등 정렬은 줄 길이를
맞추거나 글자를 세로로 쌓으려 일찍 나누고 빈 문단으로 줄 사이를 벌리는 일이 흔해 SHORT 로 보지 않는다.
어느 쪽인지 오차 안에서 가리지 못하면 "" 다.

글자 폭은 글꼴 자료가 없어 글자 갈래별 비율(_WIDTH, 글자 크기 대비)로 어림하고, 오차 _TOL 안은 가리지 않는다.

파서는 문단마다 Para(첫 줄·끝 줄 조각, 줄 너비, 들여쓰기, 정렬, 한글 줄 나눔 단위)를 만들어 Breaks 에 넘긴다.
줄 배치를 저장하지 않는 형식(DOCX)은 wrap 으로 줄을 나눠 본다.
"""
from dataclasses import dataclass
from typing import List, Optional

from .parsing import FULL_BREAK, SHORT_BREAK

# 글자 크기 대비 폭 — 한글·한자·전각, 빈칸, 숫자, 로마자, ASCII 문장 부호, 그 밖의 기호
_WIDTH = {"wide": 1.0, "space": 0.5, "digit": 0.55, "latin": 0.55, "punct": 0.4, "other": 0.6}
_TOL = 0.08


def lang(ch: str) -> str:
    """글자의 언어 갈래 — 한글 문서 글자 모양의 언어별 값(장평·자간·상대 크기) 열쇠."""
    o = ord(ch)
    if 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F or 0xAC00 <= o <= 0xD7A3:
        return "hangul"
    if 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF:
        return "hanja"
    return "latin" if o < 0x2000 else "symbol"


def _kind(ch: str) -> str:
    if ch.isspace():
        return "space"
    if lang(ch) in ("hangul", "hanja") or 0xFF01 <= ord(ch) <= 0xFF60:
        return "wide"
    if ord(ch) < 128:
        return "digit" if ch.isdigit() else "latin" if ch.isalpha() else "punct"
    return "other"


@dataclass
class Run:
    """같은 글자 모양의 글 조각. size: 글자 크기, ratio: 장평(%), gap: 자간(글자 크기 대비 %) — 언어 갈래별 값이면 dict."""
    text: str
    size: float
    ratio: object = 100
    gap: object = 0

    def widths(self) -> list:
        out = []
        for ch in self.text:
            k = lang(ch)
            r = self.ratio.get(k, 100) if isinstance(self.ratio, dict) else self.ratio
            g = self.gap.get(k, 0) if isinstance(self.gap, dict) else self.gap
            out.append(self.size * (r / 100 * _WIDTH[_kind(ch)] + g / 100))
        return out


def width(runs) -> float:
    return sum(sum(r.widths()) for r in runs)


def _text(runs) -> str:
    return "".join(r.text for r in runs)


def _cut(runs, a: int, b: int) -> list:
    """조각 목록의 글자 [a, b) 만."""
    out, k = [], 0
    for r in runs:
        lo, hi = max(a - k, 0), min(b - k, len(r.text))
        if lo < hi:
            out.append(Run(r.text[lo:hi], r.size, r.ratio, r.gap))
        k += len(r.text)
    return out


@dataclass
class Para:
    """칸 안 문단 하나의 줄 배치. avail 은 끝 줄의 줄 너비(칸 안 여백·문단 여백을 뺀 것), start 는 첫 줄 왼쪽 자리(HWPX 는
    문단 들여쓰기가 들지 않은 값), hang 은 첫 줄에 견준 둘째 줄 자리(내어쓰기면 양수, 들여쓰기면 음수. 한 줄이거나 파서가
    주지 않으면 None), badge 는 글 앞에 글자처럼 놓은 도형(그림 글머리)이 있는지."""
    first: List[Run]
    last: List[Run]
    avail: float
    start: float = 0.0
    align: str = "left"           # left·right·center·justify·distribute
    char_break: bool = False      # 한글을 글자 단위로 줄 나눔 (아니면 어절 단위)
    hang: Optional[float] = None
    badge: bool = False

    @property
    def size(self) -> float:
        return max((r.size for r in self.first + self.last), default=0.0)


def _lead(p: Para) -> float:
    """첫 줄 글이 시작하는 자리 — 들여쓰기 + 앞 빈칸 폭."""
    t = _text(p.first)
    return p.start + width(_cut(p.first, 0, len(t) - len(t.lstrip())))


def _head(p: Para, char_break: bool) -> list:
    """첫 줄의 첫 줄 나눔 단위 — 한글 글자 단위 줄 나눔이면 첫 글자, 아니면 첫 어절."""
    t = _text(p.first)
    a = len(t) - len(t.lstrip())
    if char_break and t[a:a + 1] and lang(t[a]) == "hangul":
        return _cut(p.first, a, a + 1)
    b = a + len(t[a:].split(None, 1)[0]) if t[a:].strip() else a
    return _cut(p.first, a, b)


def _hangs(a: Para, b: Para, space: float) -> bool:
    """b 가 a 에 딸린 둘째 줄인가 — 줄 첫머리에서 시작한 a 보다 b 가 들여 시작한다(글머리 뒤 글에 맞춘 내어쓰기).
    a 도 빈칸으로 밀어 놓은 줄이면(서명란) 들여 쓴 자리는 놓을 자리일 뿐이다."""
    return _lead(b) > _lead(a) + space and _lead(a) - a.start < space


def _opens(p: Para) -> bool:
    """새 문단으로 시작하는 꼴인가 — 첫 줄 글(앞 빈칸 뒤)과 둘째 줄이 서로 다른 자리에서 시작하거나(들여쓰기, 앞 빈칸, 제 내어쓰기)
    도형 글머리로 연다. 앞 줄에 맞춰 이어 적은 글은 줄마다 같은 자리에서 시작한다. 지침 밖 판단: 지침은 원본의 문단 나눔이
    이어 적은 줄인지 가르는 기준을 두지 않는다. 알려진 한계: 한 줄뿐인 문단은 가리지 못하고, 이어 적은 여러 줄이라도 첫 줄
    앞 빈칸이 제 내어쓰기와 맞지 않으면(내어쓰기가 없는 것 포함) 새 문단으로 본다."""
    return p.badge or p.hang is not None and abs(_lead(p) - p.start - p.hang) > p.first[0].size * _WIDTH["space"] / 2


def verdict(a: Para, b: Para, gap: bool = False) -> str:
    """문단 a 다음 문단 b 로 나눈 자리 → SHORT(일부러 나눔)·FULL(끝 줄이 참)·""(가리지 못함). gap: 사이에 빈 문단이 있다.
    b 가 a 에 딸린 둘째 줄(_hangs)이면 SHORT 가 아니다."""
    if a.avail <= 0 or not _text(b.first).strip():
        return ""
    t = _text(a.last)
    used = width(_cut(a.last, 0, len(t.rstrip())))
    space = a.size * _WIDTH["space"]
    need = width(_head(b, a.char_break))      # 앞 문단에 이어졌다면 그 문단의 줄 나눔 단위로 나뉜다
    if not gap and used + space + need > a.avail * (1 + _TOL):
        return FULL_BREAK
    if a.align in ("center", "distribute") or _hangs(a, b, space):
        return ""
    return SHORT_BREAK if gap or used + space + need < a.avail * (1 - _TOL) else ""


def wrap(runs, avail: float, first: float = 0.0, char_break: bool = False) -> tuple:
    """줄 배치를 저장하지 않는 문단 → (첫 줄, 끝 줄) 조각. 줄 너비를 넘는 자리에서 앞 줄 나눔 기회(빈칸 뒤, 글자 단위면
    한글 글자 사이)로 나눈다. first: 첫 줄 들여쓰기(음수면 내어쓰기)."""
    text = _text(runs)
    ws = [w for r in runs for w in r.widths()]
    starts, used, cut, room = [0], 0.0, None, avail - first
    for i, ch in enumerate(text):
        if ch.isspace():
            cut = i + 1
        elif char_break and lang(ch) == "hangul" and i > starts[-1]:
            cut = i
        used += ws[i]
        if used > room and not ch.isspace() and i > starts[-1]:
            k = cut if cut and cut > starts[-1] else i
            starts.append(k)
            used, cut, room = sum(ws[k:i + 1]), None, avail
    return _cut(runs, 0, (starts[1:] + [len(text)])[0]), _cut(runs, starts[-1], len(text))


def carries(a: Para, b: Para, head: Para, gap: bool = False) -> bool:
    """문단 a 다음 b 가 a 의 문장을 이어 적은 줄일 수 있는가 — 사이에 빈 문단이 없고, a 끝 줄이 (오차 _TOL 안에서) 차서 b 첫 줄
    나눔 단위가 들어갈 자리가 넉넉하지 않다. b 가 이 문단 줄의 첫 문단 head 보다 들여 시작하면(앞 줄 글에 맞춘 들여 맞춤) 오차를
    두 배까지 본다 — 들여쓰기는 덧붙는 근거일 뿐 요건이 아니다. 가운데·균등 정렬은 줄 길이를 맞추려 일찍 나누는 일이 흔해
    보지 않는다. 문장·항목이 끝난 자리인지는 글을 보는 쪽(ko paragraphs.join_split_line)이 막는다."""
    if gap or a.avail <= 0 or not _text(b.first).strip() or a.align in ("center", "distribute"):
        return False
    t = _text(a.last)
    used = width(_cut(a.last, 0, len(t.rstrip())))
    space = a.size * _WIDTH["space"]
    need = width(_head(b, a.char_break))
    tol = 2 * _TOL if _lead(b) > _lead(head) + space / 2 else _TOL
    return used + space + need > a.avail * (1 - tol)


class Breaks:
    """문단을 차례로 받아 앞 경계 표지를 내는 상태 (breaks 의 한 걸음씩 판).
    body=True 는 본문 문단 — 앞 문단의 문장을 이어 적은 줄(carries)이면 FULL_BREAK, 아니면 "" 다. 칸 안(body=False)은
    verdict 를 따르되 가리지 못한 자리("")도 carries 면 FULL_BREAK. 어느 쪽이든 새 문단으로 시작하는 꼴(_opens)이면
    앞 줄이 찼어도 FULL_BREAK 가 아니다 — 줄을 채운 소제목·주 다음의 본문이다."""

    def __init__(self, body: bool = False):
        self.seen, self.prev, self.gap, self.body, self.head = False, None, False, body, None

    def step(self, kind: str, fill) -> str:
        """갈래(text·blank·other)와 줄 배치(Para 또는 None) → 이 문단 앞 경계 표지 (verdict)."""
        mark = ""
        if kind == "other":
            self.seen, self.prev, self.gap = False, None, False
        elif kind == "blank":
            self.gap = self.seen
        else:
            if self.body:
                mark = FULL_BREAK if self.prev and fill and carries(self.prev, fill, self.head or self.prev, self.gap) else ""
            else:   # 칸 안 — 가리지 못한 자리도 끝 줄이 거의 찼으면 FULL (칸 줄은 SHORT 만 새 항목으로 가른다, marks.split_items)
                mark = verdict(self.prev, fill, self.gap) if self.prev and fill else ""
                if not mark and self.prev and fill and carries(self.prev, fill, self.head or self.prev, self.gap):
                    mark = FULL_BREAK
            if mark == FULL_BREAK and _opens(fill):
                mark = ""
            if mark != FULL_BREAK:   # 이어 적은 줄이면 들여쓰기는 그 묶음 첫 문단과 견준다
                self.head = fill
            self.seen, self.prev, self.gap = True, fill, False
        return mark


def breaks(paras) -> List[str]:
    """칸 안 문단 차례 [(갈래, Para 또는 None)] → 문단마다 앞 경계 표지 (verdict). 갈래: "text"(글 문단)·"blank"(빈 문단)·
    "other"(개체가 들거나 따로 읽는 문단 — 앞뒤 경계를 가리지 않는다)."""
    s = Breaks()
    return [s.step(kind, fill) for kind, fill in paras]


def with_break(v: tuple, mark: str) -> tuple:
    """글 조각 내용 (글, 크기[, 굵게[, 가운데[, 제목 추정]]]) 에 앞 경계 표지를 여섯째 칸으로 단다 (parsing 「추출 결과」)."""
    v = tuple(v) + (False,) * (5 - len(v))
    return v[:5] + (mark,)


def join(texts: List[str], kinds: List[str]) -> str:
    """칸 문단 글 + 경계 표지 → 칸 글. 경계는 \\n, 표지는 다음 줄 첫머리 (parsing.SHORT_BREAK)."""
    return "".join(texts[:1] + ["\n" + k + t for t, k in zip(texts[1:], kinds)])

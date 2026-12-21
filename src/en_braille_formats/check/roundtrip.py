"""왕복 검증 비교 (층 4, 12-21): 엔진에 넣은 블록 점자 ↔ 완성된 쪽에서 걷어 되찾은 블록 점자.

왕복 검증(RT)은 세 가지를 따로 본다 (12-21 사용자 결정).

| 비교 | 무엇 | 기준 |
|---|---|---|
| ① 점자 | 블록 점자(B1) ↔ 걷어낸 점자(B2) — 서식 엔진이 내용을 보존했나 | 차이 0. 줄 끝 ⠤(나눈 꼴인지 하이픈인지)는 원래 모호하므로 따로 셈 |
| ② 구조 | 블록 종류·순서·원본 쪽 경계 ↔ 되찾은 것 — 종이만 보고 같은 구조로 읽히나 | 모호하지 않은 블록 모두 같음 |
| ③ 글 | 원문(T0) ↔ 역번역(T1) — 번역기 몫 | 지표만 (이 모듈 밖, scripts/roundtrip.py) |

이 모듈은 값만 받는다(엔진·걷어내기를 import하지 않음 — 같은 층). 엔진 쪽 블록은 format_ir(trace=True)의 단위,
되찾은 쪽 블록은 check.unformat.unformat_pages의 결과를 스크립트가 넘긴다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..common.brf import BLANK

# UEB 기호 앞 칸(점 4·45·456·5·46·56·6과 숫자 표시 3456): 여러 칸 기호의 첫 칸이라 그 뒤에서는 낱말을 나누지 않음.
# 줄 끝 ⠤ 앞이 이 칸이면 나눈 꼴이 아니라 기호 가운데를 자른 것 (12-21 점검 S2). 엔진 상수를 빌리지 않고 따로 둠
SIGN_PREFIX = frozenset("⠈⠘⠸⠐⠨⠰⠠⠼")

# 종이만으로는 가를 수 없는 종류 짝 (엔진 종류, 되찾은 종류): 모양이 같음
SAME_LOOK = {
    ("context_break", "heading_center"),      # 가운데 한 줄: 기호 문맥 전환과 가운데 제목 (R01-085·086)
    ("termination", "heading_center"),        # 종결선 (§1.5)
    ("list_item", "para_blocked"),            # 1칸·이월 줄 없음: 목록 항목과 블록 단락
    ("para_blocked", "list_item"),
    ("heading_cell5", "heading_center"),      # 짧은 cell-5 제목이 우연히 가운데 자리
    ("heading_cell7", "heading_center"),
    ("heading_center", "heading_cell5"),      # 가운데 제목이 우연히 5칸에서 시작
    ("heading_center", "heading_cell7"),
    ("heading_center", "title"),              # 본문 1쪽 첫 가운데 줄: 서명 줄과 가운데 제목 (R01-064)
    ("termination", "title"),                 # 표제 없는 문서가 종결선으로 시작
    ("context_break", "title"),
    ("heading_cell5", "title"),               # 표제 없는 문서 1줄(쪽 번호 줄)의 cell 제목은 가운데처럼 보임
    ("heading_cell7", "title"),
    ("title", "heading_cell5"),               # 쪽 번호 줄에서 왼쪽으로 당긴 서명 줄이 5·7칸에서 시작
    ("title", "heading_cell7"),
}
CENTERED = {"title", "heading_center", "context_break", "termination"}
# 시작 칸 1·3과 이월 칸 1·3만으로 놓이는 블록: 빈 줄 없이 이어지면 경계를 종이로 가를 수 없는 때가 있음
# (예: 블록 단락 두 줄 + 들여쓴 단락 한 줄 ↔ 목록 항목 한 줄 + 두 줄 항목)
REGROUP = {"para_indented", "para_blocked", "list_item"}
# 같은 cell 제목이 빈 줄 없이 이어지고(R04-030) 앞 제목 마지막 줄이 꽉 찼으면 한 제목과 가를 수 없음
REGROUP_SAME = {"heading_cell5", "heading_cell7"}


@dataclass
class Piece:
    """비교할 블록 하나: 종류와 점자. hyphens는 되찾은 쪽에서 줄 끝 ⠤째 이어 붙인 자리."""
    kind: str
    braille: str
    hyphens: list[int] = field(default_factory=list)
    cont: bool = False                        # 되찾은 쪽: 쪽 바뀜 표시 앞 단락의 뒷부분
    blank: bool = False                       # 되찾은 쪽: 앞에 빈 줄이 있었음


@dataclass
class Row:
    """짝지은 결과 한 줄. status: same | hyphen(줄 끝 ⠤를 원문과 견주어야 같음) | joined(빈 줄 없이 이어진 가운데 줄
    여럿을 한 블록으로 읽음 — 종이로 가를 수 없음) | braille(점자 다름) | missing(엔진 블록이 되찾아지지 않음) |
    extra(되찾은 블록이 엔진에 없음) | regrouped(빈 줄 없이 이어진 단락·목록 블록들의 점자는 같고 경계만 다름 —
    시작 칸·이월 칸이 1·3칸뿐이라 종이로 가를 수 없음)."""
    status: str
    expected: Piece | None
    got: list[Piece]
    kind: str = ""                            # same | look(종이로 가를 수 없음) | diff
    joined: int = 1                           # 걷어내기가 한 덩이로 읽은 엔진 블록 수(이어진 가운데 줄, R04-009)


@dataclass
class Report:
    rows: list[Row]
    pages_expected: list[str | None]
    pages_got: list[str | None]

    @property
    def braille_ok(self) -> bool:
        """① 점자: 모든 블록이 같거나 줄 끝 ⠤ 모호함만으로 다름."""
        return all(r.status in ("same", "hyphen", "joined", "regrouped") for r in self.rows)

    @property
    def structure_ok(self) -> bool:
        """② 구조: 종류가 같거나 종이로 가를 수 없는 짝뿐이고 원본 쪽 경계가 같음."""
        return self.braille_ok and all(r.kind in ("same", "look") for r in self.rows) and self.pages_ok

    @property
    def pages_ok(self) -> bool:
        return self.pages_expected == self.pages_got

    def count(self, attr: str, value: str) -> int:
        return sum(getattr(r, attr) == value for r in self.rows)


def _resolve(exp: str, got: str, hyphens: list[int]) -> bool:
    """줄 끝 ⠤(hyphens 자리)를 하나씩 남기거나 빼서 got이 exp가 될 수 있는가.

    ⠤마다 남길지(원래 하이픈) 뺄지(나눈 꼴·강제 분할의 ⠤) 두 갈래가 있으므로(단 기호 앞 칸 바로 뒤의 ⠤는 뺄 수 없음, S2), got을 앞에서부터 읽으며 exp에서
    갈 수 있는 자리들의 모임을 들고 간다(엔진 글에도 ⠤가 있는 자리에서 한쪽만 고르면 틀릴 수 있음).
    """
    marks = set(hyphens)
    states = {0}
    for j, c in enumerate(got):
        nxt = {i + 1 for i in states if i < len(exp) and exp[i] == c}
        if j in marks and not (j and got[j - 1] in SIGN_PREFIX):    # 뺄 수 있는 ⠤는 기호 앞 칸 뒤가 아닐 때만 (S2)
            nxt |= states
        if not nxt:
            return False
        states = nxt
    return len(exp) in states


def _merge(pieces: list[Piece]) -> Piece:
    """쪽 바뀜 표시로 나뉜 단락 조각을 하나로(빈칸으로 이음, ⠤ 자리는 옮김)."""
    braille, hyphens = "", []
    for k, p in enumerate(pieces):
        if k:
            braille += BLANK
        hyphens += [len(braille) + h for h in p.hyphens]
        braille += p.braille
    return Piece(pieces[0].kind, braille, hyphens)


def _match(exp: Piece, got: Piece) -> str | None:
    """같으면 same, 줄 끝 ⠤를 원문과 견주어 정해야 같으면 hyphen, 아니면 None."""
    if got.braille == exp.braille:
        return "hyphen" if got.hyphens else "same"       # ⠤가 있었으면 남긴 것도 원문과 견주어 정한 것
    if got.hyphens and _resolve(exp.braille, got.braille, got.hyphens):
        return "hyphen"
    return None


def _kind(exp: str, got: str, cont: bool = False) -> str:
    """cont: 되찾은 블록을 앞 단락의 뒷부분(원본 쪽 사이에서 나뉨)으로 읽었음. 점자 쪽 첫머리에서 시작한 원본 쪽의
    첫 블록은 앞 빈 줄을 두지 않으므로(R01-158) 1칸에서 시작하는 새 블록과 앞 단락의 이어짐을 종이로 가를 수 없다."""
    if exp == got:
        return "same"
    if cont and exp in ("para_blocked", "list_item") and got in ("para_indented", "para_blocked"):
        return "look"
    return "look" if (exp, got) in SAME_LOOK else "diff"


def _family(a: Piece, b: Piece) -> bool:
    return (a.kind in REGROUP and b.kind in REGROUP) or (a.kind == b.kind and a.kind in REGROUP_SAME)


def _regroup(expected: list[Piece], got: list[Piece], i: int, j: int, most: int = 4) -> tuple[int, int] | None:
    """expected[i:i+n]와 got[j:j+m](n+m ≥ 3, 모두 REGROUP 종류, 되찾은 쪽은 빈 줄 없이 붙음)을 빈칸으로 이은 점자가
    같으면 (n, m). 각 쪽 끝 경계는 같아야 하므로 이은 길이가 처음 같아지는 곳에서만 본다."""
    for n in range(1, most + 1):
        if i + n > len(expected) or not _family(expected[i], expected[i + n - 1]):
            return None
        exp = _merge(expected[i:i + n])
        for m in range(1, most + 1):
            if n + m < 3 or j + m > len(got):
                continue
            if not _family(expected[i], got[j + m - 1]) or (m > 1 and got[j + m - 1].blank):
                break
            if _match(exp, _merge(got[j:j + m])):
                return n, m
    return None


def compare(expected: list[Piece], got: list[Piece], pages_expected: list[str | None],
            pages_got: list[str | None], window: int = 6) -> Report:
    """엔진 블록과 되찾은 블록을 차례대로 짝짓는다.

    되찾은 쪽에서 쪽 바뀜 표시 뒤 이어짐(cont) 조각은 앞 조각과 합쳐 본다. 짝이 안 맞으면 앞쪽 window개 안에서
    다시 맞는 곳을 찾아 그 사이를 빠짐(missing)·남음(extra)으로 남긴다.
    """
    rows: list[Row] = []
    i = j = 0
    while i < len(expected) or j < len(got):
        if i >= len(expected):
            rows.append(Row("extra", None, [got[j]]))
            j += 1
            continue
        if j >= len(got):
            rows.append(Row("missing", expected[i], []))
            i += 1
            continue
        exp = expected[i]
        span = 1
        while j + span < len(got) and got[j + span].cont:
            span += 1
        cand = _merge(got[j:j + span])
        status = _match(exp, cand)
        if status is None and span > 1:
            span, status = 1, _match(exp, got[j])
            cand = got[j]
        if status is not None:
            rows.append(Row(status, exp, got[j:j + span], _kind(exp.kind, cand.kind, got[j].cont)))
            i, j = i + 1, j + span
            continue
        # 빈 줄 없이 이어진 가운데 블록 여럿(이어진 제목 R04-009)을 걷어내기는 한 덩이로 읽음
        if exp.kind in CENTERED and got[j].kind in CENTERED:
            n = 2
            while i + n <= len(expected) and all(e.kind in CENTERED for e in expected[i:i + n]):
                joined = Piece(exp.kind, BLANK.join(e.braille for e in expected[i:i + n]))
                if _match(joined, got[j]):
                    rows.append(Row("joined", exp, [got[j]], _kind(exp.kind, got[j].kind), joined=n))
                    i, j = i + n, j + 1
                    break
                n += 1
            else:
                n = 0
            if n:
                continue
        # 빈 줄 없이 이어진 단락·목록 블록 여럿: 점자를 이으면 같고 경계만 다름
        rg = _regroup(expected, got, i, j)
        if rg:
            n, m = rg
            rows.append(Row("regrouped", exp, got[j:j + m], "look", joined=n))
            rows += [Row("regrouped", e, [], "look") for e in expected[i + 1:i + n]]
            i, j = i + n, j + m
            continue
        # 다시 맞는 곳 찾기: 엔진 쪽을 건너뛸까, 되찾은 쪽을 건너뛸까
        skip = None
        for d in range(1, window + 1):
            if i + d < len(expected) and _match(expected[i + d], got[j]):
                skip = ("missing", d)
                break
            if j + d < len(got) and _match(exp, got[j + d]):
                skip = ("extra", d)
                break
        if skip is None:
            rows.append(Row("braille", exp, [got[j]], _kind(exp.kind, got[j].kind, got[j].cont)))
            i, j = i + 1, j + 1
        elif skip[0] == "missing":
            rows += [Row("missing", e, []) for e in expected[i:i + skip[1]]]
            i += skip[1]
        else:
            rows += [Row("extra", None, [g]) for g in got[j:j + skip[1]]]
            j += skip[1]
    return Report(rows, pages_expected, pages_got)

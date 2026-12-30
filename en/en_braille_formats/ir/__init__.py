"""IR 노드 정의와 검증기 (층 1, 할 일 1-2).

틀은 한글 IR과 같은 {meta, body}입니다(2차 기획서 2.2). para·page·heading·break 필드는
확인 요청 C-3의 (안)대로 두고, 결합·마주 보는 쪽의 끝 번호를 담는 page.last를 더했습니다.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import Any


class IRError(ValueError):
    """IR이 형식에 맞지 않을 때. reasons에 위치와 이유를 모두 담는다."""

    def __init__(self, reasons: list[str]):
        """모든 이유를 담아 하나의 오류로 만든다."""
        self.reasons = reasons
        super().__init__("IR이 잘못되었습니다: " + "; ".join(reasons))


@dataclass(frozen=True)
class Meta:
    """문서 정보: 언어, 서명(본문 1쪽 1줄, R01-064), running head 글(R01-070)."""
    language: str = "en"
    title: str | None = None
    running_head: str | None = None
    technical: bool = False       # 기술 자료(수학·과학 등)인가 — 화살표·도형 점역자 주를 둘지 (UEB 3.2.1·3.22.1, 12-29)


@dataclass(frozen=True)
class Page:
    """원본 쪽의 시작. n은 인쇄 쪽 번호 표기, last는 결합·마주 보는 쪽의 끝 번호."""

    n: str | None
    kind: str = "normal"          # normal | combined | facing | unnumbered
    last: str | None = None
    implied: bool = False


@dataclass(frozen=True)
class Para:
    """단락. style은 들여쓴(3-1)·블록(1-1) 단락(R01-079·080), cont·join은 원본 쪽 경계에서 나뉜 단락의 뒷부분 표시."""
    text: str
    style: str = "indented"       # indented(3-1) | blocked(1-1)
    cont: bool = False            # 앞 원본 쪽에서 이어지는 단락의 뒷부분
    join: str | None = None       # cont일 때 앞부분과 잇는 법: space | none


@dataclass(frozen=True)
class Heading:
    """제목. level 1 가운데, 2 cell-5, 3 cell-7 (Section 4, 설정 blocks.heading_*)."""
    text: str
    level: int = 1


@dataclass(frozen=True)
class ListItem:
    """목록 항목 하나. level 2 이상은 1차에서 1단계로 냄(NESTED_LIST)."""
    text: str
    level: int = 1


@dataclass(frozen=True)
class List:
    """단순 목록(1-3, R08). 항목 사이 빈 줄 없음, 목록 앞뒤 빈 줄."""
    items: tuple[ListItem, ...]


@dataclass(frozen=True)
class Footnote:
    """각주. 단락이 여럿이면 text 안에서 줄바꿈(\\n)으로 나눈다."""

    mark: str
    text: str

    @property
    def paras(self) -> list[str]:
        """각주 단락 목록 (빈 줄 뺌). 둘째 단락부터 5-3 (R16-021)."""
        return [p for p in self.text.split("\n") if p.strip()]


@dataclass(frozen=True)
class Break:
    """문맥 전환(R01-084~086) 또는 종결선(R01-028)."""
    kind: str                     # context(문맥 전환) | termination(종결선)
    symbol: str | None = None     # context에서 None이면 빈 줄로 나타냄 (R01-084)


@dataclass(frozen=True)
class Box:
    """상자(7장) — IR 계약의 모양 {"type": "box", "children": [...]}. 상자 안 상자는 BOX_DEPTH단계까지(R07-040).

    validate는 상자를 펴서 위·아래 BoxLine 사이에 자식 노드를 둔다(Document.body에는 Box가 없다). 자식 맨 앞·맨 뒤의
    page 노드는 상자 밖으로 뺀다 — 쪽 바뀜 표시와 상자선 사이 빈 줄(R07-006)보다 상자를 한 덩이로 두는 편이 낫다.
    """
    children: tuple = ()
    title: str | None = None      # 딸린 제목 — 위 상자선 바로 위, 빈 줄 없이 (R07-009, R04-019)
    title_level: int = 1          # 딸린 제목의 제목 수준 (heading.level 과 같음)
    caption: str | None = None    # 캡션·출처 — 아래 상자선 바로 아래 5-5, 빈 줄 없이 (R07-009, §9.5.3)
    color: str | None = None      # 상자 색 — 문서의 상자 색이 다를 때만 여는 상자선 앞에 전사자 주로 (R07-036~038)
    note: str | None = None       # 상자 앞 전사자 주 (§7.4.1 c·d, §7.6.1 — R07-032·035·039)


@dataclass(frozen=True)
class BoxLine:
    """펴진 상자의 위(top)·아래(bottom) 상자선 (R07-003·014). 기호(⠶·⠛, 상자를 품은 바깥 상자는 ⠿)는 블록 만들기가 정한다."""
    edge: str                     # top | bottom
    color: str | None = None      # 위 상자선만 — 상자 색 (Box.color)


@dataclass(frozen=True)
class BoxText:
    """펴진 상자에 딸린 글: note(상자 앞 전사자 주) · title(딸린 제목) · caption(캡션·출처) — Box 의 같은 이름 필드."""
    role: str                     # note | title | caption
    text: str
    level: int = 1                # title 의 제목 수준


@dataclass(frozen=True)
class Table:
    """표. rows가 있으면(병합 없는 단순 표, 12-24) 칸 표나 목록형으로 놓고, 없으면 TABLE_SKIPPED.

    rows: 행마다 칸 글. 칸 안 줄바꿈은 칸 안 단락(목록형의 여러 항목). header_rows: 열 제목 행 수 —
    None이면 원고에 표시가 없어 모름(첫 행을 열 제목으로 보고 알림, 12-24 사용자 결정).
    """
    raw: dict = field(default_factory=dict, compare=False)
    rows: tuple[tuple[str, ...], ...] = ()
    header_rows: int | None = None
    # 복합 표(§11.4.3)의 상위 열 제목: rows와 같은 모양, 칸이 아우르는 열 수(가려진 칸은 0, 그 칸 글은 "").
    # 1보다 큰 값은 header_rows == 2인 표의 첫 행에만 (12-29). 없으면 ()
    spans: tuple[tuple[int, ...], ...] = ()


def cell_paras(text: str) -> list[str]:
    """표 칸 글 → 칸 안 단락(점역 단위) 목록. 빈 칸이면 []."""
    return [p.strip() for p in text.split("\n") if p.strip()]


def _table(node: dict, where: str, errs: list[str]) -> "Table":
    """table 노드. rows가 있으면 행·칸 모양과 header_rows를 확인한다 (12-24)."""
    rows = node.get("rows")
    if rows is None or rows == []:            # 칸 글만 있는 표 (병합 칸 등) → TABLE_SKIPPED
        return Table(raw=node)
    if (not isinstance(rows, list) or len(rows) < 2
            or not all(isinstance(r, list) and all(isinstance(c, str) for c in r) for r in rows)):
        errs.append(f"{where}: table.rows는 글 목록의 목록(2행 이상)이어야 합니다")
        return Table(raw=node)
    if len({len(r) for r in rows}) != 1 or len(rows[0]) < 2:
        errs.append(f"{where}: table.rows의 행마다 칸 수가 같고 2칸 이상이어야 합니다")
        return Table(raw=node)
    head = node.get("header_rows")
    if head is not None and (not isinstance(head, int) or isinstance(head, bool) or not 0 <= head < len(rows)):
        errs.append(f"{where}: table.header_rows는 None 또는 0 이상 행 수 미만의 정수여야 합니다")
    cleaned = tuple(tuple(clean_text(c) for c in r) for r in rows)
    if not any(cell_paras(c) for r in cleaned[1:] for c in r):
        errs.append(f"{where}: table.rows에 열 제목 말고 글이 없습니다")
    spans = _table_spans(node.get("spans"), cleaned, head, where, errs)
    return Table(raw=node, rows=cleaned, header_rows=head, spans=spans)


def _table_spans(spans, rows, head, where: str, errs: list[str]) -> tuple[tuple[int, ...], ...]:
    """table.spans 검사 (12-29 복합 표). 상위 열 제목은 header_rows == 2인 표의 첫 행에만, 가려진 칸은 0이고 글이 없다."""
    if spans is None:
        return ()
    ok = (isinstance(spans, list) and len(spans) == len(rows)
          and all(isinstance(r, list) and len(r) == len(rows[0]) for r in spans)
          and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for r in spans for v in r))
    if not ok:
        errs.append(f"{where}: table.spans는 rows와 같은 모양의 0 이상 정수 목록이어야 합니다")
        return ()
    for k, (sr, tr) in enumerate(zip(spans, rows)):
        if any(v > 1 for v in sr) and (k != 0 or head != 2):
            errs.append(f"{where}: table.spans의 1보다 큰 값은 header_rows가 2인 표의 첫 행에만 둘 수 있습니다")
            return ()
        c = 0
        while c < len(sr):
            v = sr[c]
            if v == 0 or c + v > len(sr) or any(x != 0 or tr[c + j].strip() for j, x in enumerate(sr[c + 1:c + v], 1)):
                errs.append(f"{where}: table.spans 행 {k}의 칸 {c}가 맞지 않습니다 (가려진 칸은 0이고 글이 없어야 함)")
                return ()
            c += v
    return tuple(tuple(r) for r in spans) if any(v != 1 for r in spans for v in r) else ()


@dataclass(frozen=True)
class Image:
    """그림. 1차 범위 밖이라 놓지 않고 IMAGE_SKIPPED."""
    raw: dict = field(default_factory=dict, compare=False)


Node = Page | Para | Heading | List | Footnote | Break | Table | Image | BoxLine | BoxText


@dataclass(frozen=True)
class Document:
    """검증을 지난 IR 문서 (meta + body 노드 목록)."""
    meta: Meta
    body: tuple[Node, ...]


PAGE_KINDS = {"normal", "combined", "facing", "unnumbered"}
PARA_STYLES = {"indented", "blocked"}
JOINS = {"space", "none"}
BREAK_KINDS = {"context", "termination"}
BOX_DEPTH = 2                     # 상자 안 상자까지 (7.6, 12-29 사용자 결정 「기본 + 상자 안 상자」)

MATH_OPEN, MATH_CLOSE = "\\(", "\\)"     # 글 안 수식 구간 표시 (12-17 M1, 사용자 결정: 새 필드 없이 글 안에)


def math_spans(text: str) -> list[tuple[int, int]] | None:
    """글 안 수식 구간 `\\(LaTeX\\)`의 (시작, 끝) 목록. 짝이 안 맞거나 겹치면 None (12-17 M1).

    LaTeX와 같이 `\\\\`는 역빗금 글자 하나라 그 뒤의 ( )는 구간 표시가 아니다 — IR에서 `\\\\(` `\\\\)`는
    원문 글자 `\\(` `\\)`이다(12-17 N2, unescape_literal).
    """
    spans, i, start = [], 0, None
    while i < len(text) - 1:
        two = text[i:i + 2]
        if two == "\\\\":
            i += 2
            continue
        if two == MATH_OPEN:
            if start is not None:
                return None
            start = i
        elif two == MATH_CLOSE:
            if start is None:
                return None
            spans.append((start, i + 2))
            start = None
        else:
            i += 1
            continue
        i += 2
    return spans if start is None else None


LITERAL_OPEN, LITERAL_CLOSE = "\\\\(", "\\\\)"   # IR의 원문 글자 \\( \\) (12-17 N2)


def unescape_literal(text: str) -> str:
    """IR의 `\\\\(` `\\\\)`(원문 글자)를 수식 구간 밖에서 원문 `\\(` `\\)`로 되돌린다 — 번역기에 보낼 때 (12-17 N2).

    수식 구간 안의 `\\\\`는 LaTeX(줄바꿈 등)라 그대로 둔다.
    """
    if LITERAL_OPEN not in text and LITERAL_CLOSE not in text:
        return text
    spans = math_spans(text) or []
    out, prev = [], 0
    for a, b in spans + [(len(text), len(text))]:
        out.append(text[prev:a].replace(LITERAL_OPEN, MATH_OPEN).replace(LITERAL_CLOSE, MATH_CLOSE) + text[a:b])
        prev = b
    return "".join(out)


def has_math(text: str) -> bool:
    """글에 수식 구간이 있는가 (짝이 맞는 것만)."""
    return bool(math_spans(text))


# 입력 정리 (12-17 I1·I2): 보이지 않는 글자는 지우고 붙는 빈칸(U+00A0)은 빈칸으로.
# ueb는 이 글자들을 「ZERO WIDTH SPACE」 같은 긴 전사자 주로 점역한다(산문 예외 검증 nbsp_zwsp).
# 12-28 W47: 방향 표시 글자(U+200E·200F·202A~202E·2066~2069)와 낱말 이음(U+2060)도 지운다.
INVISIBLE = ("\u200b\u200c\u200d\ufeff\u00ad"   # 폭 없는 빈칸·비결합자·결합자·BOM·소프트 하이픈
             "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u2060")
# 보이는 꼴은 같고 줄 바꿈만 막는 글자 → 보통 글자: 붙는 빈칸(I1), 줄 안 바뀌는 하이픈(12-28 W3, Word Ctrl+Shift+-)
SAME_AS = {0x00A0: " ", 0x2011: "-"}
_INVISIBLE_TABLE = {ord(c): None for c in INVISIBLE} | SAME_AS


def clean_text(text: str, *, html_entities: bool = False) -> str:
    """글 정리: 보이지 않는 글자를 지우고 U+00A0을 빈칸으로, U+2011을 하이픈으로 (12-17 I1, 12-28 W3·W47). html_entities면 먼저 `&amp;` 등을 푼다 (I2).

    리더와, 번역기에 보내기 직전(layout.braille_text)에 쓴다. 엔티티 풀기는 원고 종류에 따라 부르는 쪽이 정한다
    (DOCX의 글자 `&amp;`는 원문일 수 있어 리더 기본은 끔).
    """
    if html_entities:
        text = html.unescape(text)
    return text.translate(_INVISIBLE_TABLE)


def _text(node: dict, key: str, where: str, errs: list[str], required: bool = True) -> str | None:
    """노드의 글 값을 읽는다. 숫자는 글로 바꾸고, 없거나 빈 글이면 이유를 errs에 더한다."""
    v = node.get(key)
    if v is None:
        if required:
            errs.append(f"{where}: {key}가 없습니다")
        return None
    if isinstance(v, int) and not isinstance(v, bool):
        v = str(v)
    if not isinstance(v, str) or not clean_text(v).strip():     # 보이지 않는 글자뿐이어도 빈 글 (12-17 N7)
        errs.append(f"{where}: {key}는 비어 있지 않은 글이어야 합니다")
        return None
    return v


def _math_ok(text: str | None, where: str, errs: list[str]) -> str | None:
    """글 안 수식 구간 \\( \\)의 짝이 맞는지 본다. 안 맞으면 이유를 errs에 더한다 (12-17 M1)."""
    if text and math_spans(text) is None:
        errs.append(f"{where}: 수식 구간 \\( \\)의 짝이 맞지 않습니다")
    return text


def _level(node: dict, where: str, errs: list[str]) -> int:
    """노드의 level 값(1 이상 정수)을 읽는다. 잘못되면 이유를 errs에 더하고 1."""
    lv = node.get("level", 1)
    if not isinstance(lv, int) or isinstance(lv, bool) or lv < 1:
        errs.append(f"{where}: level은 1 이상의 정수여야 합니다")
        return 1
    return lv


def _node(node: Any, where: str, errs: list[str]) -> Node | None:
    """IR dict 노드 하나를 검증해 노드 객체로. 잘못된 곳은 모두 errs에 모으고 None."""
    if not isinstance(node, dict):
        errs.append(f"{where}: 노드는 객체여야 합니다")
        return None
    t = node.get("type")
    n0 = len(errs)
    if t == "page":
        kind = node.get("kind", "normal")
        if kind not in PAGE_KINDS:
            errs.append(f"{where}: page.kind는 {sorted(PAGE_KINDS)} 중 하나여야 합니다")
        n = _text(node, "n", where, errs, required=kind != "unnumbered")
        last = _text(node, "last", where, errs, required=kind in ("combined", "facing"))
        if n and last and {numbering_system(n), numbering_system(last)} == {"roman", "arabic"}:
            errs.append(f"{where}: 로마 숫자와 아라비아 숫자 쪽 번호는 결합하지 않습니다 (R01-115): {n}, {last}")
        out = Page(n=n, kind=kind, last=last, implied=bool(node.get("implied", False)))
    elif t == "para":
        text = _text(node, "text", where, errs)          # 수식 짝은 이어지는 단락까지 합쳐 _check_para_math에서
        style = node.get("style", "indented")
        if style not in PARA_STYLES:
            errs.append(f"{where}: para.style는 {sorted(PARA_STYLES)} 중 하나여야 합니다")
        cont = bool(node.get("cont", False))
        join = node.get("join")
        if cont and join not in JOINS:
            errs.append(f"{where}: cont 단락에는 join({sorted(JOINS)})이 필요합니다")
        out = Para(text=text or "", style=style, cont=cont, join=join if cont else None)
    elif t == "heading":
        out = Heading(text=_math_ok(_text(node, "text", where, errs), where, errs) or "",
                      level=_level(node, where, errs))
    elif t == "list":
        items = node.get("items")
        if not isinstance(items, list) or not items:
            errs.append(f"{where}: list.items는 비어 있지 않은 목록이어야 합니다")
            items = []
        parsed = []
        for i, it in enumerate(items):
            w = f"{where}.items[{i}]"
            if not isinstance(it, dict):
                errs.append(f"{w}: 항목은 객체여야 합니다")
                continue
            parsed.append(ListItem(text=_math_ok(_text(it, "text", w, errs), w, errs) or "",
                                   level=_level(it, w, errs)))
        out = List(items=tuple(parsed))
    elif t == "footnote":
        out = Footnote(mark=_text(node, "mark", where, errs) or "",
                       text=_math_ok(_text(node, "text", where, errs), where, errs) or "")
    elif t == "break":
        kind = node.get("kind")
        if kind not in BREAK_KINDS:
            errs.append(f"{where}: break.kind는 {sorted(BREAK_KINDS)} 중 하나여야 합니다")
        sym = node.get("symbol")
        if sym is not None and not isinstance(sym, str):
            errs.append(f"{where}: break.symbol은 글이어야 합니다")
        out = Break(kind=kind or "", symbol=sym)
    elif t == "table":
        out = _table(node, where, errs)
    elif t == "image":
        out = Image(raw=node)
    else:
        errs.append(f"{where}: 알 수 없는 type입니다: {t!r}")
        return None
    return out if len(errs) == n0 else None


_ROMAN = set("ivxlcdm")


def numbering_system(label: str) -> str:
    """쪽 번호 표기의 번호 체계: roman | arabic | mixed (R01-115 결합 판단용)."""
    s = label.strip().lower()
    if s.isdigit():
        return "arabic"
    if s and set(s) <= _ROMAN:
        return "roman"
    return "mixed"


def _check_cont(body: list[Node | None], errs: list[str]) -> None:
    """cont 단락은 page 바로 뒤에 오고, 그 page 앞(각주 제외)에 단락이 있어야 한다 (2차 2.2)."""
    for i, node in enumerate(body):
        if not (isinstance(node, Para) and node.cont):
            continue
        ok = i >= 1 and isinstance(body[i - 1], Page)
        if ok:
            ok = cont_head(body, i) is not None
        if not ok:
            errs.append(f"body[{i}]: cont 단락은 「단락 → page → cont 단락」 순서여야 합니다"
                        " (사이에 상자가 끼면 「단락 → (page) → 상자 → page → cont 단락」, §7.3.6)")


def cont_head(body, i: int) -> tuple[int, bool] | None:
    """cont 단락 body[i]가 잇는 앞 단락 번호와, 사이에 상자가 끼었는지. 순서가 맞지 않으면 None.

    page 바로 앞의 각주는 건너뛴다(2차 2.2). 상자(앞 전사자 주·딸린 제목·캡션 포함)가 끼면 그 앞의 page·각주도 건너뛴다 —
    인쇄 한 쪽 넘는 상자가 본문을 끊은 경우(§7.3.6, R07-022·023)."""
    j, depth, crossed = i - 2, 0, False
    while j >= 0:
        n = body[j]
        if isinstance(n, BoxLine):
            depth += 1 if n.edge == "bottom" else -1
            crossed = True
        elif not (depth > 0 or isinstance(n, (Footnote, BoxText)) or (crossed and isinstance(n, Page))):
            break
        j -= 1
    if j >= 0 and depth == 0 and isinstance(body[j], Para):
        return j, crossed
    return None


def para_chains(body) -> list[list[int]]:
    """단락과 그 뒤를 잇는 cont 단락들(원본 쪽에서 나뉜 한 단락)의 body 번호 묶음 (R01-091)."""
    chains: list[list[int]] = []
    last: dict[int, int] = {}                # 상자 깊이 → 그 깊이의 마지막 사슬 (상자 안 단락은 따로, 12-29)
    depth = 0
    for i, node in enumerate(body):
        if isinstance(node, BoxLine):
            depth += 1 if node.edge == "top" else -1
            continue
        if not isinstance(node, Para):
            continue
        if node.cont and depth in last:
            chains[last[depth]].append(i)
        else:
            chains.append([i])
            last[depth] = len(chains) - 1
    return chains


def chain_text(parts: list[Para]) -> tuple[str, list[int]]:
    """나뉜 단락 조각을 원래 한 단락 글로 잇는다 → (글, 조각마다 시작 자리). join이 space면 빈칸 하나."""
    text, starts = "", []
    for k, p in enumerate(parts):
        if k and p.join == "space":
            text += " "
        starts.append(len(text))
        text += p.text
    return text, starts


def _check_para_math(body: list[Node | None], errs: list[str]) -> None:
    """수식 구간 짝: 단락은 원본 쪽에서 나뉜 조각을 이은 글로 본다 — 쪽 경계가 수식 안이어도 된다
    (§1.10.1 인쇄본을 따름, UPDATE-2024 #3 부호 전환 표시는 쪽 번호 때문에 끝맺지 않음, 12-17 N1)."""
    for ch in para_chains(body):
        parts = [body[i] for i in ch]
        text, _ = chain_text(parts)  # type: ignore[arg-type]
        if text and math_spans(text) is None:
            errs.append(f"body[{ch[0]}]: 수식 구간 \\( \\)의 짝이 맞지 않습니다")


def _nodes(items: list, where: str, errs: list[str], depth: int) -> list[Node | None]:
    """노드 목록을 검증한다. 상자는 펴서 BoxLine 사이에 둔다 (_box)."""
    out: list[Node | None] = []
    for i, n in enumerate(items):
        if isinstance(n, dict) and n.get("type") == "box":
            out.extend(_box(n, f"{where}[{i}]", errs, depth + 1))
        else:
            out.append(_node(n, f"{where}[{i}]", errs))
    return out


def _box(node: dict, where: str, errs: list[str], depth: int) -> list[Node | None]:
    """상자 노드 → [앞 page…, BoxLine(top), 자식…, BoxLine(bottom), 뒤 page…]. 잘못되면 errs에 더하고 []."""
    if depth > BOX_DEPTH:
        errs.append(f"{where}: 상자 안 상자는 {BOX_DEPTH}단계까지입니다 (R07-040)")
        return []
    kids = node.get("children")
    if not isinstance(kids, list) or not kids:
        errs.append(f"{where}: box.children는 비어 있지 않은 목록이어야 합니다")
        return []
    inner = _nodes(kids, f"{where}.children", errs, depth)
    lead: list[Node | None] = []
    while inner and isinstance(inner[0], Page):
        lead.append(inner.pop(0))
    trail: list[Node | None] = []
    while inner and isinstance(inner[-1], Page):
        trail.insert(0, inner.pop())
    if not inner:
        errs.append(f"{where}: box.children에 page 말고 내용이 없습니다")
        return []
    extra = {k: _math_ok(_text(node, k, where, errs, required=False), where, errs)
             for k in ("note", "title", "caption") if node.get(k) is not None}
    color = _text(node, "color", where, errs, required=False) if node.get("color") is not None else None
    level = _level({"level": node.get("title_level", 1)}, f"{where}.title_level", errs)
    before = [BoxText(k, extra[k], level) for k in ("note", "title") if extra.get(k)]
    after = [BoxText("caption", extra["caption"])] if extra.get("caption") else []
    return lead + before + [BoxLine("top", color), *inner, BoxLine("bottom")] + after + trail


def validate(data: dict) -> Document:
    """dict IR을 검사해 Document로 바꾼다. 잘못된 곳을 모두 모아 IRError로 알린다."""
    errs: list[str] = []
    if not isinstance(data, dict):
        raise IRError(["IR은 {meta, body} 객체여야 합니다"])
    meta = data.get("meta", {})
    if not isinstance(meta, dict):
        errs.append("meta는 객체여야 합니다")
        meta = {}
    body = data.get("body")
    if not isinstance(body, list):
        errs.append("body는 목록이어야 합니다")
        body = []
    if not isinstance(meta.get("technical", False), bool):
        errs.append("meta.technical은 참·거짓이어야 합니다")
    nodes = _nodes(body, "body", errs, 0)
    _check_cont(nodes, errs)
    _check_para_math(nodes, errs)
    if errs:
        raise IRError(errs)
    return Document(
        meta=Meta(language=meta.get("language", "en"), title=meta.get("title") or None,
                  running_head=meta.get("running_head") or None, technical=meta.get("technical") is True),
        body=tuple(nodes),  # type: ignore[arg-type]
    )

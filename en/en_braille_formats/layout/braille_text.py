"""블록 단위 점역 — IR을 번역기에 보낼 글로 나누고, 받은 점자를 노드별로 담는다 (층 2, 할 일 1-4·4-3).

2차 기획서 4.1 「점역 단위」, 4.4 문단 중간 쪽 바뀜.
블록 하나 = 점역 단위 하나. 블록끼리 이어 보내지 않는다. 입력은 모두 한 번의 batch로 보낸다.
번역기 약속(Translator)과 구현은 translators(층 1)에 있습니다(12-16 분리).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..alerts import Alerts
from ..brf import BLANK, CONTINUATION, NEM_CLOSE, NEM_OPEN
from .. import ir
from ..translate import Translator, TranslatorError, normalize, split_sentences, unsupported_report, notes_report


@dataclass
class Translated:
    """IR 노드 하나의 점역 결과. units는 노드 안의 점역 단위(목록 항목, 각주 단락 등)별 점자."""

    index: int
    units: list[str]
    mapping: str = "para"           # sentence | para (대응 단위)
    page_split_word: bool = False   # 원본 쪽 경계에서 낱말이 나뉨 (E-1)


@dataclass
class Translation:
    """IR 문서 전체의 점역 결과: 노드별 점자, 서명·running head 점자, 알림, 점역 단위의 (원문, 점자) 쌍."""
    nodes: dict[int, Translated] = field(default_factory=dict)
    title: str | None = None
    running_head: str | None = None
    alerts: Alerts = field(default_factory=Alerts)
    sources: list[tuple[str, str]] = field(default_factory=list)   # 점역 단위 (보낸 글, 점자) — 긴 낱말 나누기용 (12-17 L1)
    # 원고 소프트 하이픈이 나눈 낱말 → 음절 (인쇄본의 음절 나눔, §1.10.1·R01-090, 12-17 N6) — 긴 낱말 나눌 자리 후보
    syllables: dict[str, list[str]] = field(default_factory=dict)
    # ueb-api 점역자 주 알림을 출력 자리에 붙인 것: 항목마다 NOTE_KEYS + where(블록 i·표제·running head) + block(번호나 None).
    # 번역기가 알려 주지 않으면(끔·모름) None (12-29)
    notes: list[dict] | None = None


def _table_texts(node: ir.Table) -> list[str]:
    """표의 점역 단위들: 행 차례로 칸마다 칸 안 단락 (빈 칸은 없음). 쪽 채우기가 같은 차례로 다시 나눈다 (12-24)."""
    return [t for row in node.rows for cell in row for t in ir.cell_paras(cell)]


def _footnote_texts(node: ir.Footnote) -> list[str]:
    """각주의 점역 단위들: 첫 단락은 표시 기호를 붙여서, 둘째 단락부터는 따로."""
    paras = node.paras or [node.text]
    # [확인 필요] 각주 표시 기호와 글을 잇는 법: 원고 표기대로 붙여 보냄 (history.md)
    return [node.mark + paras[0]] + paras[1:]


_ADDRESS_PRINT = ("//", "www.", "@", "\\")    # 컴퓨터 주소로 보는 낱말 (GTM 17.1, layout.lines.ADDRESS_MARKS의 인쇄 글 꼴)


def _print_address(front: str, back: str) -> bool:
    """인쇄 쪽 사이에서 나뉜 낱말(앞 조각 끝 낱말 + 뒤 조각 첫 낱말)이 컴퓨터 주소인가 (12-17 N5)."""
    word = (front.split() or [""])[-1] + (back.split() or [""])[0]
    return any(m in word for m in _ADDRESS_PRINT)


def _find_cut(whole: str, front: str, back: str, sep: str) -> tuple[int, bool]:
    """전체 점자에서 앞·뒤 조각의 경계 자리를 찾는다. (자리, 확실한가)"""
    if whole == front + sep + back:
        return len(front), True
    if front and whole.startswith(front) and whole[len(front):len(front) + len(sep)] == sep:
        return len(front), True
    if back and whole.endswith(back) and (not sep or whole[: len(whole) - len(back)].endswith(sep)):
        return len(whole) - len(back) - len(sep), True
    return -1, False


_LOOSE_SKIP = (BLANK, "⠰")   # 빈칸, 1급 표시 (ueb_technical 조각 점역에서 달라지는 것)


def _loose(braille: str) -> str:
    return "".join(c for c in braille if c not in _LOOSE_SKIP)


def _loose_cut(whole: str, front: str, back: str) -> int:
    """빈칸·⠰을 빼고 비교해 앞 조각이 끝나는 전체 점자 자리. 앞 + 뒤가 전체와 맞지 않으면 -1 (12-17 B)."""
    lf = _loose(front)
    if not lf or _loose(whole) != lf + _loose(back):
        return -1
    n = 0
    for c, ch in enumerate(whole):
        if n == len(lf):
            return c
        if ch not in _LOOSE_SKIP:
            n += 1
    return len(whole) if n == len(lf) else -1


def translate_blocks(doc: ir.Document, translator: Translator, sentence_mapping: bool = False,
                     math_mode: str = "nemeth") -> Translation:
    """IR 문서를 블록 단위로 점역한다. 쪽·표·그림 노드는 점역하지 않는다.

    sentence_mapping이 참이면 단락을 문장으로도 보내 결과를 비교한다(다르면 PARA_ONLY_MAPPING).
    순서: 보낼 글 목록과 계획 만들기 → 번역기 한 번(batch) → 계획대로 블록에 나눠 담기.
    math_mode(설정 translate.math_mode, 12-17 M2): nemeth면 batch 한 번 그대로(ueb 기본 모드가 \\(…\\)를 Nemeth로).
    ueb_technical이면 수식 구간 \\(…\\)이 든 글만 그 모드로 따로 보낸다 — 문서 전체에 걸면 $5가 수식으로 읽힌다.
    """
    out = Translation()
    body = list(doc.body)
    texts, plan, title_k, rh_k = _plan_requests(doc, body, sentence_mapping)
    _ask_literal_misread(out, body, doc.meta)
    _ask_private_use(out, body, doc.meta)

    sent, is_math = _prepare(texts)
    res, unread, notes = _ask_translator(translator, sent, is_math, math_mode)
    if len(res) != len(texts):
        raise TranslatorError("번역기 결과 수가 입력 수와 다릅니다")
    res = [normalize(r) for r in res]
    out.sources = list(zip(sent, res))     # 긴 낱말 나누기는 번역기가 실제로 받은 글로 원문을 찾는다 (12-17 N6)
    out.syllables = _soft_hyphen_syllables(texts)

    for step in plan:
        if step[0] == "units":
            _, i, ks = step
            out.nodes[i] = Translated(i, [res[k] for k in ks])
        elif step[0] == "para":
            _apply_para(out, step, res)
        else:
            _apply_cont(out, body, step, res)
    out.title = res[title_k] if title_k is not None else None
    out.running_head = res[rh_k] if rh_k is not None else None
    _ask_unsupported(out, body, plan, title_k, rh_k, unread)
    out.notes = _locate_notes(body, plan, title_k, rh_k, notes)
    return out


def _output_texts(body: list, plan: list[tuple], title_k: int | None, rh_k: int | None):
    """출력에 쓰는 글 번호와 그 자리: (글 번호, where, 블록 번호). 나뉜 단락은 이은 글(자리는 첫 조각 블록) —
    MATH_UNREAD와 같은 기준 (첫 조각만 따로 보낸 글·쪽 경계용 조각·문장별 글은 보지 않음)."""
    first = {i: ch[0] for ch in ir.para_chains(body) for i in ch}
    split = {ch[0] for ch in ir.para_chains(body) if len(ch) > 1}
    if title_k is not None:
        yield title_k, "표제", None
    if rh_k is not None:
        yield rh_k, "running head", None
    for step in plan:
        if step[0] == "units":
            for k in step[2]:
                yield k, f"블록 {step[1]}", step[1]
        elif step[0] == "para" and step[1] not in split:
            yield step[2], f"블록 {step[1]}", step[1]
        elif step[0] == "cont":
            yield step[3], f"블록 {first[step[1]]}", first[step[1]]


def _locate_notes(body: list, plan: list[tuple], title_k: int | None, rh_k: int | None,
                  notes: list[list[dict]] | None) -> list[dict] | None:
    """번역기가 알린 점역자 주(입력마다)를 출력 자리에 붙인다. 모르면 None (12-29). 나뉜 단락은 이은 글 한 번만."""
    if notes is None:
        return None
    out, seen = [], set()
    for k, where, block in _output_texts(body, plan, title_k, rh_k):
        if k is None or k >= len(notes) or (k, where) in seen:
            continue
        seen.add((k, where))
        out += [dict(n, where=where, block=block) for n in notes[k]]
    return out


def _ask_unsupported(out: Translation, body: list, plan: list[tuple], title_k: int | None, rh_k: int | None,
                     unread: list[list[str]] | None) -> None:
    """ueb가 읽지 못해 글자째 점역한 LaTeX 명령(`\\foo` → ⠸⠩ FOO ⠸⠱)이 있는 블록에 MATH_UNREAD(asks) (12-17).

    출력에 쓰는 글만 본다: 나뉜 단락은 이은 글(위치는 첫 조각 블록), 첫 조각만 따로 보낸 글·쪽 경계용 조각·
    문장별 글은 보지 않는다(깨진 LaTeX라 경고가 나도 출력과 상관없음). 번역기가 알려 주지 않으면(None) 아무것도.
    """
    if not unread:
        return
    first = {i: ch[0] for ch in ir.para_chains(body) for i in ch}
    split = {ch[0] for ch in ir.para_chains(body) if len(ch) > 1}
    where: dict[str, list[str]] = {}

    def note(k: int | None, loc: str) -> None:
        for cmd in (unread[k] if k is not None and k < len(unread) else []):
            if cmd not in where.setdefault(loc, []):
                where[loc].append(cmd)
    note(title_k, "표제")
    note(rh_k, "running head")
    for step in plan:
        if step[0] == "units":
            for k in step[2]:
                note(k, f"블록 {step[1]}")
        elif step[0] == "para" and step[1] not in split:
            note(step[2], f"블록 {step[1]}")
        elif step[0] == "cont":
            note(step[3], f"블록 {first[step[1]]}")
    for loc, cmds in where.items():
        if cmds:
            out.alerts.add("MATH_UNREAD", loc, (),
                           f"ueb가 읽지 못한 LaTeX 명령 {' '.join(cmds)} — 명령 이름이 글자째 점역됨, 사람이 확인")


def _literal_misread(text: str) -> bool:
    """IR의 원문 글자 \\\\( \\\\)를 되돌리면 ueb가 수식으로 읽게 되는가 (12-17 N2).

    ueb는 앞에서부터 \\( 뒤에 오는 \\)를 짝지어 수식으로 읽고(뒤에 짝 없는 \\(가 남아도), 짝 없는 것만 글자로 낸다
    (12-17 확인). 그렇게 센 짝이 IR의 수식 구간보다 많으면 원문 글자가 수식으로 읽힌다.
    """
    if ir.LITERAL_OPEN not in text and ir.LITERAL_CLOSE not in text:
        return False
    want = [text[a:b] for a, b in ir.math_spans(text) or []]
    return _greedy_spans(ir.unescape_literal(text)) != want


def _greedy_spans(text: str) -> list[str]:
    """ueb처럼 앞에서부터 \\( … \\) 짝을 지어(겹침 없이) 수식으로 읽힐 구간 글을 돌려준다.

    짝 수만 세면 원문 글자 \\(가 진짜 수식의 \\)와 짝지어지는 경우(수는 같고 자리가 다름)를 놓친다 (12-17 E).
    """
    out, i, start = [], 0, None
    while i < len(text) - 1:
        two = text[i:i + 2]
        if two == "\\\\":
            i += 2
            continue
        if two == ir.MATH_OPEN and start is None:
            start = i
        elif two == ir.MATH_CLOSE and start is not None:
            out.append(text[start:i + 2])
            start = None
        i += 1
    return out


_MISREAD_PAREN = "원고 글자 \\( \\)가 ueb에서 수식으로 읽힘 — 글자로 전할 입력 꼴이 없음, ueb-api 쪽 요청 필요"
_MISREAD_BRACKET = "원고 글자 \\[ \\]가 ueb에서 수식으로 읽힘 — 글자로 전할 입력 꼴이 없음, ueb-api 쪽 요청 필요"
_BRACKET_PAIR = re.compile(r"(?<!\\)\\\[.*?(?<!\\)\\\]", re.S)


def _bracket_misread(text: str) -> bool:
    """수식 구간 밖에 원문 글자 `\\[ … \\]` 짝이 있어 ueb가 display 수식으로 읽게 되는가 (12-28 W48).
    역빗금 둘(`\\\\[`, LaTeX 줄바꿈)과 짝 없는 하나는 글자로 나가므로 보지 않는다."""
    if "\\[" not in text:
        return False
    spans = ir.math_spans(text) or []
    outside, prev = [], 0
    for a, b in spans + [(len(text), len(text))]:
        outside.append(text[prev:a])
        prev = b
    return bool(_BRACKET_PAIR.search(" ".join(outside)))


def _misread_message(text: str) -> str | None:
    """원문 글자가 ueb에서 수식으로 읽히면 그 설명, 아니면 None. `\\( \\)`(12-17 N2)를 먼저 본다."""
    return _MISREAD_PAREN if _literal_misread(text) else _MISREAD_BRACKET if _bracket_misread(text) else None


def _ask_literal_misread(out: Translation, body: list, meta: ir.Meta | None = None) -> None:
    """원문 글자 \\( \\) · \\[ \\]를 ueb가 수식으로 읽을 블록이면 MATH_UNREAD(asks). 점자는 바꾸지 않는다(R01-002).
    표제·running head도 본다 (12-17 F2, 12-28 W48)."""
    for where, t in (("표제", meta and meta.title), ("running head", meta and meta.running_head)):
        msg = t and _misread_message(t)
        if msg:
            out.alerts.add("MATH_UNREAD", where, (), msg)
    for i, texts in _block_texts(body):
        msg = next((m for m in map(_misread_message, texts) if m), None)
        if msg:
            out.alerts.add("MATH_UNREAD", f"블록 {i}", (), msg)


def _block_texts(body: list):
    """블록마다 (번호, 번역기에 갈 원문 글들). 나뉜 단락은 첫 조각에서 이은 글로 본다."""
    chains = {ch[0]: ch for ch in ir.para_chains(body)}
    for i, node in enumerate(body):
        if isinstance(node, ir.Para) and node.cont:
            continue
        texts = ([ir.chain_text([body[x] for x in chains[i]])[0]] if isinstance(node, ir.Para) else
                 [node.text] if isinstance(node, ir.Heading) else
                 [it.text for it in node.items] if isinstance(node, ir.List) else
                 _footnote_texts(node) if isinstance(node, ir.Footnote) else
                 [node.symbol] if isinstance(node, ir.Break) and node.symbol else   # 문맥 전환 기호 (12-17 G1)
                 [node.text] if isinstance(node, ir.BoxText) else
                 [node.color] if isinstance(node, ir.BoxLine) and node.color else
                 _table_texts(node) if isinstance(node, ir.Table) else [])
        if texts:
            yield i, texts


def _private_use(text: str) -> list[str]:
    """글 안 사용자 정의 영역 글자(U+E000~F8FF, U+F0000~10FFFD)의 코드 표기 (차례대로, 겹치지 않게)."""
    found = [c for c in text if 0xE000 <= ord(c) <= 0xF8FF or ord(c) >= 0xF0000]
    return list(dict.fromkeys(f"U+{ord(c):04X}" for c in found))


def _ask_private_use(out: Translation, body: list, meta: ir.Meta | None = None) -> None:
    """사용자 정의 영역 글자가 든 블록에 PRIVATE_USE_CHAR(asks) (12-29 W46). 기호 글꼴 글자나 PDF에서 옮긴 글리프로,
    글자의 뜻이 원고에 없어 번역기는 「transcriber-defined symbol U+F050」 같은 코드 번호 전사자 주로 점역한다.
    점자는 바꾸지 않고, 뜻을 사람이 확인해 원고 글자를 바꾸게 묻는다."""
    places = [(where, t) for where, t in (("표제", meta and meta.title), ("running head", meta and meta.running_head)) if t]
    places += [(f"블록 {i}", t) for i, texts in _block_texts(body) for t in texts]
    for where, t in places:
        codes = _private_use(t)
        if codes:
            out.alerts.add("PRIVATE_USE_CHAR", where, (),
                           f"사용자 정의 영역 글자 {' '.join(codes[:5])}{' 등' if len(codes) > 5 else ''} — 원고의 기호 글꼴"
                           " 글자로 보임. 번역기가 코드 번호를 읽는 전사자 주로 점역하므로 뜻을 확인해 글자를 바꿔야 함")


def _escape_money(text: str) -> str:
    """수식 구간이 든 글에서 구간 밖의 $를 \\$로 바꾼다. IR 글은 그대로 두고 번역기에 보낼 때만 (12-17 M1 보강).

    ueb는 \\( \\)가 든 글이면 $5 … $10도 수식으로 짝짓는다. \\$는 어느 모드에서나 통화 기호 ⠈⠎로 점역된다(12-17 확인).
    이미 \\$인 것과 수식 구간 안은 건드리지 않는다.
    """
    spans = ir.math_spans(text)
    if not spans:
        return text
    out, prev = [], 0
    for a, b in spans + [(len(text), len(text))]:
        seg = text[prev:a]
        buf = []
        for k, ch in enumerate(seg):
            if ch == "$" and not (k > 0 and seg[k - 1] == "\\"):
                buf.append("\\$")
            else:
                buf.append(ch)
        out.append("".join(buf) + text[a:b])
        prev = b
    return "".join(out)


def _prepare(texts: list[str]) -> tuple[list[str], list[bool]]:
    """IR 글 → 번역기에 보낼 글, 그리고 글마다 수식 구간이 있는지.

    보이지 않는 글자 정리(12-17 I1) → 수식 구간이 든 글은 돈 $ 감싸기(M1 보강, IR의 수식 구간 기준) →
    IR의 원문 글자 \\\\( \\\\)를 원문대로 되돌리기(N2).
    """
    texts = [_math_spaces(ir.clean_text(t)) for t in texts]
    is_math = [ir.has_math(t) for t in texts]
    return [ir.unescape_literal(_escape_money(t) if m else t) for t, m in zip(texts, is_math)], is_math


_MATH_WS = {ord("\n"): " ", ord("\r"): " ", ord("\t"): " "}


def _math_spaces(text: str) -> str:
    """수식 구간 안 줄바꿈·탭을 빈칸으로 (12-17 G2). LaTeX에서 줄 끝·탭은 빈칸과 같은데, ueb는 줄바꿈이 든 구간을
    수식으로 읽지 못하고 글자 `\\(…\\)`로 낸다. 수식 밖 줄바꿈은 그대로 둔다."""
    spans = ir.math_spans(text) or []
    if not spans or not any(c in text for c in "\n\r\t"):
        return text
    out, prev = [], 0
    for a, b in spans:
        out += [text[prev:a], text[a:b].translate(_MATH_WS)]
        prev = b
    return "".join(out + [text[prev:]])


_SHY = "\u00ad"
_KEEP_SHY = {ord(c): None for c in ir.INVISIBLE if c != _SHY} | ir.SAME_AS


def _soft_hyphen_syllables(texts: list[str]) -> dict[str, list[str]]:
    """원고의 소프트 하이픈(U+00AD)이 나눈 낱말 → 음절 목록 (인쇄본의 음절 나눔, §1.10.1·R01-090, 12-17 N6).

    낱말 앞뒤 문장부호는 뗀다(나누기 쪽에서도 떼고 찾음, L2). 소프트 하이픈 자체는 번역기에 보내지 않는다(I1).
    """
    out: dict[str, list[str]] = {}
    for t in texts:
        if _SHY not in t:
            continue
        for tok in t.translate(_KEEP_SHY).split():
            core = tok.strip("".join(ch for ch in tok if not (ch.isalnum() or ch in (_SHY, "-"))) or " ")
            parts = [p for p in core.split(_SHY) if p]
            if len(parts) > 1:
                out["".join(parts)] = parts
    return out


def _reported(translator: Translator, n: int) -> list[list[str]] | None:
    """번역기가 직전 호출에 알린 입력마다 읽지 못한 LaTeX 명령 (Translator 약속의 last_unsupported). 모르면 None."""
    return unsupported_report(getattr(translator, "last_unsupported", None), n)


def _ask_translator(translator: Translator, texts: list[str], is_math: list[bool],
                    math_mode: str) -> tuple[list[str], list[list[str]] | None, list[list[dict]] | None]:
    """번역기에 준비된 글 목록을 보낸다. ueb_technical이면 수식 구간이 든 글만 math_mode를 붙여 따로 (12-17 M2).
    → (점자, 입력마다 읽지 못한 LaTeX 명령 또는 None, 입력마다 점역자 주 알림 또는 None)."""
    if not texts:
        return [], None, None
    math_k = [k for k, m in enumerate(is_math) if m] if math_mode != "nemeth" else []
    if not math_k:
        res = translator.translate(texts)
        return res, _reported(translator, len(texts)), notes_report(getattr(translator, "last_notes", None), len(texts))
    plain_k = [k for k in range(len(texts)) if k not in set(math_k)]
    res: list[str] = [""] * len(texts)
    unread: list[list[str]] | None = [[] for _ in texts]
    notes: list[list[dict]] | None = [[] for _ in texts]
    for ks, kw in ((plain_k, {}), (math_k, {"math_mode": math_mode})):
        if not ks:
            continue
        got = translator.translate([texts[k] for k in ks], **kw)
        if len(got) != len(ks):
            raise TranslatorError("번역기 결과 수가 입력 수와 다릅니다")
        rep = _reported(translator, len(ks))
        nrep = notes_report(getattr(translator, "last_notes", None), len(ks))
        for n, (k, b) in enumerate(zip(ks, got)):
            res[k] = b
            if unread is not None and rep is not None:
                unread[k] = rep[n]
            if notes is not None and nrep is not None:
                notes[k] = nrep[n]
        if rep is None:
            unread = None
        if nrep is None:
            notes = None
    return res, unread, notes


def _plan_requests(doc: ir.Document, body: list, sentence_mapping: bool) -> tuple[list[str], list[tuple], int | None, int | None]:
    """번역기에 보낼 글 목록과, 결과를 블록에 나눠 담을 계획을 만든다.

    계획 항목: ("units", 블록, [글 번호…]) · ("para", 블록, 단락 번호, [문장 번호…]) ·
    ("cont", 블록, 앞 조각 블록, 이은 글 번호, 앞 글 번호, 뒤 글 번호, 수식 감싸기) — 원본 쪽에서 나뉜 단락은 이어서도
    보낸다(R01-091). 수식 구간이 쪽 경계를 건너면 모자란 \\( \\)를 붙여 보낸다(_math_cut_state, 12-17 N1).
    """
    texts: list[str] = []
    plan: list[tuple] = []

    def ask(s: str) -> int:
        """점역할 글을 batch 목록에 더하고 그 번호를 돌려준다."""
        texts.append(s)
        return len(texts) - 1

    chain_of = {i: ch for ch in ir.para_chains(body) for i in ch}
    for i, node in enumerate(body):
        if isinstance(node, ir.Para):
            if node.cont:
                ch = chain_of[i]
                j = ch[ch.index(i) - 1]
                front = body[j]
                sep = " " if node.join == "space" else ""
                wrap = _math_cut_state([body[x] for x in ch], ch.index(i))
                o = ir.MATH_OPEN if wrap[0] else ""
                c = ir.MATH_CLOSE if wrap[2] else ""
                plan.append(("cont", i, j, ask(o + front.text + sep + node.text + c),
                             ask(o + front.text + (ir.MATH_CLOSE if wrap[1] else "")),
                             ask((ir.MATH_OPEN if wrap[1] else "") + node.text + c), wrap))
            else:
                # 수식 구간이 든 단락은 문장으로 나누지 않는다(LaTeX 안의 . 에서 갈라질 수 있음, 12-17 M1)
                sents = split_sentences(node.text) if sentence_mapping and not ir.has_math(node.text) else []
                plan.append(("para", i, ask(node.text), [ask(s) for s in sents] if len(sents) > 1 else []))
        elif isinstance(node, ir.Heading):
            plan.append(("units", i, [ask(node.text)]))
        elif isinstance(node, ir.List):
            plan.append(("units", i, [ask(it.text) for it in node.items]))
        elif isinstance(node, ir.Footnote):
            plan.append(("units", i, [ask(t) for t in _footnote_texts(node)]))
        elif isinstance(node, ir.Break) and node.kind == "context" and node.symbol:
            plan.append(("units", i, [ask(node.symbol)]))
        elif isinstance(node, ir.Table) and node.rows:
            plan.append(("units", i, [ask(t) for t in _table_texts(node)]))   # 칸 안 단락 하나 = 점역 단위 하나 (12-24)
        elif isinstance(node, ir.BoxText):
            plan.append(("units", i, [ask(node.text)]))                       # 상자에 딸린 글 (7장, 12-29)
        elif isinstance(node, ir.BoxLine) and node.color:
            plan.append(("units", i, [ask(node.color)]))                      # 상자 색 이름 (R07-037)
    title_k = ask(doc.meta.title) if doc.meta.title else None
    rh_k = ask(doc.meta.running_head) if doc.meta.running_head else None
    return texts, plan, title_k, rh_k


def _apply_para(out: Translation, step: tuple, res: list[str]) -> None:
    """단락 결과를 담는다. 문장별로도 보냈으면 이은 결과가 같은지 보고, 다르면 PARA_ONLY_MAPPING (E-2)."""
    _, i, k, sks = step
    t = Translated(i, [res[k]])
    if sks:
        if BLANK.join(res[s] for s in sks) == res[k]:
            t.mapping = "sentence"
        else:
            out.alerts.add("PARA_ONLY_MAPPING", f"블록 {i}", (), "문장별 점역을 이은 결과가 단락 통째 점역과 다름 (E-2)")
    out.nodes[i] = t


def _math_cut_state(parts: list, k: int) -> tuple[bool, bool, bool]:
    """나뉜 단락의 k번째 조각과 그 앞 조각: (앞 조각이 수식 안에서 시작, 두 조각 경계가 수식 안, 뒤 조각이 수식 안에서 끝남).

    수식 구간이 인쇄 쪽을 건너면(12-17 N1) 조각만으로는 짝이 맞지 않으므로, 번역기에는 모자란 \\( \\)를 붙여 보내고
    결과에서 붙인 지시자 점자를 걷는다(_unwrap).
    """
    text, starts = ir.chain_text(parts)
    spans = ir.math_spans(text) or []

    def inside(pos: int) -> bool:
        return any(s < pos < e for s, e in spans)
    end_front = starts[k - 1] + len(parts[k - 1].text)
    return inside(starts[k - 1]), inside(end_front), inside(starts[k] + len(parts[k].text))


def _notes_before(body: list, j: int, i: int) -> bool:
    """앞 조각 j가 있는 인쇄 쪽(뒤 조각 i 앞의 쪽 바뀜까지)에 각주가 있는가 — 각주는 그 쪽 끝에 놓인다(R16-012)."""
    start = max((k for k in range(j) if isinstance(body[k], ir.Page)), default=-1)
    return any(isinstance(body[k], ir.Footnote) for k in range(start + 1, i))


def _rest_matches(whole: str, front: str, back: str) -> bool:
    """앞 조각의 마지막 낱말 앞, 뒤 조각의 첫 낱말 뒤가 이은 점역과 같고 그 사이(나뉜 낱말)가 한 낱말인가 (12-17 8차 W1)."""
    pre, _, last = front.rpartition(BLANK)
    first, _, post = back.partition(BLANK)
    if not last or not first:
        return False
    lead = pre + BLANK if pre else ""
    trail = BLANK + post if post else ""
    if not (whole.startswith(lead) and whole.endswith(trail)) or len(lead) + len(trail) >= len(whole):
        return False
    return BLANK not in whole[len(lead):len(whole) - len(trail)]


def _in_nemeth(braille: str, pos: int, opened: bool) -> bool:
    """점자 글의 자리 pos가 Nemeth 수식(여는·닫는 지시자 사이) 안인가. opened: 글이 수식 안에서 시작."""
    depth = 1 if opened else 0
    k = 0
    while k < pos:
        if braille.startswith(NEM_OPEN, k):
            depth, k = 1, k + 2
        elif braille.startswith(NEM_CLOSE, k):
            depth, k = 0, k + 2
        else:
            k += 1
    return depth == 1


def _at_math_edge(front: str, back: str, f_open: bool, n_close: bool) -> bool:
    """빈칸 없는 쪽 경계(join none)가 수식 구간 가장자리(닫는 지시자 뒤·여는 지시자 앞)인가 (12-17 F1).

    그 자리는 나뉜 낱말이 아니라 Nemeth 4.8.2의 줄 바꿀 자리(지시자 옆) — 아무 표시도 붙이지 않는다.
    """
    o = ir.MATH_OPEN if f_open else ""
    spans = ir.math_spans(o + front + back + (ir.MATH_CLOSE if n_close else "")) or []
    cut = len(o) + len(front)
    return any(e == cut or s == cut for s, e in spans)


def _unwrap(braille: str, opened: bool, closed: bool) -> str:
    """_math_cut_state로 붙여 보낸 여는·닫는 switch 지시자 점자를 걷는다."""
    if opened and braille.startswith(NEM_OPEN):
        braille = braille[len(NEM_OPEN):].lstrip(BLANK)
    if closed and braille.endswith(NEM_CLOSE):
        braille = braille[:-len(NEM_CLOSE)].rstrip(BLANK)
    return braille


def _apply_cont(out: Translation, body: list, step: tuple, res: list[str]) -> None:
    """원본 쪽에서 나뉜 단락: 이어서 점역한 결과를 쪽 경계에서 다시 자른다 (R01-091, CUT_UNSURE·PAGE_SPLIT_WORD)."""
    _, i, j, kw, kf, kb, (f_open, cut_in, n_close) = step
    node = body[i]
    whole = _unwrap(res[kw], f_open, n_close)
    front = _unwrap(res[kf], f_open, cut_in)
    back = _unwrap(res[kb], cut_in, n_close)
    sep = BLANK if node.join == "space" else ""
    cut, sure = _find_cut(whole, front, back, sep)
    if not sure and cut_in and sep:
        # 수식 안 빈칸은 Nemeth 점자에서 없어질 수 있다(x + y → X+Y): 빈칸 없이 다시 찾음 (12-17 N1)
        cut, sure = _find_cut(whole, front, back, "")
        sep = "" if sure else sep
    if not sure and sep and whole == front + back:
        # 수식 구간 사이 빈칸은 ueb가 없앤다(⠸⠱⠸⠩): 앞뒤가 빈칸 없이 그대로 이어지면 그 자리 (§1.10.1, 12-17 A)
        cut, sure, sep = len(front), True, ""
    if not sure and cut_in:
        # ueb_technical은 조각만 점역하면 1급 표시 ⠰·빈칸이 달라진다: 둘을 빼고 앞 + 뒤 = 전체면 그 자리 (12-17 B)
        cut = _loose_cut(whole, front, back)
        if cut >= 0:
            sure, sep = True, ""
    word = node.join == "none" and not cut_in and not _at_math_edge(body[j].text, node.text, f_open, n_close)
    # 나뉜 낱말이 이은 점역에서 약자 하나가 되면(w|ith → ⠾) 경계가 없다: E-1 기본값(줄 끝 나눔 규칙 준용) —
    # UEB §10.13은 나눈 자리를 걸치는 약자를 쓰지 않고 조각마다 점역한다(14_section10_contractions.md
    # 「disobedient ⠲⠕⠤ ⠃⠫⠊⠢⠞」). 나뉜 낱말 밖이 이은 점역과 같을 때만 조각 점역을 쓴다 (12-17 8차 W1)
    pieces = not sure and word and _rest_matches(whole, front, back)
    guessed = not sure and not pieces
    if guessed:
        # 경계를 확실히 못 찾음: 원문 길이 비율로 짐작해 가장 가까운 빈칸에서 자름 (CUT_UNSURE). 경계가 수식 밖이면
        # 수식 밖 빈칸으로만 — 여러 칸 지시자·수식 가운데를 자르지 않는다. 낱말을 나누지 않으므로 ⠤도 없음 (12-17 8차 W2)
        full_len = len(body[j].text) + len(node.text)
        guess = round(len(whole) * len(body[j].text) / max(full_len, 1))
        blanks = [c for c in range(1, len(whole)) if whole[c] == BLANK]
        outside = [c for c in blanks if cut_in or not _in_nemeth(whole, c, f_open)]
        cut = min(outside or blanks, key=lambda c: abs(c - guess)) if blanks else len(whole)   # 한 낱말뿐: 앞 쪽에 통째로
        out.alerts.add("CUT_UNSURE", f"블록 {i}", ("R01-091",), "나뉜 문단의 쪽 경계 자리를 확실히 찾지 못함")
    if pieces:
        head, tail = front, back
    else:
        head, tail = whole[:cut], whole[cut + len(sep):] if sure else whole[cut:]
    head, tail = head.rstrip(BLANK), tail.lstrip(BLANK)
    # 수식 안에서 나뉘면 하이픈을 넣지 않는다: Nemeth에서 ⠤는 빼기와 같은 꼴, 쪽 바뀜 표시는 인쇄본 자리에 두고
    # 부호 전환 표시도 끝맺지 않는다 (UPDATE-2024 #3, §1.11.3 e, 12-17 N1)
    address = _print_address(body[j].text, node.text)
    # 앞 조각이 인쇄본 부호(하이픈·줄표·빗금·&·말줄임표·마침표)로 끝나면 낱말이 글자 사이에서 나뉜 것이 아니라 부호 뒤에서
    # 쪽만 바뀐 것 — 인쇄본대로(§1.10.1 「Follow print」) ⠤를 더하지 않는다(well- | known → WELL-, 12-28 W42).
    # 컴퓨터 주소는 그대로 줄 이음 ⠐
    letter_cut = body[j].text.rstrip()[-1:].isalnum()
    split_word = word and not guessed and (letter_cut or address)
    if split_word:
        # E-1 기본값: 줄 끝 나눔 규칙을 준용해 앞 조각 끝에 ⠤ (UEB §10.13), 컴퓨터 주소면 그 줄 끝 나눔 규칙인
        # 줄 이음 ⠐ (GTM 2014 17.2, 12-17 N5) — 주소 안 ⠤는 주소의 하이픈으로 읽힌다 (PAGE_SPLIT_WORD)
        head = head + (CONTINUATION if address else "⠤")
        out.alerts.add("PAGE_SPLIT_WORD", f"블록 {i}", ("R01-091",),
                       "원본 쪽 경계에서 나뉜 " + ("컴퓨터 주소 — 줄 이음 ⠐ (E-1 기본값, GTM 17.2)" if address
                                                else "낱말 (E-1 기본값)"))
    if cut_in and NEM_OPEN in whole and _notes_before(body, j, i):
        # 이 인쇄 쪽 끝(쪽 바뀜 표시 앞)에 각주가 놓인다: 부호 전환 지시자는 주석 앞에서 끝맺고(R16-029, UPDATE-2024 #24,
        # §16.5.1 j — 통합본:9507), 쪽 바뀜 표시 뒤 이어지는 수식은 여는 지시자로 다시 연다((안), 12-17 9차)
        head = head[:-len(NEM_OPEN)].rstrip(BLANK) if head.endswith(NEM_OPEN) else head + BLANK + NEM_CLOSE
        tail = tail[len(NEM_CLOSE):].lstrip(BLANK) if tail.startswith(NEM_CLOSE) else NEM_OPEN + BLANK + tail
    prev = out.nodes.get(j)
    if prev is not None:
        prev.units = [head]
        prev.page_split_word = split_word
    out.nodes[i] = Translated(i, [tail])

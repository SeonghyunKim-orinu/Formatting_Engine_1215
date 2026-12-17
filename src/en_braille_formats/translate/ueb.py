"""블록 단위 점역 — IR을 번역기에 보낼 글로 나누고, 받은 점자를 노드별로 담는다 (층 2, 할 일 1-4·4-3).

2차 기획서 4.1 「점역 단위」, 4.4 문단 중간 쪽 바뀜.
블록 하나 = 점역 단위 하나. 블록끼리 이어 보내지 않는다. 입력은 모두 한 번의 batch로 보낸다.
번역기 약속(Translator)과 구현은 translators(층 1)에 있습니다(12-16 분리).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..common.alerts import Alerts
from ..common.brf import BLANK
from ..model import ir
from .translators import Translator, TranslatorError, normalize, split_sentences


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
    sources: list[tuple[str, str]] = field(default_factory=list)   # 점역 단위 (원문, 점자) — 긴 낱말 나누기용 (12-17 L1)


def _footnote_texts(node: ir.Footnote) -> list[str]:
    """각주의 점역 단위들: 첫 단락은 표시 기호를 붙여서, 둘째 단락부터는 따로."""
    paras = node.paras or [node.text]
    # [확인 필요] 각주 표시 기호와 글을 잇는 법: 원고 표기대로 붙여 보냄 (decisions.md)
    return [node.mark + paras[0]] + paras[1:]


def _find_cut(whole: str, front: str, back: str, sep: str) -> tuple[int, bool]:
    """전체 점자에서 앞·뒤 조각의 경계 자리를 찾는다. (자리, 확실한가)"""
    if whole == front + sep + back:
        return len(front), True
    if front and whole.startswith(front) and whole[len(front):len(front) + len(sep)] == sep:
        return len(front), True
    if back and whole.endswith(back) and (not sep or whole[: len(whole) - len(back)].endswith(sep)):
        return len(whole) - len(back) - len(sep), True
    return -1, False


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

    res = _ask_translator(translator, texts, math_mode)
    if len(res) != len(texts):
        raise TranslatorError("번역기 결과 수가 입력 수와 다릅니다")
    res = [normalize(r) for r in res]
    out.sources = list(zip(texts, res))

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
    return out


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


def _ask_translator(translator: Translator, texts: list[str], math_mode: str) -> list[str]:
    """번역기에 글 목록을 보낸다. ueb_technical이면 수식 구간이 든 글만 math_mode를 붙여 따로 (12-17 M2)."""
    if not texts:
        return []
    texts = [ir.clean_text(t) for t in texts]                     # 보이지 않는 글자 (12-17 I1)
    texts = [_escape_money(t) if ir.has_math(t) else t for t in texts]
    if math_mode == "nemeth":
        return translator.translate(texts)
    math_k = [k for k, t in enumerate(texts) if ir.has_math(t)]
    if not math_k:
        return translator.translate(texts)
    plain_k = [k for k in range(len(texts)) if k not in set(math_k)]
    res: list[str] = [""] * len(texts)
    got = translator.translate([texts[k] for k in plain_k]) if plain_k else []
    if len(got) != len(plain_k):
        raise TranslatorError("번역기 결과 수가 입력 수와 다릅니다")
    for k, b in zip(plain_k, got):
        res[k] = b
    got = translator.translate([texts[k] for k in math_k], math_mode=math_mode)
    if len(got) != len(math_k):
        raise TranslatorError("번역기 결과 수가 입력 수와 다릅니다")
    for k, b in zip(math_k, got):
        res[k] = b
    return res


def _plan_requests(doc: ir.Document, body: list, sentence_mapping: bool) -> tuple[list[str], list[tuple], int | None, int | None]:
    """번역기에 보낼 글 목록과, 결과를 블록에 나눠 담을 계획을 만든다.

    계획 항목: ("units", 블록, [글 번호…]) · ("para", 블록, 단락 번호, [문장 번호…]) ·
    ("cont", 블록, 앞 조각 블록, 이은 글 번호, 앞 글 번호, 뒤 글 번호) — 원본 쪽에서 나뉜 단락은 이어서도 보낸다(R01-091).
    """
    texts: list[str] = []
    plan: list[tuple] = []

    def ask(s: str) -> int:
        """점역할 글을 batch 목록에 더하고 그 번호를 돌려준다."""
        texts.append(s)
        return len(texts) - 1

    for i, node in enumerate(body):
        if isinstance(node, ir.Para):
            if node.cont:
                j = i - 2
                while not isinstance(body[j], ir.Para):
                    j -= 1
                front = body[j]
                sep = " " if node.join == "space" else ""
                plan.append(("cont", i, j, ask(front.text + sep + node.text), ask(front.text), ask(node.text)))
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


def _apply_cont(out: Translation, body: list, step: tuple, res: list[str]) -> None:
    """원본 쪽에서 나뉜 단락: 이어서 점역한 결과를 쪽 경계에서 다시 자른다 (R01-091, CUT_UNSURE·PAGE_SPLIT_WORD)."""
    _, i, j, kw, kf, kb = step
    node = body[i]
    whole, front, back = res[kw], res[kf], res[kb]
    sep = BLANK if node.join == "space" else ""
    cut, sure = _find_cut(whole, front, back, sep)
    if not sure:
        # 경계를 확실히 못 찾음: 원문 길이 비율로 가장 가까운 빈칸에서 자름 (CUT_UNSURE)
        full_len = len(body[j].text) + len(node.text)
        guess = round(len(whole) * len(body[j].text) / max(full_len, 1))
        if sep:
            left, right = whole.rfind(BLANK, 0, guess + 1), whole.find(BLANK, guess)
            cands = [c for c in (left, right) if c > 0]
            guess = min(cands, key=lambda c: abs(c - guess)) if cands else guess
        cut = guess
        out.alerts.add("CUT_UNSURE", f"블록 {i}", ("R01-091",), "나뉜 문단의 쪽 경계 자리를 확실히 찾지 못함")
    head, tail = whole[:cut], whole[cut + len(sep):] if sure else whole[cut:].lstrip(BLANK)
    split_word = node.join == "none"
    if split_word:
        # E-1 기본값: 줄 끝 나눔 규칙(UEB §10.13)을 준용해 앞 조각 끝에 ⠤ (PAGE_SPLIT_WORD)
        head = head + "⠤"
        out.alerts.add("PAGE_SPLIT_WORD", f"블록 {i}", ("R01-091",), "원본 쪽 경계에서 나뉜 낱말 (E-1 기본값)")
    prev = out.nodes.get(j)
    if prev is not None:
        prev.units = [head]
        prev.page_split_word = split_word
    out.nodes[i] = Translated(i, [tail])

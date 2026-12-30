"""영역(사각형 목록) 안 글을 PDF 글자층만으로 짓는다 — 시험지(pdftext)와 공문서(docseg) 두 경로가 같이 쓴다."""
import re

from ..textlayer.eq_geo import eq_objects, resolve_eqs
from ..textlayer.eq_tokens import EQMAP, LABEL, element_tokens, eq_glyphs, inside, is_eq, page_lines
from ..textlayer.symbols_render import inline_symbols
from ..textlayer.textfix import PARTICLE, arrow_spacing, join_primes, join_rows, pdf_text


# 줄머리 번호·표지 — 뒤 내용과 한 칸. 「3.14」 같은 수, 조사가 붙은 본문 참조 「(나)를」「㉠은」은 그대로
# (①·ㄱ. 뒤 한글은 「①이온 결합」처럼 본문 첫 글자라 막지 않는다)
LINE_MARK = re.compile(r"(?m)^(\d{1,3}\.(?=[^\s.,)\d])|[ㄱ-ㅎ]\.(?=[^\s.,)])|[①-⑳](?=\S)"
                       r"|[㉠-㉻](?=\S)(?![을를은는이가의에와과도로])|\(" + LABEL + r"\)(?=[^\s.,)가-힣]))")


def raw_eq(r, mark=False):
    """조립 못 한 수식 구간의 글자를 그대로 — 끝 문장 부호는 수식 밖으로(resolve_eqs 와 같게). mark: 뜻 모를 글꼴 전용 글자(분수선 등)를
    「�」로 — 빼면 「t=d/v」가 「t=d」처럼 맞아 보이는 틀린 식이 된다."""
    t = "".join(EQMAP.get(c, c) for c, _, _ in r).strip()
    t = re.sub("[\ue000-\uf8ff]+", "\ufffd", t) if mark else t
    core = t.rstrip(",. ")
    return f"\\( {core} \\){t[len(core):].strip()}" if core else t


def block_text(page, rects, lines=None, eqo=None, exclude=()):
    """영역(사각형 목록) 안 글을 PDF 텍스트 층만으로 — 칸 좌표만 받는 범용 경로(segment.py).
    조립 못 한 수식 구간은 글자를 그대로 \\( \\) 로 감싼다. 프라임이 끊은 수식은 잇고(join_primes),
    영문·수식 뒤 조사는 붙인다(PARTICLE — 국어 띄어쓰기, PDF 글자 폭 차이로 「P 의」처럼 벌어진 것).
    다시 지은 글의 수식 글자가 영역 안 수식 글자와 다르면 None — 수식 개체는 앞뒤 본문 글자를 따라 통째로 들고 나서
    작게 쪼갠 칸(선택지 번호 하나)에서는 이웃 칸 수식을 끌어오거나 제 수식을 잃는다."""
    lines = inline_symbols(page, page_lines(page)) if lines is None else lines     # sub_marks 는 쓰지 않는다 — 표 칸 작은 글씨 조사까지 수식에 붙인다
    eqo = eq_objects(page) if eqo is None else eqo
    lines = eq_glyphs(lines, eqo)
    toks = element_tokens(lines, rects, exclude=exclude, breaks=True, eqo=eqo)
    runs = [x[1] for x in toks if isinstance(x, tuple) and x[0] == "EQ"]
    key = lambda b: tuple(round(x, 1) for x in b)
    eqk = {key(c[3]) for ln in lines for c in ln if is_eq(c[1]) and c[0].strip()}
    got = {key(b) for r in runs for c, _, b in r if c.strip() and key(b) in eqk}     # 본문 글꼴 앞첨자(text_prescripts)는 빼고 잰다
    want = {k for ln in lines for c in ln if (k := key(c[3])) in eqk and inside(c[3], rects) and not inside(c[3], exclude, pad=0)}
    if got != want:
        return None

    eqs = {id(r): e if e is not None else raw_eq(r) for r, e in zip(runs, resolve_eqs(runs))}
    txt = LINE_MARK.sub(r"\1 ", "\n".join(r[1] for r in join_rows(pdf_text(toks, eqs))))
    return arrow_spacing(PARTICLE.sub("", join_primes(txt)))

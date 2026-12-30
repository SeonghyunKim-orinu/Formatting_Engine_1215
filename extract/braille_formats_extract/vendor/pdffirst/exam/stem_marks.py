"""발문 번호·배점 — 번호를 떼고 다시 붙이며, 번호·배점 글자 사각형을 찾는다."""
import re

from .. import pdfpage

from ..exam import schema as S
from ..textlayer.eq_tokens import inside


def split_number(rows):
    """첫 발문 항목 앞 문항 번호 「N.」을 뗀다 — 번호는 PDF 글과 맞대거나 지을 글이 아니라 다시 붙일 글이다.
    → (rows, (그룹 차례, 번호 숫자, 그 항목 사각형들) 또는 None)"""
    gi = next((i for i, (c, items) in enumerate(rows) if c == "문제(텍스트)" and items and isinstance(items[0][1], str)), None)
    m = S.NUM_HEAD.match(rows[gi][1][0][1]) if gi is not None else None
    if not m:
        return rows, None
    bb, t = rows[gi][1][0]
    rows = [(c, [(bb, t[m.end():])] + items[1:] if i == gi else items) for i, (c, items) in enumerate(rows)]
    return rows, (gi, m[1], bb if bb and isinstance(bb[0], (list, tuple)) else [bb])


def put_number(rows, num):
    """split_number 로 뗀 번호를 그 발문 항목 앞에 다시 붙인다."""
    if not num:
        return rows
    return [(c, [(items[0][0], S.with_number(items[0][1], num[1] + "."))] + items[1:] if i == num[0] else items)
            for i, (c, items) in enumerate(rows)]


def _glyph_box(chars):
    """글자 사각형들의 합. 없으면 None."""
    rs = [c["bbox"] for c in chars]
    return [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)] if rs else None


def points_glyphs(page, mark):
    """배점 글 mark(「[N점]」)와 같은 점수의 배점 글자 사각형들 — 줄 글자에서 POINTS_RE 로 찾는다(span 이 갈리거나 「[3 점]」이어도)."""
    want, out = S.POINTS_RE.fullmatch(mark)[1], []
    for b in pdfpage.text(page, "rawdict")["blocks"]:
        for l in b.get("lines", []):
            chars = [c for s in l["spans"] for c in s["chars"]]
            out += [_glyph_box(chars[m.start():m.end()]) for m in S.POINTS_RE.finditer("".join(c["c"] for c in chars)) if m[1] == want]
    return out


def number_span(page, n, R):
    """발문 영역 R 안 문항 번호 n 의 글자 사각형 — span 첫머리 「n.」 또는 마침표가 다음 span 에 붙은 「n」. 맨 윗줄 맨 왼쪽 것 하나.
    번호 뒤 빈칸 글자까지 번호 몫이고(put_number 가 다시 붙이는 한 칸), 번호와 발문 첫머리가 한 span 이어도 발문 글자는 덮지 않는다."""
    head = re.compile(r"\s*(" + n + r"(?:\s*[.．](?!\d)\s*|\s*$))")
    spans = []
    for b in pdfpage.text(page, "rawdict")["blocks"]:
        for l in b.get("lines", []):
            for sp in l["spans"]:
                m = head.match("".join(c["c"] for c in sp["chars"]))
                r = _glyph_box(sp["chars"][m.start(1):m.end(1)]) if m else None
                if r and inside(r, R, pad=2):
                    spans.append(r)
    top = min((r[1] for r in spans), default=0)
    return [min((r for r in spans if r[1] < top + (r[3] - r[1]) / 2), key=lambda r: r[0])] if spans else []

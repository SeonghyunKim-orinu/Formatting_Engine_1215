"""한컴 수식 글꼴이 든 칸 글을 PDF 로 다시 짓는다(kordoc 은 수식을 제대로 조립하지 못한다).
다시 지은 글의 한글이 kordoc 글과 다르면 kordoc 글을 둔다. 한글 사이 빈칸·줄 꺾임은 kordoc 을 따른다."""
import re

from ..textlayer.blocktext import block_text
from ..textlayer.eq_geo import eq_objects
from ..textlayer.eq_tokens import MATH, inside, is_eq, page_lines
from ..textlayer.symbols_render import inline_symbols
from .common import HANGUL, ITEM_HEAD
from .pagefacts import textblocks

SOFT_NL = "\x02"                                 # 줄 꺾임일 수 있는 줄바꿈 (kordoc 이 가른다)


def kordoc_spacing(t, kt):
    """한글이 같은 두 글 — 한글 사이 조각이 빈칸을 빼면 같고 kordoc 쪽에 수식($)이 없으면 kt(kordoc)를 따른다
    (줄 꺾인 자리, 「ㄴ. B」「24. 6개」 번호 뒤). 수식이 낀 자리는 t 그대로
    (kordoc 은 수식 앞뒤에 원문에 없는 빈칸을 넣는다: 「$x$ 의」). 다만 kordoc 조각에 줄바꿈이 없으면 t 의 줄바꿈은 빈칸."""
    ls = t.split("\n")                      # 진짜 줄 나눔은 지킨다: 앞뒤 줄이 수식만 든 줄(블록 수식)이거나 다음 줄이 항목 표지
    bare = lambda ln: not re.sub(r"[\s,.;:]", "", MATH.sub("", ln))
    hard = [bare(ls[i]) or bare(ls[i + 1]) or ITEM_HEAD.match(ls[i + 1]) for i in range(len(ls) - 1)]
    t = "".join(ln + ("" if i == len(ls) - 1 else "\n" if hard[i] else SOFT_NL) for i, ln in enumerate(ls))
    a, b = HANGUL.split(t), HANGUL.split(kt)
    if len(a) != len(b):
        return t.replace(SOFT_NL, "\n")
    hs = HANGUL.findall(t)
    out = []
    for i, (x, y) in enumerate(zip(a, b)):
        same = "".join(x.replace(SOFT_NL, " ").split()) == "".join(y.split()) and "$" not in y
        out.append(y if same and "\n" not in x                          # 진짜 줄 나눔(\n)이 든 조각은 다시 지은 쪽
                   else re.sub(f"[ \t]*{SOFT_NL}[ \t]*", "\n" if "\n" in y else (y if same and not y.strip() else " "), x))   # 줄 꺾임 자리도 kordoc 을 따른다
        if i < len(hs):
            out.append(hs[i])
    return "".join(out)


class EqText:
    """문서 하나의 수식 칸 다시 짓기 — 쪽마다 글자 줄·수식 개체를 한 번만 만든다.
    boxes: 쪽마다 칸 사각형(큰 칸을 다시 지을 때 그 안 다른 칸 글은 뺀다)."""

    def __init__(self, doc, boxes, stats):
        self.doc, self.boxes, self.stats, self.pages = doc, boxes, stats, {}

    def __call__(self, n, r, kt):
        """쪽 n 의 칸 r 글 — 수식 글꼴이 없으면 kt(kordoc 글) 그대로."""
        page, stats = self.doc[n - 1], self.stats
        if n not in self.pages and not any(is_eq(sp["font"]) and c["c"].strip()
                                           for b in textblocks(page, "rawdict") for ln in b["lines"] for sp in ln["spans"] for c in sp["chars"]):
            self.pages[n] = None                           # 수식 글꼴 글자가 없는 쪽(공문서 대부분)은 줄·수식 개체를 만들지 않는다
        if self.pages.get(n, ...) is None:
            return kt
        if n not in self.pages:
            self.pages[n] = (inline_symbols(page, page_lines(page)), eq_objects(page))
        lines, eqo = self.pages[n]
        if not any(is_eq(c[1]) and c[0].strip() and inside(c[3], [r]) for ln in lines for c in ln):
            return kt
        if "\t" in kt:                         # kordoc 이 단·칸 사이를 탭으로 가른 칸 — 다시 지으면 단이 한 줄로 섞인다
            stats["수식 칸 kordoc 글(탭 구분)"] += 1
            return kt
        area = lambda q: (q[2] - q[0]) * (q[3] - q[1])
        inner = [q for q in self.boxes[n] if q != r and area(q) < area(r) and inside(q, [r], pad=0)]
        t = block_text(page, [r], lines, eqo, exclude=inner)
        if t is None or HANGUL.findall(t) != HANGUL.findall(kt):
            stats["수식 칸 kordoc 글(" + ("수식 글자 어긋남" if t is None else "한글 다름") + ")"] += 1
            return kt
        stats["수식 칸 다시 지음"] += 1
        return kordoc_spacing(t, kt)

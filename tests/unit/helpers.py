"""단위 시험 도우미: BRF로 블록을 만들고 쪽을 채운다."""
from en_braille_formats.common import config
from en_braille_formats.layout import frame, paginator
from en_braille_formats.common.brf import to_brf, to_unicode

CFG = config.load()


def B(kind, brf, **kw):
    return paginator.Block(kind, to_unicode(brf), **kw)


def M(first, last=None, kind="normal"):
    return paginator.PageMark(first, last, kind)


def x(n):
    """꼭 n칸인 낱말(BRF)."""
    return "x" * n


def lines_of(caps):
    """줄마다 꼭 차는 x 낱말들 (BRF)."""
    return " ".join(x(c) for c in caps)


def run(items, cfg=CFG, **kw):
    res = paginator.fill(items, cfg, **kw)
    pages = [frame.apply(p, cfg, kw.get("running_head")) for p in res.pages]
    return res, pages


def brf_pages(pages):
    return [[to_brf(ln) for ln in p] for p in pages]

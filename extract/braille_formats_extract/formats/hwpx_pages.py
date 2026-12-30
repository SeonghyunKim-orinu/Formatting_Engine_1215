"""HWPX 원본 쪽 경계 — 구역 XML 의 문단 줄 배치(linesegarray)·표 칸 크기·쪽 나누기를 pages 모듈의 Para·Table·Section 으로
옮기고 쪽 번호 자리(pages.marks)를 낸다 (2장 2절 2. 3)). 본문 읽기는 hwpx 에 있다.

사용: marks = hwpx_pages.page_marks(z, header.xml 뿌리, 구역 XML 이름 목록, notes)
"""
import xml.etree.ElementTree as etree

from .. import pages
from ..parsing import child, local_name


# 글머리로 쓰는 도형과 그 묶음 (선은 글머리가 아니다)
SHAPES = {"container", "rect", "ellipse", "arc", "polygon", "curve"}
# 본문 흐름에서 자리를 차지하는 개체 — 이런 개체가 있는 문단은 빈 문단이 아니다
_OBJECTS = SHAPES | {"tbl", "pic", "line", "connectLine", "equation", "ole", "switch", "textart", "compose", "dutmal"}


def hwpunit(v) -> int:
    """HWPUNIT 값 — 음수는 32비트 부호 없는 수로 적혀 있다 (4294967123 = −173)."""
    n = int(v or 0)
    return n - (1 << 32) if n >= 1 << 31 else n


def _cell_cut(tc):
    """칸 글이 쪽을 넘긴 수와 마지막 쪽에 놓인 글 높이 — 칸 문단 줄 세로 위치가 작아진 자리가 쪽 넘김이다."""
    sub = child(tc, "subList")
    segs = [x for p in (sub if sub is not None else ()) if local_name(p) == "p"
            for la in (child(p, "linesegarray"),) if la is not None for x in la if local_name(x) == "lineseg"]
    ys = [hwpunit(x.get("vertpos")) for x in segs]
    cut = sum(1 for a, b in zip(ys, ys[1:]) if b < a)
    return cut, (ys[-1] + hwpunit(segs[-1].get("vertsize"))) if segs else 0


def _page_table(tbl, pos):
    """쪽을 넘길 수 있는 표 → pages.Table."""
    rows, cells = {}, []
    for tr in (e for e in tbl if local_name(e) == "tr"):
        for tc in (e for e in tr if local_name(e) == "tc"):
            addr, span, sz = child(tc, "cellAddr"), child(tc, "cellSpan"), child(tc, "cellSz")
            if addr is None or sz is None:
                continue
            r = int(addr.get("rowAddr", "0"))
            cells.append((r, int(span.get("rowSpan", "1") or 1) if span is not None else 1, hwpunit(sz.get("height"))))
            head, cut, tail = rows.get(r, (True, 0, 0))
            c, t = _cell_cut(tc)
            cut, tail = (c, t) if c > cut else (cut, max(tail, t) if c == cut else tail)
            rows[r] = (head and tc.get("header") == "1", cut, tail)
    om = child(tbl, "outMargin")
    margin = lambda k: hwpunit(om.get(k)) if om is not None else 0
    n = max((r + s for r, s, _ in cells), default=0)     # 아래 행이 모두 병합 칸으로 덮이면 그 행에는 칸이 없다
    hs = pages.row_heights(n, cells)
    return pages.Table([(hs[r], *rows.get(r, (False, 0, 0))) for r in range(n)],
                       tbl.get("pageBreak") == "NONE", tbl.get("repeatHeader") == "1",
                       hwpunit(pos.get("vertOffset")) + margin("top"), margin("bottom"))


def _page_para(p, breaks) -> pages.Para:
    """구역 최상위 문단 → pages.Para. 글상자·각주 안(subList)은 본문 흐름 밖이라 보지 않는다.
    breaks: 「문단 앞에서 항상 쪽 나눔」 문단 모양 id."""
    segs = child(p, "linesegarray")
    segs = [x for x in segs if local_name(x) == "lineseg"] if segs is not None else []
    para = pages.Para([hwpunit(x.get("vertpos")) for x in segs], blank=True,
                      new_page=p.get("pageBreak") == "1" or p.get("paraPrIDRef") in breaks)
    if segs:
        para.bottom = hwpunit(segs[-1].get("vertpos")) + hwpunit(segs[-1].get("vertsize"))
        para.next = para.bottom + hwpunit(segs[-1].get("spacing"))
    text = objects = False

    def walk(e):
        nonlocal text, objects
        for c in e:
            n = local_name(c)
            if n == "t" and "".join(c.itertext()).strip():
                text = True
            objects = objects or n in _OBJECTS
            pos = child(c, "pos") if n in ("tbl", "pic") else None
            if pos is not None and pos.get("treatAsChar") == "1" and not segs:
                # 줄 배치 없는 문단의 글자처럼 취급한 표·그림 — 나누지 않는 한 덩이로 앞 덩이 다음에 놓인다
                sz, om = child(c, "sz"), child(c, "outMargin")
                para.tables.append(pages.Table([(hwpunit(sz.get("height")) if sz is not None else 0, False, 0, 0)], True,
                                               top=hwpunit(om.get("top")) if om is not None else 0,
                                               bottom=hwpunit(om.get("bottom")) if om is not None else 0))
            elif n == "tbl" and pos is not None and pos.get("treatAsChar") != "1" \
                    and pos.get("vertRelTo", "PARA") == "PARA" and c.get("textWrap", "TOP_AND_BOTTOM") == "TOP_AND_BOTTOM":
                # 글자처럼 취급한 표는 줄 배치에 이미 들어 있다. 쪽·종이 기준 표는 흐름 밖이다
                para.tables.append(_page_table(c, pos))
            if n == "tbl":
                continue
            if n == "colPr":
                para.cols = int(c.get("colCount", "1") or 1)
            elif n == "newNum" and c.get("numType") == "PAGE":
                para.number = int(c.get("num", "1") or 1)
            if n != "subList":
                walk(c)
    for run in (c for c in p if local_name(c) == "run"):
        walk(run)
    para.blank = not (text or objects)
    # 한글은 개체만 든 문단에 줄 배치를 남기지 않기도 한다. 글이 있거나 빈 문단인데 줄 배치가 없으면 한글이 배치하지
    # 않은 파일(다른 프로그램이 만든 파일 등)이다
    para.known = bool(segs) or objects and not text
    return para


def body_top(root):
    """종이 위 끝에서 본문 위 끝까지 — 위쪽 여백 + 머리말 (pages.body_height 와 같은 쪽 짜임). 모르면 None."""
    pp = next((e for e in root.iter() if local_name(e) == "pagePr"), None)
    mg = child(pp, "margin") if pp is not None else None
    return hwpunit(mg.get("top")) + hwpunit(mg.get("header")) if mg is not None else None


def _page_section(root, breaks):
    """구역 XML → (pages.Section, 쪽 번호를 찍는가)."""
    shown = any(local_name(e) == "pageNum" and e.get("pos", "NONE") != "NONE"
                or local_name(e) == "autoNum" and e.get("numType") == "PAGE" for e in root.iter())
    pp = next((e for e in root.iter() if local_name(e) == "pagePr"), None)
    mg = child(pp, "margin") if pp is not None else None
    height = None
    if mg is not None:
        # 가로 쪽(NARROWLY)은 너비·높이가 세로 쪽 값으로 적혀 있다
        h = int(pp.get("width" if pp.get("landscape") == "NARROWLY" else "height", "0"))
        height = pages.body_height(h, (int(mg.get(k, "0")) for k in ("top", "bottom", "header", "footer")))
    sn = next((e for e in root.iter() if local_name(e) == "startNum"), None)
    start = int(sn.get("page", "0") or 0) if sn is not None else 0
    paras = [_page_para(p, breaks) for p in root if local_name(p) == "p"]
    return pages.Section(height, paras, start or None), shown


def page_marks(z, head, secs, notes):
    """구역 XML 이름 목록 → 구역마다 [최상위 문단마다 그 앞에 둘 쪽 번호 목록] (pages.marks). 쪽을 모르면 None.
    시작 번호는 beginNum·startNum, 새 번호는 newNum. 구역 트리는 하나씩 읽고 버린다."""
    breaks = {e.get("id") for e in head.iter() if local_name(e) == "paraPr"
              and any(local_name(b) == "breakSetting" and b.get("pageBreakBefore") == "1" for b in e.iter())}
    got = [_page_section(etree.parse(z.open(s)).getroot(), breaks) for s in secs]
    begin = next((e for e in head.iter() if local_name(e) == "beginNum"), None)
    return pages.marks([g[0] for g in got], notes, "lineseg", any(g[1] for g in got),
                       int(begin.get("page", "1") or 1) if begin is not None else 1)

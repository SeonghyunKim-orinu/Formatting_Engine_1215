#!/usr/bin/env python3
"""범용 칸 나누기 진입점 — 문서 종류를 가리지 않는 일반 문서(공문서 등) 경로. 시험지는 exam.build·exam.pdftext.pdf_first_rows 경로.
칸(종류·쪽·좌표·읽는 순서)과 글은 kordoc 이 내고, PDF 글자층을 근거로 다듬는다 — 근거 분명한 정리(docseg.cleanup)와
글자 크기·줄 위치로 하는 추정 보정(docseg.refine). 모듈은 docseg/ 참고.

    python3 src/segment.py <pdf> [출력.json]

출력 bbox 는 PyMuPDF 회전 전 쪽 좌표(왼쪽 위 원점) — page.get_text 글자 좌표와 같은 틀.
"""
import collections
import json
import re
import sys
import unicodedata

from . import pdfpage
from .pdfpage import Point, Rect

from .docseg import cleanup, figures, glyphs, pagebreak, refine, symbols, toclines
from .docseg.spaces import respace
from .docseg.eqtext import EqText
from .docseg.common import TEXT_TYPES
from .docseg.kordoc_io import flat, kordoc, rect
from .docseg.marks import markup, put_marks


def blocks(pdf, kd=None, stats=None, unbox=True):
    """PDF → 칸 목록 [{type, page, bbox, text | table, (level, box, source, underline, links, marker, qr)}] (읽는 순서). stats: Counter.
    underline: 글 안 밑줄 자리 [[시작, 끝]], links: [{text, href, at}] — 표 칸에도 같은 열쇠. 글에는 표시 기호를 두지 않는다.
    box: 한 글상자에서 풀어낸 칸 묶음 번호. source="pdf": 그은 선으로 다시 지은 표(덮인 칸은 두지 않는다).
    marker: 칸 첫머리 개조식 항목 기호(□ ○ - ① 1. 등) 원문 그대로.
    qr: 그림 칸 속 QR 값 목록(읽은 값이 있을 때만). 화면에 덮여 안 보이는 그림의 값도 낸다.
    표 칸 blocks: 칸 안에 표가 들면 칸 안 블록 [{type, bbox, text | table}] (읽는 순서, 안쪽 표 칸도 같은 꼴). 칸 text 는 이어 붙인 글.
    parts: 쪽을 넘는 문단의 쪽별 위치 [{page, bbox}], breaks: 다음 쪽이 시작하는 글 자리(page·bbox 는 첫 쪽).
    missing 칸 {type, page, bbox}: 글자를 그림으로 찍어 글자층에 없는 글 자리(글은 없다). 잇달아 빠진 글자 그림마다 하나, 읽는 차례 그 자리.
    unbox: 표 틀을 글로 푼다 — 한 열 표는 글상자 칸으로(cleanup.unbox_tables), 1쪽 머리 띠 표는 문단으로(cleanup.bands).
    False 면 둘 다 표로 둔다 — 받는 쪽이 표 틀을 스스로 가를 때."""
    kd = kordoc(pdf) if kd is None else kd
    stats = collections.Counter() if stats is None else stats
    pno = lambda b: b.get("pageNumber") or (b.get("bbox") or {}).get("page")
    with pdfpage.open(pdf) as doc:
        kd = figures.capped(doc, kd, stats)            # kordoc 그림 상한 뒤 그림 (PDF 그림 개체)
        pictured = {pno(b) for b in flat(kd["blocks"]) if b["type"] == "image" and b.get("bbox")}   # kordoc 이 본 그림대로(아래에서 빼기 전)
        kd = figures.pictures(doc, kd, stats)          # 글자를 그림으로 찍은 글자 그림·보이지 않는 빈 그림은 그림 칸 아님
        bs = list(flat(kd["blocks"]))
        boxes = collections.defaultdict(list)
        for b in bs:
            if b.get("bbox") and pno(b) and b["type"] != "image":
                boxes[pno(b)].append(rect(b["bbox"], doc[pno(b) - 1]))
        text = EqText(doc, boxes, stats)
        out = []
        # kordoc 은 태그 꼴 「<…>」을 지운 글에 글자가 없는 제목을 문단으로 돌리되, 다음 칸과 가운데를 맞춘 장 번호는 남긴다.
        # 그 판정 때 그림은 쪽 끝에 있어 쪽 마지막 글 칸의 다음 칸이 그림이 되고, 그림에 위치가 있으면 장 번호로 잘못 본다
        last = {pno(b): b for b in bs if b["type"] not in ("image", figures.MISSING)}
        for b in bs:
            n = pno(b)
            out.append(_block(b, n, doc, text, last.get(n) is b and n in pictured))
        out = tidy(doc, out, stats, unbox)
        out = figures.place(doc, out, kd, stats)       # 그림 칸 위치 (쪽에 보이는 부분)
    return out


def _block(b, n, doc, text, last_beside_picture):
    """kordoc 칸 하나 → 출력 칸. last_beside_picture: 그림이 있는 쪽의 마지막 글 칸인가(글자 없는 제목을 문단으로 돌린다)."""
    bb = b.get("bbox")
    r = rect(bb, doc[n - 1]) if bb and n and b["type"] != "image" else None   # 그림 위치는 figures.place 가 채운다
    kind = b["type"]
    if kind == "heading" and last_beside_picture and not any(unicodedata.category(c).startswith("L") for c in re.sub(r"<[^>]+>", "", b.get("text", ""))):
        kind = "paragraph"
    x = {"type": kind, "page": n, "bbox": [round(v, 2) for v in r] if r else None}
    if b.get("level") is not None and kind == b["type"]:
        x["level"] = b["level"]
    if b["type"] in TEXT_TYPES and r:
        kt, ul, ln = respace(doc[n - 1], r, *markup(b.get("text", "")))   # kordoc 이 뺀 PDF 빈칸
        put_marks(x, text(n, r, kt), kt, ul, ln)
    elif b["type"] == "table":
        x["table"] = [[_cell(c, n, doc, text) for c in row] for row in b["table"]["cells"]]
    elif b["type"] != figures.MISSING:
        kt, ul, ln = markup(b.get("text", ""))
        put_marks(x, kt, kt, ul, ln)
        if b.get("qr"):
            x["qr"] = b["qr"]                  # 그림 속 QR 값(kordoc 이 읽은 그대로)
    return x


def _cell(c, n, doc, text):
    """kordoc 표 칸 → {text, colSpan, rowSpan, bbox, page(, underline, links)} — bbox·page 는 tidy 가 쓰고 지운다."""
    p = (c.get("bbox") or {}).get("page") or n
    r = rect(c["bbox"], doc[p - 1]) if c.get("bbox") else None
    kt, ul, ln = markup(c.get("text", ""))
    if r:
        kt, ul, ln = respace(doc[p - 1], r, kt, ul, ln)
    x = put_marks({"colSpan": c.get("colSpan", 1), "rowSpan": c.get("rowSpan", 1),
                   "bbox": [round(v, 2) for v in r] if r else None, "page": p},
                  text(p, r, kt) if r else kt, kt, ul, ln)
    if any(b["type"] == "table" and len((b.get("table") or {}).get("cells") or []) >= 2 for b in c.get("blocks") or []):
        # 칸 안 표(2행+) — kordoc 칸 블록을 읽는 순서대로 (text 는 이어 붙인 글). 1행 표는 단추·글상자 배치라 글로 둔다
        x["blocks"] = [_sub(b, p, doc, text) for b in c["blocks"]]
    return x


def _sub(b, n, doc, text):
    """칸 안 블록 → {type, bbox, text | table}. 1행 안쪽 「표」는 글상자·단추 배치라 칸 글을 이은 문단으로."""
    n = b.get("pageNumber") or (b.get("bbox") or {}).get("page") or n
    r = rect(b["bbox"], doc[n - 1]) if b.get("bbox") else None
    y = {"type": b["type"], "bbox": [round(v, 2) for v in r] if r else None}
    cells = (b.get("table") or {}).get("cells") or []
    if b["type"] == "table" and len(cells) >= 2:
        y["table"] = [[{k: v for k, v in _cell(c, n, doc, text).items() if k not in ("bbox", "page")} for c in row] for row in cells]
        return y
    kt, ul, ln = markup(" ".join(c.get("text", "") for c in cells[0] if c.get("text")) if b["type"] == "table" else b.get("text", ""))
    if r and b["type"] != "table":
        kt, ul, ln = respace(doc[n - 1], r, kt, ul, ln)
    y["type"] = "paragraph" if b["type"] == "table" else b["type"]
    return put_marks(y, kt, kt, ul, ln)


def tidy(doc, out, stats, unbox=True):
    """kordoc 칸 보정 — kordoc 은 고치지 않고 결과만 다듬는다. 차례가 뜻을 가진다(앞 단계 결과를 뒤 단계가 쓴다).
    그림 칸·빠짐 칸은 이웃 칸을 보는 규칙이 글 칸끼리 보도록 빼 두었다가 끝난 뒤 kordoc 차례 자리로 되돌린다."""
    pics, rest = [], []
    for x in out:
        if x["type"] in ("image", figures.MISSING):
            pics.append((len(rest), x))                # 그림·빠짐 칸 바로 뒤 칸의 번호
        else:
            x["_flow"] = len(rest)
            rest.append(x)
    out = rest
    out = cleanup.drop_noise(doc, out, stats)          # 쪽 밖 숨은 글·쪽 번호
    out = cleanup.drop_hidden(doc, out, stats)         # 흰 바탕 흰 글자(보이지 않는 글)
    out = cleanup.locate(doc, out, stats)              # 위치 없는 글 칸 → PDF 에서 위치
    out = cleanup.lead_lines(doc, out, stats)          # 표 첫 행으로 든 표 위 글 → 표 앞 칸 (칸 위치로 가르므로 표를 다시 짓기 전)
    out = cleanup.table_notes(doc, out, stats)         # kordoc 이 쪽 꾸밈으로 뺀 표 밑 ※ 주기
    if unbox:
        out = cleanup.unbox_tables(doc, out, stats)    # 글상자 테두리를 읽은 표 → 글 칸
    out = toclines.split(doc, out, stats)              # 한 줄로 섞인 차례 인쇄 줄 나누기
    out = refine.split_merge(doc, out, stats)          # 칸 안 항목 나누기(글상자 칸 포함)·쪼개진 줄 잇기
    local = refine.body_sizes(doc, out)                # 쪽 본문 크기 (글상자 칸은 빼고)
    out = cleanup.rebuild_tables(doc, out, stats)      # 괘선 표 다시 짓기
    out = refine.head_types(doc, out, stats, local)    # 글자 크기로 제목 판정
    out = refine.senders(out, stats)                   # 날짜 아래 발신 명의는 제목 아님
    out = refine.merge(doc, out, stats)                # 제목 판정 뒤 한 번 더 잇기
    out = cleanup.bands(doc, out, stats, unbox)        # 이름표 띠·머리 띠 표 → 한 줄 글
    out = pagebreak.join(doc, out, stats)              # kordoc 이 못 이은 쪽 넘김 문단 잇기
    out = pagebreak.mark(doc, out, stats)              # 쪽 넘김 문단의 뒤 쪽 위치·쪽 바뀜 자리 (기호 되살림 전, PDF 글자와 맞춘다)
    out = glyphs.restore(doc, out, stats)              # U+F000 검은 번호 기호 → ❶ (kordoc 이 지운 것)
    out = symbols.restore(doc, out, stats)             # Wingdings 사설 영역 글자 → 유니코드 (칸 나누기가 PDF 줄 글자와 맞춰 본 뒤)
    refine.items(out, stats)                           # 항목 기호(원문 그대로, 단계는 매기지 않음)
    out = refill(out, pics, rest)
    return refine.item_groups(out, stats)              # 「가.」 제목 다시 보기 (딸린 그림까지 제자리에 온 뒤)


def refill(out, pics, before):
    """빼 둔 그림 칸 [(뒤 칸 번호, 칸)] 을 그 뒤 칸 앞에 되돌린다. 뒤 칸이 앞 칸에 이어 붙었거나 빠졌으면 그다음 남은 칸 앞.
    before: 다듬기 전 글 칸(번호 _flow). 다듬기가 새로 지은 칸은 빠진 칸 자리 안에 들면 그 칸을 풀어 지은 것이라 그 번호를 받고,
    아니면 앞 칸에 덧붙인 것이라 번호 없이 앞 칸을 따른다."""
    kept = {id(x) for x in out}
    gone = [x for x in before if id(x) not in kept and x.get("bbox")]
    res, i = [], 0
    for x in out:
        k = x.pop("_flow", None)
        if k is None and x.get("bbox"):
            a = x["bbox"]
            c = Point((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
            k = next((g["_flow"] for g in gone if g["page"] == x["page"] and Rect(g["bbox"]).contains(c)), None)
        while k is not None and i < len(pics) and pics[i][0] <= k:
            res.append(pics[i][1])
            i += 1
        res.append(x)
    return res + [x for _, x in pics[i:]]




if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("자체 시험은 tests/selftest_segment.py")
    else:
        st = collections.Counter()
        res = blocks(sys.argv[1], stats=st)
        s = json.dumps(res, ensure_ascii=False, indent=1)
        if len(sys.argv) > 2:
            with open(sys.argv[2], "w") as f:
                f.write(s)
            print(" · ".join(f"{k} {v}" for k, v in sorted(st.items())) or "수식 칸 없음")
        else:
            print(s)

"""근거가 분명한 정리 — 쪽 밖 글·쪽 번호 빼기, 위치 되살리기, 표 첫 행으로 든 표 위 글 되돌리기, 글상자 테두리를 읽은 표 풀기, 괘선으로 표 다시 짓기.
(글상자를 풀 때 칸 제목 여부만은 글자 크기로 정한다.)"""
import collections
import re

from .. import pdfpage
from ..pdfpage import Point, Rect

from ..textlayer.eq_tokens import page_drawings, page_lines
from ..textlayer.tables import span_grid
from .common import HANGUL, HEAD_RATIO, ITEM, ITEM_HEAD, TEXT_TYPES
from .marks import relocate
from .pagefacts import char_lines, size, textblocks, visible
from .refine import demote, line_text

PAGE_NO = re.compile(r"\s*(?:[-–—]\s*)?(?:\d{1,4}|[ivxlcIVXLC]{1,6})(?:\s*/\s*\d{1,4})?(?:\s*[-–—])?\s*")
MARGIN = (0.08, 0.90)                             # 쪽 번호가 놓이는 위·아래 띠 (쪽 높이 비율)
KORDOC_BAND = 0.12                               # kordoc 이 머리글·바닥글을 찾는 위·아래 띠 (쪽 높이 비율)
SIDE_GAP = 30.0                                  # 이 거리 안에 나란히 놓인 칸 = 한 표의 이웃 열 (모아찍기 면의 옆 쪽은 더 멀다)


def drop_noise(doc, out, stats):
    """쪽 밖(CropBox 밖) 숨은 글 칸, 위·아래 띠의 쪽 번호 칸을 뺀다."""
    kept = []
    for x in out:
        if x.get("bbox"):
            r, vis = Rect(x["bbox"]), visible(doc[x["page"] - 1])
            if (r & vis).get_area() < 0.5 * r.get_area() if r.get_area() else not vis.contains(Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)):
                stats["쪽 밖 칸 뺌"] += 1
                continue
            cy = (r.y0 + r.y1) / 2 / vis.height
            if x.get("text") is not None and PAGE_NO.fullmatch(x["text"]) and (cy < MARGIN[0] or cy > MARGIN[1]):
                stats["쪽 번호 칸 뺌"] += 1
                continue
        kept.append(x)
    return kept


def hidden_spans(page):
    """보이지 않는 흰 글자 조각 [(사각형, 글)] — 흰 바탕 위이거나 뒤에 그린 그림 밑에 깔린 것(로고 자리 이름 등)."""
    out, log, opaque = [], None, None
    for b in textblocks(page, "dict"):
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                t, r = sp["text"].strip(), Rect(sp["bbox"])
                if not t or sp["color"] != 0xFFFFFF:
                    continue
                pm = pdfpage.pixmap(page, clip=r + (0.5, 0.5, -0.5, -0.5), dpi=72)   # 가장자리는 이웃 그림이 번지므로 뺀다
                px = pm.samples
                if all(px[k] >= 235 for k in range(0, len(px)) if (k % pm.n) < 3):
                    out.append((r, t))
                    continue
                log = pdfpage.paint_log(page) if log is None else log
                at = next((k for k, (kind, q) in enumerate(log) if "text" in kind and (Rect(q) & r).get_area() >= 0.8 * r.get_area()), None)
                if opaque is None:                     # 투명 그림(SMask)은 덮지 않는다
                    opaque = [Rect(i["bbox"]) for i in pdfpage.image_info(page, xrefs=True)
                              if i["xref"] and pdfpage.opaque_image(page, i["xref"])]
                if at is not None and any(kind == "fill-image" and (Rect(q) + (-1, -1, 1, 1)).contains(r)
                                          and any(abs(Rect(q).x0 - o.x0) < 1 and abs(Rect(q).y0 - o.y0) < 1 for o in opaque)
                                          for kind, q in log[at + 1:]):
                    out.append((r, t))
    return out


def _drop_word(y, h):
    """칸 y 글에서 낱말 h 하나를 빼고 밑줄·링크 자리를 옮긴다 → 뺐는가."""
    t = y["text"]
    new = re.sub(rf"(?:(?<=\s)|^){re.escape(h)}(?=\s|$)\s*", "", t, count=1)
    if new == t:
        return False
    if y.get("underline") or y.get("links"):
        ul, ln = relocate(new, t, y.pop("underline", []), y.pop("links", []))
        if ul:
            y["underline"] = ul
        if ln:
            y["links"] = ln
    y["text"] = new
    return True


def drop_hidden(doc, out, stats):
    """칸·표 칸 글에서 보이지 않는 글을 뺀다 — 칸 상자 안에 놓인 흰 바탕 흰 글자 조각이 칸 글에 한 낱말로 들어 있을 때만."""
    pages = {}
    for x in out:
        for y in [x] + [c for row in x.get("table") or [] for c in row]:
            t, bb = y.get("text"), y.get("bbox")
            if not t or not bb:
                continue
            n = y.get("page") or x["page"]
            if n not in pages:
                pages[n] = hidden_spans(doc[n - 1])
            for r, h in pages[n]:
                if Rect(bb).contains(Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)) and _drop_word(y, h):
                    y["_hid"] = y is x           # 표 칸은 비어도 둔다
                    stats["보이지 않는 글 뺌"] += 1
    for x in out:
        for c in [c for row in x.get("table") or [] for c in row]:
            c.pop("_hid", None)
    return [x for x in out if not (x.pop("_hid", None) and x["type"] in TEXT_TYPES and not x["text"])]


LABEL = re.compile(r"\s*(?:(?:붙\s*임|참\s*고|첨\s*부|별\s*첨|서\s*식)\s*\d{0,2}|\d{1,2}|[Ⅰ-Ⅹ]|[IVX]{1,4})\s*")
WORD_LABEL = re.compile(r"\s*(?:붙\s*임|참\s*고|첨\s*부|별\s*첨|서\s*식)\s*\d{0,2}\s*")   # 낱말 이름표 — 숫자만 든 색 동그라미(설명서 단계 번호)는 띠가 아니다
HEAD_BAND = 0.25                                 # 1쪽 위 이 비율 안의 짧은 표 = 머리 띠


def boxed_label(doc, x):
    """글 칸이 낱말 이름표(「참 고」「붙임 1」) + 제목 한 줄이고, 이름표만 색 채운 상자 안에 있는가 — 표로 안 잡힌 이름표 띠."""
    t = x.get("text") or ""
    m = WORD_LABEL.match(t)
    if not x.get("bbox") or not m or "\n" in t or not 2 <= len(t[m.end():].strip()) <= 80:
        return False
    page, r = doc[x["page"] - 1], Rect(x["bbox"])
    for b in textblocks(page, "dict", clip=r + (-2, -2, 2, 2)):
        for ln in b.get("lines", []):
            if WORD_LABEL.fullmatch("".join(sp["text"] for sp in ln["spans"])):
                q = Rect(ln["bbox"])
                return any(d.get("fill") and min(d["fill"]) < 0.9 and d["rect"].contains(q)      # 흰 채움은 색 상자 아님 and not d["rect"].contains(r)
                           for d in page_drawings(page) if d["rect"].intersects(q))
    return False


def bands(doc, out, stats, head=True):
    """띠 모양 표 → 글 (교정사 BRF 는 띠를 표로 옮기지 않고 칸 글을 빈칸으로 이어 한 줄로 쓴다).
    이름표 띠: 1행에 글 칸 둘, 첫 칸이 「붙임 1」「참 고」「1」「Ⅰ」 → 제목 「붙임 1 제목」. 숫자 이름표는 앞뒤 칸이 열 수 같은 1행 표가 아닐 때만
    (kordoc 이 표를 행마다 따로 낸 번호 행과 가른다).
    머리 띠: 1쪽 첫 제목보다 위, 쪽 높이 25% 안, 1~2행·빈 칸 포함 4열 이하·칸마다 60자 이하 표 → 행마다 문단.
    head: 머리 띠를 문단으로 바꾼다. False 면 표로 둔다(받는 쪽이 머리 표를 스스로 가를 때)."""
    res, seen_head = [], False
    for k, x in enumerate(out):
        if x["type"] == "heading" and x.get("page") == 1:
            seen_head = True
        table = x.get("table") or []
        rows = [[c for c in row if (c.get("text") or "").strip()] for row in table]
        rows = [r for r in rows if r]
        cells = [c for r in rows for c in r]
        kind = None
        if x["type"] == "table" and len(rows) == 1 and len(cells) == 2 and LABEL.fullmatch(cells[0]["text"]) \
                and len(cells[1]["text"]) <= 80:
            split_row = lambda y: len(y.get("table") or []) == 1 and len(y["table"][0]) == len(table[0])   # 행마다 쪼개진 같은 표의 이웃 행
            if not re.fullmatch(r"\s*\d{1,2}\s*", cells[0]["text"]) or not any(map(split_row, out[max(0, k - 1):k] + out[k + 1:k + 2])):
                kind = "heading"
        elif head and x["type"] == "table" and x.get("bbox") and x["page"] == 1 and not seen_head \
                and x["bbox"][3] <= HEAD_BAND * doc[0].cropbox.height \
                and 1 <= len(table) <= 2 and all(len(r) <= 4 for r in table) and all(len(c["text"]) <= 60 for c in cells):
            kind = "paragraph"
        if not kind and x["type"] in ("paragraph", "list") and boxed_label(doc, x):
            x["type"] = "heading"
            stats["색 상자 이름표 띠 → 제목"] += 1
        if not kind:
            res.append(x)
            continue
        for r in ([cells] if kind == "heading" else rows):
            y = {"type": kind, "page": x["page"], "bbox": x.get("bbox"), "text": ""}
            for c in r:
                t = re.sub(r"\s", " ", c["text"])                 # 글자 수를 지켜 밑줄·링크 자리를 그대로 옮긴다
                lead = len(t) - len(t.lstrip())
                t = t.strip()
                off = len(y["text"]) + (1 if y["text"] else 0) - lead
                y["text"] += (" " if y["text"] else "") + t
                y.setdefault("underline", []).extend([[a + off, b + off] for a, b in c.get("underline", [])])
                y.setdefault("links", []).extend([{**l, "text": re.sub(r"\s", " ", l["text"]), "at": [l["at"][0] + off, l["at"][1] + off]}
                                                  for l in c.get("links", [])])
            for key in ("underline", "links"):
                if not y.get(key):
                    y.pop(key, None)
            res.append(y)
        stats["띠 표 → " + ("제목" if kind == "heading" else "문단")] += 1
    return res


def lead_lines(doc, out, stats):
    """표 첫 행 → 표 앞 글 칸. kordoc 은 표 위쪽 선 바로 위에 찍힌 한 줄(열에 들어맞은 본문·표 제목, 「(단위: …)」)을 첫 행으로 넣고 그 칸에만
    위치를 주지 않는다. 첫 행 글이 PDF 에서 표 바로 위 줄의 글과 통째로 같을 때만 되돌리고, 글은 PDF 줄에서 읽는다(열 경계에서 낱말이 잘려 있다)."""
    res = []
    for x in out:
        t = x.get("table") or [[]]
        first = [c for c in t[0] if c["text"].strip()]
        if x.get("bbox") and not any(c.get("bbox") for c in first) and any(c.get("bbox") for row in t[1:] for c in row):
            got = line_above(doc[x["page"] - 1], Rect(x["bbox"]))
            if got and "".join(got[1].split()) == "".join("".join(c["text"] for c in first).split()):
                y = {"page": x["page"], "bbox": [round(v, 2) for v in got[0]], "text": got[1], "_flow": x["_flow"]}   # 앞 그림은 이 글 앞에 남는다
                _move_marks(first, got[1], y)
                res.append({"type": demote(y), **y})
                x["table"] = t[1:]
                stats["표 첫 행 → 표 앞 글"] += 1
        res.append(x)
    return res


def _move_marks(cells, line, y):
    """칸들의 밑줄·링크 자리를 줄 글 line 의 자리로 옮겨 y 에 단다 — 빈칸 뺀 글이 같으므로 글자 차례로 맞춘다."""
    at = iter([i for i, ch in enumerate(line) if not ch.isspace()])
    for c in cells:
        to = {i: next(at) for i, ch in enumerate(c["text"]) if not ch.isspace()}
        for key in ("underline", "links"):
            for v in c.get(key, []):
                k = [to[i] for i in range(*(v["at"] if key == "links" else v)) if i in to]
                if k:
                    u = [k[0], k[-1] + 1]
                    y.setdefault(key, []).append({**v, "text": line[u[0]:u[1]], "at": u} if key == "links" else u)


def line_above(page, r):
    """사각형 r 위쪽 선보다 위, r 너비 안에서 가장 아래 줄 (상자, 글) — 겹쳐 찍은 같은 글자는 하나만, 빈칸은 한 칸으로. 없으면 None."""
    up = [c for ln in char_lines(page) for c in ln if c[3] < r.y0 and r.x0 - 3 <= (c[1][0] + c[1][2]) / 2 <= r.x1 + 3]
    low = max((c for c in up if c[0].strip()), key=lambda c: c[3], default=None)
    if not low:
        return None
    row, box = [], Rect(low[1])
    for c in sorted((c for c in up if low[3] - c[3] <= 0.3 * low[2]), key=lambda c: c[1][0]):     # 크기가 섞인 줄은 기준선이 조금 다르다
        if any(c[0] == p[0] and c[1][0] - p[1][0] < 0.2 * c[2] for p in row[-3:]):
            continue
        row.append(c)
        if c[0].strip():
            box |= Rect(c[1])
    return box, " ".join(line_text({"spans": [{"size": c[2], "chars": [{"c": c[0], "bbox": c[1]}]} for c in row]}).split())


def unbox_tables(doc, out, stats):
    """한 열짜리 표에 칸마다 글(한글 4자+)만 들었으면 표가 아니라 글상자 — 칸을 글 칸으로 풀고(box 로 묶음),
    본문보다 큰 글자의 짧은 칸(세 줄 이하, 항목 기호 없음)은 제목으로. 옆에 나란히 놓인 칸이 있으면 쪼개진 표의 한 열이라
    그대로 둔다. kordoc 표의 빈 행·열을 걷어 한 열이 남으면(글상자 테두리를 표로 읽은 것) 같이 푼다."""
    body = sum((size(p) for p in doc), collections.Counter()).most_common(1)
    body = body[0][0] if body else 0
    res, nbox = [], 0
    for x in out:
        r = Rect(x["bbox"]) if x.get("bbox") else None
        t = x.get("table")
        if t and not x.get("source") and not any(c["rowSpan"] > 1 or c["colSpan"] > 1 for row in t for c in row) \
                and len({len(row) for row in t}) == 1:
            keep_c = [j for j in range(len(t[0])) if any(row[j]["text"].strip() for row in t)]
            t2 = [[row[j] for j in keep_c] for row in t if any(row[j]["text"].strip() for j in keep_c)]
            if t2 and len(t2[0]) == 1 < len(t[0]):    # 빈 칸을 걷으면 한 열 = kordoc 이 글상자 테두리를 표로 읽은 것
                x["table"] = t = t2                     # (서식 표의 빈 입력칸은 그대로 둔다)
                stats["표 빈 행·열 뺌"] += 1
        side = r is not None and any(y is not x and y.get("page") == x["page"] and y.get("bbox")
                                     and min(r.y1, y["bbox"][3]) - max(r.y0, y["bbox"][1]) > 0.5 * min(r.height, y["bbox"][3] - y["bbox"][1])
                                     and (0 <= y["bbox"][0] - r.x1 + 2 <= SIDE_GAP or 0 <= r.x0 - y["bbox"][2] + 2 <= SIDE_GAP) for y in out)
        if t and not side and all(len(row) == 1 and len(HANGUL.findall(row[0]["text"])) >= 4 and row[0].get("bbox") for row in t):
            nbox += 1
            for row in t:
                c = row[0]
                if c.get("blocks"):                   # 칸 안 표 — 칸 블록(문단·표)을 그대로 글상자 칸으로
                    res.extend({**b, "page": c["page"], "box": nbox} for b in c["blocks"])
                    continue
                sz = size(doc[c["page"] - 1], c["bbox"]).most_common(1)
                ls = [ln for ln in c["text"].split("\n") if ln.strip()]
                head = body and sz and sz[0][0] >= HEAD_RATIO * body and len(ls) <= 3 and not any(ITEM_HEAD.match(ln) or re.match(r"\s*[▲△▶▷◆◇■•※*]", ln) for ln in ls)
                res.append({"type": "heading" if head else "paragraph", "page": c["page"], "bbox": c["bbox"], "box": nbox,
                            **{k: c[k] for k in ("text", "underline", "links") if k in c}})
            stats["한 열 표 → 글상자"] += 1
            continue
        res.append(x)
    return res


def rebuild_tables(doc, out, stats):
    """그은 선으로 표를 다시 지을 수 있고(tables.span_grid) 행 수가 같은데 열·병합 모양이 kordoc 과 다르면 선 격자 표를 쓴다
    (kordoc 은 세로 병합을 놓치고 칸 안 빈칸으로 열을 쪼갠다). 칸 글은 kordoc 칸 글을 선 격자 칸에 옮겨 담는다."""
    grid = {}
    for x in out:
        t = x.get("table")
        if t and x.get("bbox"):
            page, r = doc[x["page"] - 1], Rect(x["bbox"])
            if x["page"] not in grid:
                grid[x["page"]] = page_lines(page, stacks=True)
            g = span_grid(page, grid[x["page"]], [list(r)], text=False)
            g = grid_cells(g, [c for row in t for c in row]) if g else None
            if g and len(g) == len(t) and shape(g, False) != shape(t, True):
                x["table"], x["source"] = g, "pdf"
                stats["표 선 격자로 다시 지음"] += 1
        for row in x.get("table") or []:
            for c in row:
                c.pop("bbox", None)
                c.pop("page", None)
    return out


def grid_cells(g, kcells):
    """span_grid 칸 → 칸 행렬 (덮인 칸은 두지 않는다, HTML 꼴). 칸 글은 그 칸 안에 가운데가 든 kordoc 칸 글을
    읽는 순서로 잇는다 — 구조만 선에서 가져온다(PDF 글자층을 바로 읽으면 깨진 ToUnicode 한자·여러 줄 칸 섞임).
    kordoc 칸 글을 담지 못했거나 kordoc 칸이 새 칸 경계를 넘으면 None."""
    nr, spans = g
    mid = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    within = lambda b, q: b[0] >= q[0] - 3 and b[1] >= q[1] - 3 and b[2] <= q[2] + 3 and b[3] <= q[3] + 3
    used, rows = set(), [[] for _ in range(nr)]
    for r0, _c0, rs, ks, _, q in sorted(spans):
        _ = [c["text"] for c in kcells if c.get("bbox") and q[0] <= mid(c["bbox"])[0] <= q[2] and q[1] <= mid(c["bbox"])[1] <= q[3]
              and id(c) not in used and not used.add(id(c))]   # used 를 채운다(칸마다 kordoc 칸을 한 번만)
        if any(c.get("bbox") and c["text"].strip() and id(c) in used and not within(c["bbox"], q) and
               q[0] <= mid(c["bbox"])[0] <= q[2] and q[1] <= mid(c["bbox"])[1] <= q[3] for c in kcells):
            return None                         # kordoc 칸이 새 칸 경계를 넘는다 — 글을 어느 칸에 둘지 모른다
        cs_ = [c for c in kcells if c.get("bbox") and q[0] <= mid(c["bbox"])[0] <= q[2] and q[1] <= mid(c["bbox"])[1] <= q[3]
               and c["text"].strip()]
        cell = {"colSpan": ks, "rowSpan": rs}
        joined = " ".join(c["text"].strip() for c in cs_)
        for c in cs_:                           # 칸마다 밑줄·링크 자리를 이은 글 기준으로
            u, l = relocate(joined, c["text"], c.get("underline", []), c.get("links", []))
            cell.setdefault("underline", []).extend(u) if u else None
            cell.setdefault("links", []).extend(l) if l else None
        if len(cs_) == 1 and cs_[0].get("blocks"):
            cell["blocks"] = cs_[0]["blocks"]   # 칸 안 표는 그대로 넘긴다
        rows[r0].append({"text": joined, **cell})
    if not all(rows):
        return None                             # 행 전체가 위 칸에 묶이면 행 수가 어긋난다
    if any(c["text"].strip() and (not c.get("bbox") or id(c) not in used) for c in kcells):
        return None
    return rows


def shape(cells, covered):
    """표 모양 — 행 수, 열 수, 병합 칸 (rowSpan, colSpan) 목록. covered: 덮인 칸 자리를 빈 칸으로 두는 꼴(kordoc)."""
    cols = len(cells[0]) if covered else sum(c["colSpan"] for c in cells[0])
    return (len(cells), cols, sorted((c["rowSpan"], c["colSpan"]) for r in cells for c in r if c["rowSpan"] > 1 or c["colSpan"] > 1))


def table_notes(doc, out, stats):
    """표 바로 밑 ※ 주기 되살리기. kordoc 머리글·바닥글 제거는 위·아래 띠에서 여러 쪽에 되풀이되는 글을 빼면서 표 바로 밑 주기
    (「주1)」「주:」「자료:」「출처:」「* 」로 시작)는 남기는데, ※ 는 그 꼴에 없어 표마다 붙은 같은 ※ 주기를 쪽 꾸밈으로 뺀다.
    띠 안에서 표 아래 끝에 줄 높이 안으로 붙고 표 가로 범위 안에 든 ※ 줄이 어느 칸에도 담기지 않았으면 표 다음 칸으로 넣는다
    (바로 이어지는 줄도 함께, 항목 기호로 시작하는 줄 앞까지). kordoc 이 위치를 주지 않은 표와 괘선 표가 쪽에 하나씩뿐이면 괘선 표 자리로 본다."""
    held, spots, bare = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for k, x in enumerate(out):
        if x.get("bbox") and x.get("page"):
            held[x["page"]].append(Rect(x["bbox"]) + (-1, -1, 1, 1))
        if x["type"] == "table" and x.get("page"):
            if x.get("bbox"):
                spots[x["page"]].append((Rect(x["bbox"]), k))
            else:
                bare[x["page"]].append(k)
    for n, ks in bare.items():
        if len(ks) == 1 and len(ruled := pdfpage.tables(doc[n - 1])) == 1:
            spots[n].append((Rect(ruled[0].bbox), ks[0]))
    add, seen = collections.defaultdict(list), set()
    for n, ts in spots.items():
        page = doc[n - 1]
        h = page.cropbox.height
        for t, k in ts:
            got = []
            for r, s in _rows(page, Rect(0, t.y1 - 1, page.cropbox.width, h)):
                lh = r.y1 - r.y0
                if not got:                            # 첫 줄: 표 아래 끝에서 줄 높이 안, ※ 로 시작
                    ok = -1 <= r.y0 - t.y1 <= lh and s.startswith("※")
                else:                                  # 이어지는 줄: 줄 간격 안, 새 항목이 아님
                    ok = -1 <= r.y0 - got[-1][0].y1 <= 0.6 * lh and not ITEM.match(s)
                if not ok or not (r.y0 >= (1 - KORDOC_BAND) * h or r.y1 <= KORDOC_BAND * h) \
                        or not (t.x0 - lh <= r.x0 and r.x1 <= t.x1 + lh) \
                        or any(q.contains(Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)) for q in held[n]):
                    break
                got.append((r, s))
            if got and (n, round(got[0][0].y0)) not in seen:
                seen.add((n, round(got[0][0].y0)))
                box = Rect(got[0][0])
                for r, _ in got:
                    box |= r
                add[k].append({"type": "list", "page": n, "bbox": [round(v, 2) for v in box], "text": " ".join(s for _, s in got)})
                stats["표 밑 ※ 주기 되살림"] += 1
    return [y for k, x in enumerate(out) for y in [x] + add[k]]


def _rows(page, r):
    """영역 안 PDF 줄 [(상자, 글)] 위→아래, 같은 높이 조각은 한 줄로 (글은 refine.pdf_lines 와 같은 꼴)."""
    frags = []
    for b in textblocks(page, "rawdict", clip=r):
        for ln in b.get("lines", []):
            s = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", line_text(ln)).strip()
            if s:
                frags.append((Rect(ln["bbox"]), s))
    rows = []
    for q, s in sorted(frags, key=lambda f: (round(f[0].y0), f[0].x0)):
        if rows and abs(rows[-1][0].y0 - q.y0) < 2:
            rows[-1] = (rows[-1][0] | q, rows[-1][1] + " " + s)
        else:
            rows.append((q, s))
    return [(q, s) for q, s in rows if q.y0 >= r.y0]


def locate(doc, out, stats):
    """위치 없는 글 칸 — PDF 글자층에서 같은 글(빈칸·제어 문자 무시)을 찾아 위치를 붙인다."""
    chars = {}
    for x in out:
        cb = [c["bbox"] for row in x.get("table") or [] for c in row if c.get("bbox") and c.get("page") == x.get("page")]
        if x["type"] == "table" and not x.get("bbox") and cb:          # 표 위치가 없으면 칸 위치를 합친다
            x["bbox"] = [min(b[0] for b in cb), min(b[1] for b in cb), max(b[2] for b in cb), max(b[3] for b in cb)]
            stats["표 위치 되살림"] += 1
            continue
        t = x.get("text")
        if x.get("bbox") or x["type"] not in TEXT_TYPES or not t or not x.get("page"):
            continue
        n = x["page"]
        if n not in chars:
            got = [c for b in textblocks(doc[n - 1], "rawdict") for ln in b.get("lines", [])
                   for sp in ln["spans"] for c in sp["chars"] if c["c"].strip() and c["c"] >= " "]   # 제어 문자(균등 배분 자리 \x01)는 빈칸
            chars[n] = ([c["bbox"] for c in got], "".join(c["c"] for c in got))
        cs, txt = chars[n]
        key = re.sub(r"\s", "", t)
        k = txt.find(key) if key else -1
        if k < 0:
            continue
        hit = cs[k:k + len(key)]
        x["bbox"] = [round(v, 2) for v in (min(c[0] for c in hit), min(c[1] for c in hit), max(c[2] for c in hit), max(c[3] for c in hit))]
        stats["위치 되살림"] += 1
    return out

"""그림 칸 위치 — kordoc 이 그림 블록에 준 bbox 를 쓰고, bbox 가 없는 그림만 PDF 그림 개체에서 찾는다.

kordoc 은 쪽마다 그림 개체를 그린 차례대로 내되 가로·세로 8화소 미만(마스크로 키운 뒤 크기), 같은 쪽에서 다시 그린 것,
앞에서 이미 낸 같은 그림은 뺀다. PDF 개체 크기는 키우기 전이라 작은 개체도 후보로 둔다. 그래서 쪽의 kordoc 그림 크기 열을
PDF 그림 개체 크기 열의 부분열로 맞추고, 그 그림이 놓일 수 있는 개체가 하나뿐일 때만 좌표를 채운다.
짝이 여럿이거나 크기를 모르면 좌표를 비운다(틀린 좌표보다 빈 좌표).
좌표는 쪽에 보이는 부분만 — 쪽 밖으로 넘친 데는 자르고, 모두 쪽 밖이면(모아찍기 면의 옆 쪽에 그린 그림) 비운다.

kordoc 은 문서당 그림 수·바이트 상한에 닿으면 그 뒤 그림을 내지 않는다(SKIPPED_IMAGE 경고, 쪽 번호). capped 가 그 뒤 그림을
kordoc 과 같은 기준으로 PDF 그림 개체에서 골라 kordoc 블록 꼴로 더한다.

글자를 그림으로 찍은 글자 그림(lettered)은 그림이 아니라 글자층에 없는 글이고, 보이는 화소가 없는 빈 그림은 쪽에 없는 것과 같다.
둘 다 그림 칸을 내지 않는다(pictures, 상한 앞뒤 같은 판정)."""
import base64
import collections
import re
import struct

from .. import pdfpage
from ..pdfpage import Rect

from .kordoc_io import flat, rect
from .pagefacts import size, visible


def png_size(data):
    """kordoc 그림 바이트(base64 PNG) → (가로, 세로) 화소. PNG 가 아니면 None."""
    raw = base64.b64decode(data[:44]) if isinstance(data, str) else b""
    return struct.unpack(">II", raw[16:24]) if raw[:8] == b"\x89PNG\r\n\x1a\n" else None


def same_size(k, p):
    """kordoc 그림 크기 k 가 PDF 개체 크기 p 의 그림인지 — 투명 마스크가 더 크면 kordoc 은 마스크 크기로 키워 낸다(정수 배)."""
    return k == p or (k[0] % p[0] == 0 and k[1] % p[1] == 0 and k[0] // p[0] == k[1] // p[1])


def forced(ks, ps):
    """크기 열 ks 를 ps 의 부분열로 맞출 때 ks[i] 가 놓일 수 있는 ps 자리가 하나뿐이면 그 자리, 아니면 None. 맞출 수 없으면 모두 None.
    가장 앞으로 맞춘 자리와 가장 뒤로 맞춘 자리가 같아야 하나뿐이다."""
    lo, j = [], 0
    for k in ks:                                 # 가장 앞 자리
        while j < len(ps) and not same_size(k, ps[j]):
            j += 1
        if j == len(ps):
            return [None] * len(ks)
        lo.append(j)
        j += 1
    hi, j = [], len(ps) - 1
    for k in reversed(ks):                       # 가장 뒤 자리
        while not same_size(k, ps[j]):
            j -= 1
        hi.append(j)
        j -= 1
    return [a if a == b else None for a, b in zip(lo, reversed(hi))]


def place(doc, out, kd, stats):
    """좌표 없는 그림 칸(text = kordoc 그림 파일 이름)에 kordoc 그림 bbox 또는 PDF 그림 개체 자리를 채운다. 다른 칸은 건드리지 않는다."""
    todo = {(x["page"], x["text"]): x for x in out if x["type"] == "image" and x["bbox"] is None and x.get("page")}
    if not todo:
        return out
    sizes = {im["filename"]: png_size(im.get("data")) for im in kd.get("images") or []}
    pages, kbox = {}, {}
    for b in flat(kd["blocks"]):
        if b["type"] == "image" and b.get("pageNumber"):
            pages.setdefault(b["pageNumber"], []).append(b.get("text"))
            if b.get("bbox"):
                kbox[(b["pageNumber"], b.get("text"))] = b["bbox"]
    for n, names in pages.items():
        info = [i for i in pdfpage.image_info(doc[n - 1]) if i["width"] and i["height"]]   # 0 크기는 그림 아님
        ks = [sizes.get(t) for t in names]
        at = forced(ks, [(i["width"], i["height"]) for i in info]) if all(ks) else [None] * len(ks)
        for t, k, a in zip(names, ks, at):
            x = todo.get((n, t))
            if x is None:
                continue
            q = rect(kbox[(n, t)], doc[n - 1]) if (n, t) in kbox else info[a]["bbox"] if a is not None else None
            r = Rect(q) & visible(doc[n - 1]) if q is not None else None
            if r is None or r.is_empty:
                stats["그림 좌표 비움: " + ("쪽 밖" if q is not None else "크기 모름" if not k else "짝 여럿·없음")] += 1
                continue
            x["bbox"] = [round(v, 2) for v in r]
            stats["그림 좌표 채움"] += 1
    return out


MIN_DIM, MAX_PIXELS = 8, 36e6                   # kordoc 그림 판정: 가로·세로 최소 화소, 넘으면 내지 않는 화소 수
CAP = "이미지 추출 상한"                          # kordoc 상한 경고 글 첫머리


def capped(doc, kd, stats):
    """kordoc 결과 kd 에 상한 뒤 그림 블록 {type, text, pageNumber, bbox} 을 더한 사본 (상한 경고가 없으면 kd 그대로).
    그림은 kordoc 기준(drawn)으로 고른다. 상한 쪽에서 kordoc 은 그린 차례 앞부분만 내므로 kordoc 그림(이름 번호 = 그린 차례)과
    크기로 짝지은 마지막 뒤부터 더한다.
    bbox 는 kordoc 처럼 그림이 놓인 사각형(잘라내기 무시), 이름은 kordoc 이름(image_…)과 겹치지 않는 pdf_image_….
    자리는 kordoc flow 배치와 같게 넣는다(flow)."""
    cap = next((w["page"] for w in kd.get("warnings") or []
                if w.get("code") == "SKIPPED_IMAGE" and (w.get("message") or "").startswith(CAP) and w.get("page")), None)
    if cap is None:
        return kd
    sizes = {im["filename"]: png_size(im.get("data")) for im in kd.get("images") or []}
    kimg = [b for b in flat(kd["blocks"]) if b["type"] == "image"]
    done = [sizes.get(b.get("text")) for b in sorted((b for b in kimg if b.get("pageNumber") == cap), key=_drawn_order)]   # 읽는 차례 → 그린 차례
    add = {}
    for n, page, new in drawn(doc):
        if n == cap:
            new = new[_after(done, new):]
        if n < cap or not new:
            continue
        H = page.cropbox.height
        for o in new:
            x0, y0, x1, y1 = o["bbox"]
            b = {"type": "image", "text": f"pdf_image_{len(kimg) + sum(map(len, add.values())) + 1:03d}.png", "pageNumber": n}
            if x1 > x0 and y1 > y0:
                b["bbox"] = {"page": n, "x": x0, "y": H - y1, "width": x1 - x0, "height": y1 - y0}
            add.setdefault(n, []).append(b)
    stats["상한 뒤 그림 칸 더함"] += sum(map(len, add.values()))
    return {**kd, "blocks": flow(kd["blocks"], add)} if add else kd


def drawn(doc):
    """쪽마다 (쪽 번호, 쪽, kordoc 이 그림으로 칠 PDF 그림 개체 목록) — 그림 마스크 아님, 그려 낼 크기 MIN_DIM 이상·MAX_PIXELS 이하,
    문서에서 앞서 나온 같은 그림(크기·내용) 아님. 그린 차례대로."""
    seen = set()
    for n in range(1, len(doc) + 1):
        page, new = doc[n - 1], []
        for o in pdfpage.image_objects(page):
            w, h = o["size"]
            if o["mask"] or min(w, h) < MIN_DIM or w * h > MAX_PIXELS or (o["size"], o["key"]) in seen:
                continue
            seen.add((o["size"], o["key"]))
            new.append(o)
        yield n, page, new


def _after(done, new):
    """상한 쪽 그림 개체 new 중 kordoc 이 낸 그림(크기 열 done) 다음 자리 — 크기 열을 앞에서부터 부분열로 맞춘 마지막 짝 뒤.
    크기를 모르거나 맞출 수 없으면 kordoc 이 낸 수만큼."""
    j = 0
    for k in done:
        while j < len(new) and k and not same_size(k, new[j]["size"]):
            j += 1
        if not k or j == len(new):
            return min(len(done), len(new))
        j += 1
    return j


def flow(bs, add):
    """kordoc flow 배치(moveImagesInFlow)와 같게 그림 블록 add {쪽: [블록]} 을 블록 목록 bs 에 넣은 새 목록. 있던 블록 차례는 그대로.
    자리 있는 글 블록이 있는 쪽: 그림을 위에서 아래(같으면 왼쪽부터)로, 가로가 겹치는 글 블록(없으면 그 쪽 글 블록 모두) 가운데
    위쪽 끝이 그림 위쪽 끝보다 위이거나 같은 마지막 블록 뒤, 없으면 그 첫 블록 앞. 한 자리에 든 그림끼리는 쪽·위에서 아래·왼쪽 차례.
    자리 있는 글 블록이 없는 쪽이나 자리 없는 그림: 그 쪽 마지막 블록 뒤, 그 쪽 블록이 없으면 다음 쪽 첫 블록 앞."""
    top = lambda b: b["bbox"]["y"] + b["bbox"]["height"]
    key = lambda b: (b.get("pageNumber") or 0, -top(b), b["bbox"]["x"])
    rest, held = [], collections.defaultdict(list)   # 자리 있는 그림은 그 뒤 블록 번호에 묶어 둔다(kordoc 이 뺐다 넣는 것과 같다)
    for b in bs:
        if b["type"] == "image" and b.get("bbox") and b.get("pageNumber") is not None:
            held[len(rest)].append(b)
        else:
            rest.append(b)
    tail = {}
    for p, ims in add.items():
        placed = [i for i, b in enumerate(rest) if b.get("pageNumber") == p and b.get("bbox")]
        for im in sorted((b for b in ims if b.get("bbox") and placed), key=key):
            x0, x1 = im["bbox"]["x"], im["bbox"]["x"] + im["bbox"]["width"]
            col = [i for i in placed if rest[i]["bbox"]["x"] < x1 and x0 < rest[i]["bbox"]["x"] + rest[i]["bbox"]["width"]] or placed
            above = [i for i in col if top(rest[i]) >= top(im)]
            slot = held[above[-1] + 1 if above else col[0]]
            slot.insert(next((j for j, x in enumerate(slot) if key(x) > key(im)), len(slot)), im)
        tail[p] = [b for b in ims if not (b.get("bbox") and placed)]
    out = []
    for i in range(len(rest) + 1):
        out += held.get(i, [])
        if i < len(rest):
            out.append(rest[i])
    for p, ims in sorted(tail.items()):
        if ims:
            last = max((i for i, b in enumerate(out) if b.get("pageNumber") == p), default=None)
            at = last + 1 if last is not None else next((i for i, b in enumerate(out) if (b.get("pageNumber") or 0) > p), len(out))
            out[at:at] = ims
    return out


LINE = 2                                        # 글자 그림 높이 상한: 쪽 본문 글자 크기의 배수(글 한 줄, 큰 제목까지)
ROW = 3                                         # 글자층 없는 쪽에서 글 줄로 볼 늘어선 그림 수 하한(둘은 상징+글자 로고와 같은 꼴)


def lettered(page, objs):
    """쪽 그림 개체 objs(pdfpage.image_objects) 가운데 글자 그림의 차례 번호 집합. 모양을 SMask·Mask 로만 내는 그림이 대상
    (마스크가 모두 비쳐 보이는 화소가 없는 그림은 글자를 찍지 않으므로 뺀다).
    글자층 있는 쪽: 화소가 한 색(색 없이 모양만 찍는 본뜨기 — kordoc 이 그림으로 치지 않는 그림 마스크와 같은 꼴)이고
    높이가 쪽 본문 글자 크기의 LINE 배 이하. 더 큰 것은 로고·QR·안내판일 수 있어 둔다.
    글자층 없는 쪽(견줄 글자 크기가 없다): 쪽 안에서 같은 줄에 가로로 닿거나 겹쳐 늘어선(서로 가운데는 상대 밖) 그림이
    ROW 자리 이상 이어진 묶음. 겹쳐 쌓은 그림(같은 자리 두 벌, 잘라 붙인 큰 그림)은 가운데가 상대 안이라 줄이 아니다."""
    shaped = [k for k, o in enumerate(objs) if o["smask"] and not o["mask"] and not o["blank"]]
    if not shaped:
        return set()
    body = size(page).most_common(1)
    if body:
        return {k for k in shaped if objs[k]["flat"] and objs[k]["bbox"][3] - objs[k]["bbox"][1] <= LINE * body[0][0]}
    ks = [k for k in shaped if visible(page).contains(objs[k]["bbox"])]
    group = {k: {k} for k in ks}
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            if group[a] is not group[b] and _row(objs[a]["bbox"], objs[b]["bbox"]):
                u = group[a] | group[b]
                for k in u:
                    group[k] = u
    return {k for k in ks if len({objs[j]["bbox"] for j in group[k]}) >= ROW}   # 같은 자리에 두 번 찍은 그림은 하나로 센다


def _row(a, b):
    """두 그림 자리가 한 줄에 나란한지 — 세로 가운데가 서로 상대 안, 가로로 닿거나 겹치되 가로 가운데는 서로 상대 밖."""
    inside = lambda v, lo, hi: lo <= v <= hi
    return (inside((a[1] + a[3]) / 2, b[1], b[3]) and inside((b[1] + b[3]) / 2, a[1], a[3]) and b[0] <= a[2] and a[0] <= b[2]
            and not inside((a[0] + a[2]) / 2, b[0], b[2]) and not inside((b[0] + b[2]) / 2, a[0], a[2]))


def pictures(doc, kd, stats):
    """kd 의 그림 블록에서 그림이 아닌 것을 뺀 사본(없으면 kd 그대로) — kordoc 그림과 capped 가 더한 그림 모두.
    글자 그림은 그 자리에 빠짐 블록을 두고, 빈 그림(보이는 화소 없음)은 흔적 없이 뺀다(_without).
    그림 블록은 그린 차례(이름 번호, kordoc 다음 pdf_image)대로 같은 쪽 그림 개체 가운데 놓인 사각형이 같은 첫 개체와 짝짓는다.
    kordoc 은 겹친 그림 가운데 일부만 내기도 하므로, 같은 자리에 빈 그림 아닌 개체가 있으면 빈 그림으로 보지 않는다."""
    pages = collections.defaultdict(list)
    for b in flat(kd["blocks"]):
        if b["type"] == "image" and b.get("pageNumber") and b.get("bbox"):
            pages[b["pageNumber"]].append(b)
    drop, blank = set(), set()
    for n, bs in pages.items():
        page = doc[n - 1]
        objs = pdfpage.image_objects(page, keys=False)
        hit = lettered(page, objs)
        if not hit and not any(o["blank"] for o in objs):
            continue
        free = list(range(len(objs)))
        for b in sorted(bs, key=_drawn_order):
            r = rect(b["bbox"], page)
            at = lambda k: max(abs(u - v) for u, v in zip(r, objs[k]["bbox"])) <= 0.5
            k = next(filter(at, free), None)
            if k is None:
                stats["글자 그림 판정 못 함(짝 없음)"] += 1
                continue
            free.remove(k)
            if k in hit:
                drop.add(id(b))
            elif objs[k]["blank"] and all(o["blank"] for j, o in enumerate(objs) if at(j)):
                blank.add(id(b))
    if not drop and not blank:
        return kd
    stats["글자 그림 칸 뺌"] += len(drop)
    stats["빈 그림 칸 뺌"] += len(blank)
    out = _without(kd["blocks"], drop, blank)
    stats["글 빠짐 자리"] += sum(b["type"] == MISSING for b in flat(out))
    return {**kd, "blocks": out}


def _drawn_order(b):
    """그림 블록 이름 → 그린 차례 열쇠. kordoc 은 image_NNN 을 그린 차례로 붙이고, capped 는 그 뒤에 pdf_image_NNN 을 붙인다."""
    m = re.search(r"(\d+)", b.get("text") or "")
    return (b.get("text", "").startswith("pdf_"), int(m.group(1)) if m else 0)


MISSING = "missing"                             # 글자층에 없는 글 자리 블록 종류


def _without(bs, drop, blank=frozenset()):
    """블록 목록에서 id 가 drop·blank 에 든 블록을 뺀 새 목록(children·captionBlocks 안까지). 같은 쪽에서 잇달아 빠진 drop 블록 자리마다
    빠짐 블록 {type: MISSING, pageNumber, bbox(빠진 그림을 모두 덮는)} 하나를 둔다 — 받는 쪽이 읽는 차례 그 자리에 「글 빠짐」을 알린다.
    blank 블록은 처음부터 없던 것으로 친다(빠짐 블록을 두지도, 잇달아 빠진 자리를 끊지도 않는다)."""
    out, run = [], None
    for b in bs:
        if id(b) in blank:
            continue
        if id(b) not in drop:
            out.append({**b, **{k: _without(b[k], drop, blank) for k in ("children", "captionBlocks") if b.get(k)}})
            run = None
        elif run is not None and run["pageNumber"] == b["pageNumber"]:
            a, c = run["bbox"], b["bbox"]
            x0, y0 = min(a["x"], c["x"]), min(a["y"], c["y"])
            x1, y1 = max(a["x"] + a["width"], c["x"] + c["width"]), max(a["y"] + a["height"], c["y"] + c["height"])
            run["bbox"] = {**a, "x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}
        else:
            run = {"type": MISSING, "pageNumber": b["pageNumber"], "bbox": dict(b["bbox"])}
            out.append(run)
    return out

"""쪽 넘김 문단 — kordoc 은 쪽을 넘어 이어지는 문단을 앞 쪽 칸 하나로 내고 뒤 쪽 부분의 쪽·위치를 버린다.
문단은 하나로 두고, 뒤 쪽 부분을 PDF 글자층에서 찾아 쪽별 위치(parts)와 쪽 바뀜 자리(breaks)를 적는다."""
import collections
import re

from ..pdfpage import Rect

from .common import ITEM, ITEM_MARK, NUM_HEAD, TEXT_TYPES
from .pagefacts import size, textblocks
from .refine import ended, pdf_lines, same_size

KEY = 8                                          # 뒤 쪽 첫 줄을 찾을 때 맞춰 보는 글자 수


def bare(t):
    return re.sub(r"\s", "", t)


def cut(t, n):
    """빈칸을 뺀 글자 n 개 뒤 첫 글자의 t 안 자리(빈칸은 건너뛴다)."""
    k = 0
    for i, c in enumerate(t):
        if c.isspace():
            continue
        if k == n:
            return i
        k += 1
    return len(t)


def rows(page):
    """쪽 PDF 줄 [(상자, 글)] 위→아래, 같은 높이 조각은 한 줄로."""
    ls = []
    for b in textblocks(page, "dict"):
        for ln in b.get("lines", []):
            t = "".join(sp["text"] for sp in ln["spans"])
            if t.strip():
                ls.append((Rect(ln["bbox"]), t))
    ls.sort(key=lambda l: (round(l[0].y0), l[0].x0))
    out = []
    for r, t in ls:
        if out and abs(out[-1][0].y0 - r.y0) < 2:
            out[-1] = (out[-1][0] | r, out[-1][1] + t)
        else:
            out.append((r, t))
    return out


def spill(doc, x):
    """칸 x 글이 쪽 안 상자를 넘으면 다음 쪽 맨 위 줄에서 이어지는 부분 → (빈칸 뺀 앞 쪽 글자 수, 다음 쪽 상자) 또는 None."""
    n, t = x["page"], bare(x["text"])
    if n >= len(doc):
        return None
    own = bare("".join(l[3] for l in pdf_lines(doc[n - 1], x["bbox"])))
    if len(own) < KEY or len(t) - len(own) < KEY or not t.startswith(own[:KEY]):
        return None
    k = len(own)
    while k > 0 and not t.startswith(own[:k]):  # 상자 밖으로 삐진 글자는 앞 쪽 글자로 치지 않는다
        k -= 1
    rest = t[k:]
    nxt = doc[n]
    got, box = "", None
    for r, s in rows(nxt):
        s = bare(s)
        if not got and not rest.startswith(s[:KEY]):
            if r.y0 < nxt.cropbox.height * 0.25:     # 머리 띠·쪽 머리글은 건너뛴다
                continue
            return None
        if not rest.startswith(got + s):
            break
        got += s
        box = r if box is None else box | r
        if got == rest:
            break
    if len(got) < KEY or len(rest) - len(got) > 2:   # 다 못 찾으면 손대지 않는다(끝 문장부호 한두 자 차이만 봐 준다)
        return None
    return k, box


def join(doc, out, stats):
    """kordoc 이 잇지 못한 쪽 넘김 문단 — 앞 쪽 끝 본문 칸(아래 띠, 문장이 안 끝남; 그 뒤 글자 크기가 다른 각주·그림 이름 칸은
    건너뜀)과 다음 쪽 첫 글 칸(위 띠, 항목·번호로 시작하지 않음)이 같은 종류(목록 뒤 문단 줄 포함)·글자 크기·글상자이고,
    쪽 본문 왼쪽 여백에서 떨어진 거리(첫 줄 또는 마지막 줄)가 같고(좌우 대칭 여백 쪽), 탭(목차 줄)이 없으면 한 칸으로 잇고
    parts·breaks 를 단다. kordoc 이 이미 다음 쪽 글을 넣어 둔 칸(spill)은 잇지 않는다."""
    texts = collections.defaultdict(list)
    for k, x in enumerate(out):
        if x["type"] in TEXT_TYPES and x.get("bbox") and x.get("text"):
            texts[x["page"]].append(k)
    margin = {n: collections.Counter(round(out[k]["bbox"][0]) for k in ks).most_common(1)[0][0] for n, ks in texts.items()}
    drop = set()
    for n, ks in sorted(texts.items()):
        if n + 1 not in texts:
            continue
        j = texts[n + 1][0]
        b = out[j]
        sb = size(doc[n], b["bbox"]).most_common(1)
        if not sb:
            continue
        cand = [k for k in ks[-3:] if k not in drop]
        top = lambda k: (size(doc[n - 1], out[k]["bbox"]).most_common(1) or [(0, 0)])[0][0]
        while cand and not same_size(size(doc[n - 1], out[cand[-1]]["bbox"]), sb[0][0]) and top(cand[-1]) < sb[0][0] - 0.5:
            cand.pop()                                     # 뒤에 붙은 작은 글(각주·그림 이름)·글자 없는 칸
        if not cand:
            continue
        a = out[cand[-1]]
        h0, h1 = doc[n - 1].cropbox.height, doc[n].cropbox.height
        lh = min(a["bbox"][3] - a["bbox"][1], b["bbox"][3] - b["bbox"][1], 20)
        la = pdf_lines(doc[n - 1], a["bbox"])
        indent_b = b["bbox"][0] - margin[n + 1]
        left = min(abs(x0 - margin[n] - indent_b) for x0 in [a["bbox"][0]] + [l[0] for l in la[-1:]])   # 쪽 여백 기준 들여쓰기
        if b["type"] not in (a["type"], "paragraph") or a["type"] == "heading" or ended(a["text"]) or "\t" in a["text"] + b["text"] \
                or a.get("box") != b.get("box") or spill(doc, a) \
                or a["bbox"][3] < 0.75 * h0 or b["bbox"][1] > 0.25 * h1 or left > lh \
                or ITEM.match(b["text"].lstrip()) or ITEM_MARK.match(b["text"]) or NUM_HEAD.match(b["text"]) \
                or not same_size(size(doc[n - 1], a["bbox"]), sb[0][0]):
            continue
        off = len(a["text"]) + 1
        a["parts"] = [{"page": a["page"], "bbox": a["bbox"]}, {"page": b["page"], "bbox": b["bbox"]}]
        a["breaks"] = [off]
        a["text"] += " " + b["text"]
        for key in ("underline", "links"):
            if b.get(key):
                a.setdefault(key, []).extend([[s + off, e + off] for s, e in b[key]] if key == "underline"
                                             else [{**l, "at": [l["at"][0] + off, l["at"][1] + off]} for l in b[key]])
        drop.add(j)
        stats["쪽 넘김 문단 이음"] += 1
    return [x for k, x in enumerate(out) if k not in drop]


def mark(doc, out, stats):
    """쪽 넘김 문단에 parts=[{page, bbox}, ...], breaks=[뒤 쪽이 시작하는 글 자리] 를 단다. page·bbox 는 앞 쪽 그대로."""
    for x in out:
        if x["type"] in TEXT_TYPES and x.get("bbox") and x.get("text") and not x.get("parts"):
            s = spill(doc, x)
            if s:
                k, box = s
                x["parts"] = [{"page": x["page"], "bbox": x["bbox"]},
                              {"page": x["page"] + 1, "bbox": [round(v, 2) for v in box]}]
                x["breaks"] = [cut(x["text"], k)]
                stats["쪽 넘김 문단"] += 1
    return out

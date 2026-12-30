"""kordoc 글의 표시 기호(밑줄 <u>, 링크 [글](주소)) → 깨끗한 글 + 밑줄·링크 자리."""
import re

MARK = re.compile(r"(</?u>|(?<!!)\[[^\]\n]*\]\([^)\s]+\))")
LINK = re.compile(r"\[([^\]\n]*)\]\(([^)\s]+)\)")


def markup(t):
    """kordoc 글의 표시 기호(밑줄 <u>, 링크 [글](주소)) → (글, 밑줄 [[시작, 끝]], 링크 [{text, href, at}]).
    kordoc 은 밑줄을 줄마다 끊어 내므로 빈칸·줄바꿈만 사이에 둔 밑줄은 하나로 잇는다."""
    out, ul, links, pos, start = [], [], [], 0, None
    for tok in MARK.split(t):
        if tok == "<u>":
            start = pos
        elif tok == "</u>":
            if start is not None and pos > start:
                ul.append([start, pos])
            start = None
        elif (m := LINK.fullmatch(tok)):
            links.append({"text": m[1], "href": m[2], "at": [pos, pos + len(m[1])]})
            out.append(m[1])
            pos += len(m[1])
        else:
            out.append(tok)
            pos += len(tok)
    s = "".join(out)
    merged = []
    for a, b in ul:
        if merged and not s[merged[-1][1]:a].strip():
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return s, merged, links


def relocate(new, old, ul, links):
    """old 기준 밑줄·링크 자리를 new 에서 같은 글을 앞에서부터 찾아 옮긴다. 못 찾은 것은 버린다."""
    at, out_ul, out_ln = 0, [], []
    for a, b in ul:
        k = new.find(old[a:b], at)
        if k >= 0:
            out_ul.append([k, k + b - a])
            at = k + b - a
    at = 0
    for ln in links:
        k = new.find(ln["text"], at)
        if k >= 0:
            out_ln.append({**ln, "at": [k, k + len(ln["text"])]})
            at = k + len(ln["text"])
    return out_ul, out_ln


def splice(t, ul, links, a, b, s):
    """글 t 의 [a, b) 를 s 로 바꾼 (글, 밑줄, 링크) — 뒤 밑줄·링크 자리를 민다(빈 자리 a == b 에 넣으면 a 에서 시작하는 구간은 밀리고
    a 에서 끝나는 구간은 그대로, 지운 자리 안 끝점은 a 쪽으로)."""
    d = len(s) - (b - a)
    move = lambda i, end: i + d if (i > b if end else i >= b) else min(i, a + len(s)) if i > a else i
    t = t[:a] + s + t[b:]
    ul = [[move(x, False), move(y, True)] for x, y in ul]
    links = [{**l, "at": [move(l["at"][0], False), move(l["at"][1], True)]} for l in links]
    for l in links:
        l["text"] = t[l["at"][0]:l["at"][1]]
    return t, ul, links


def put_marks(x, text, old, ul, links):
    """칸(또는 표 칸) x 에 글과 밑줄·링크 자리를 둔다 — 다시 지은 글이면 자리를 옮긴다."""
    if text != old:
        ul, links = relocate(text, old, ul, links)
    x["text"] = text
    if ul:
        x["underline"] = ul
    if links:
        x["links"] = links
    return x

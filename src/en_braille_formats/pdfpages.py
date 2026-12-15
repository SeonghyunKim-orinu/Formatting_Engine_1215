"""[층 4] 인쇄 PDF 대조로 원본 쪽 경계 찾기, 문단 분할(cont·join). 할 일 4-2 (2차 기획서 4.7).

구조는 원고(DOCX)에서, 원본 쪽 경계는 같은 원고의 인쇄 PDF에서 얻는다.
1. PDF 쪽마다 글을 뽑고 머리말·꼬리말(여러 쪽에 되풀이되는 위·아래 줄)과 쪽 번호 줄을 걷는다(R01-013).
   쪽 번호 줄의 숫자는 원본 쪽 번호로 쓴다.
2. 각주 글은 인쇄본에서 쪽 아래에 있으므로 쪽 글에서 빼고, 그 쪽에 각주를 둔다(R16-012).
3. IR 본문 글(각주 제외)과 PDF 쪽 글을 같은 방식(글자·숫자만 소문자)으로 정규화해, 각 쪽 첫머리 글을
   IR 글에서 차례로 찾는다. 찾은 자리가 단락 안이면 단락을 나눠 cont 단락을 만든다.
   낱말 경계면 join="space", 낱말 안이면 join="none"(인쇄본대로 나눔, R01-091).
4. 찾지 못한 쪽, Word 쪽 수와 PDF 쪽 수가 다른 경우는 PAGE_COUNT_MISMATCH로 묻는다.
PDF 글은 pypdf(BSD-3)로 읽는다. 대조 함수(place_pages)는 쪽 글 목록만 받으므로 PDF 없이 시험한다.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

Alert = tuple[str, str, tuple[str, ...], str]          # (코드, 위치, 규칙, 설명) — api가 Alerts에 넣는다

_NUM_LINE = re.compile(r"^\s*(\d{1,4}|[ivxlcdm]{1,8})\s*$", re.I)
_OPENERS = "“‘\"'([{«"                                # 새 쪽 첫 낱말 앞에 붙은 여는 부호는 새 쪽으로
_EDGE = 3                                             # 머리말·꼬리말을 찾을 위·아래 줄 수
_ANCHORS = (48, 32, 20, 12)


def read_pdf_pages(path: str | Path) -> list[str]:
    """인쇄 PDF → 쪽마다 글 (pypdf)."""
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(str(path)).pages]


def _key(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip().lower()


def strip_furniture(pages: list[str]) -> tuple[list[str], list[str | None]]:
    """쪽 글에서 머리말·꼬리말과 쪽 번호 줄을 걷는다 (R01-013). (걷은 글, 쪽마다 찾은 쪽 번호)."""
    lines = [[ln for ln in p.splitlines()] for p in pages]
    edge = Counter()
    for ls in lines:
        nonblank = [i for i, ln in enumerate(ls) if ln.strip()]
        near = set(nonblank[:_EDGE] + nonblank[-_EDGE:])
        edge.update({_key(ls[i]) for i in near if not _NUM_LINE.match(ls[i])})
    need = max(2, (len(pages) * 3 + 4) // 5)          # 60% 이상 쪽에 되풀이
    furniture = {k for k, c in edge.items() if c >= need and k}
    out, nums = [], []
    for ls in lines:
        nonblank = [i for i, ln in enumerate(ls) if ln.strip()]
        near = set(nonblank[:_EDGE] + nonblank[-_EDGE:])
        num, keep = None, []
        for i, ln in enumerate(ls):
            if i in near and _key(ln) in furniture:
                continue
            m = _NUM_LINE.match(ln) if i in near else None
            if m and num is None:
                num = m.group(1)
                continue
            keep.append(ln)
        out.append("\n".join(keep).strip())
        nums.append(num)
    return out, nums


def _norm(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKC", s).lower() if ch.isalnum())


def _segments(node: dict) -> list[str]:
    t = node["type"]
    if t in ("para", "heading"):
        return [node.get("text", "")]
    if t == "list":
        return [it.get("text", "") for it in node.get("items", [])]
    if t == "table":
        return [" ".join(node.get("cells", []))]
    return []


def _stream(nodes: list[dict]) -> tuple[str, list[tuple[int, int, int]]]:
    """본문 노드 → 정규화 글과 글자마다 (노드 번호, 조각 번호, 원래 글 자리)."""
    chars, owner = [], []
    for i, node in enumerate(nodes):
        for s, seg in enumerate(_segments(node)):
            for o, ch in enumerate(seg):
                for c in unicodedata.normalize("NFKC", ch).lower():
                    if c.isalnum():
                        chars.append(c)
                        owner.append((i, s, o))
    return "".join(chars), owner


def _find(S: str, anchor_src: str, cursor: int, expected: int) -> int | None:
    """쪽 첫머리 글을 cursor 뒤에서 찾는다. 여러 곳이면 기대 자리에 가장 가까운 곳."""
    for n in _ANCHORS:
        anchor = anchor_src[:n]
        if len(anchor) < min(n, 8) and len(anchor) < len(anchor_src):
            continue
        hits, at = [], S.find(anchor, cursor)
        while at != -1 and len(hits) < 50:
            hits.append(at)
            at = S.find(anchor, at + 1)
        if hits:
            return min(hits, key=lambda h: abs(h - expected))
    return None


def _cut(text: str, o: int) -> tuple[int, str] | None:
    """원래 글 자리 o(새 쪽 첫 글자) → (자르는 자리, join). 단락 첫머리면 None."""
    j = o
    while j > 0 and text[j - 1] in _OPENERS:
        j -= 1
    if not text[:j].strip():
        return None
    if text[j - 1].isspace():
        return j, "space"
    return j, "none"


def place_pages(data: dict, pages: list[str], *, expected: int | None = None) -> tuple[dict, list[Alert]]:
    """IR(쪽 노드는 무시)과 인쇄 PDF 쪽 글로 원본 쪽 경계를 넣은 새 IR을 만든다 (2차 기획서 4.7)."""
    alerts: list[Alert] = []
    texts, nums = strip_furniture(pages)
    body = [n for n in data.get("body", [])]
    first_n = next((n.get("n") for n in body if n.get("type") == "page"), None) or "1"
    nodes = [n for n in body if n.get("type") != "page"]
    notes = [(i, n) for i, n in enumerate(nodes) if n["type"] == "footnote"]
    main = [n for n in nodes if n["type"] != "footnote"]
    main_of = {}                                       # 각주 → 앞 본문 노드 번호 (main 기준)
    k = -1
    for n in nodes:
        if n["type"] == "footnote":
            main_of[id(n)] = k
        else:
            k += 1

    # 각주 글을 쪽 글에서 빼고 각주가 인쇄된 쪽을 기록 (R16-012)
    P = [_norm(t) for t in texts]
    note_page: dict[int, int] = {}
    for _, note in notes:
        key = _norm(note.get("text", ""))
        for pi in range(len(P)):
            if key and key in P[pi]:
                P[pi] = P[pi].replace(key, "", 1)
                note_page[id(note)] = pi
                break

    S, owner = _stream(main)
    starts: list[int | None] = [0] + [None] * (len(P) - 1)
    cursor = 0
    for pi in range(1, len(P)):
        if not P[pi]:
            continue
        prev = max((x for x in starts[:pi] if x is not None), default=0)
        exp = prev + sum(len(P[q]) for q in range(pi - 1, pi) if P[q])
        at = _find(S, P[pi], cursor, max(exp, cursor))
        if at is None:
            alerts.append(("PAGE_COUNT_MISMATCH", f"원본 쪽 {pi + 1}", ("R01-092",),
                           "인쇄 PDF 쪽 첫머리 글을 원고에서 찾지 못해 쪽 경계를 넣지 못함 — page 노드를 사람이 고쳐야 함"))
            continue
        starts[pi] = cursor = at
    for pi in range(len(P) - 1, 0, -1):               # 빈 쪽: 다음 글 있는 쪽과 같은 자리
        if not P[pi] and starts[pi] is None:
            nxt = next((starts[q] for q in range(pi + 1, len(P)) if starts[q] is not None), len(S))
            starts[pi] = nxt
    if expected is not None and expected != len(pages):
        alerts.append(("PAGE_COUNT_MISMATCH", "문서 전체", ("R01-092",),
                       f"원고 쪽 수({expected})와 인쇄 PDF 쪽 수({len(pages)})가 다름"))

    # 쪽 번호: 모든 쪽에 인쇄된 번호가 있으면 그것, 아니면 첫 page 노드부터 하나씩
    if all(nums) and nums:
        labels = [str(x) for x in nums]
    else:
        base = int(first_n) if str(first_n).isdigit() else 1
        labels = [str(base + i) for i in range(len(P))]

    def page(pi):
        return {"type": "page", "n": labels[pi]}

    # 경계 → (노드, 조각, 원래 자리)
    at_node: dict[int, list[tuple[int, int, int]]] = {}
    tail: list[int] = []
    for pi in range(1, len(P)):
        s = starts[pi]
        if s is None:
            continue
        if s >= len(S):
            tail.append(pi)
            continue
        i, seg, o = owner[s]
        at_node.setdefault(i, []).append((pi, seg, o))

    out: list[tuple[dict, int]] = [(page(0), -1)]       # (노드, main 번호)
    for i, node in enumerate(main):
        cuts = sorted(at_node.get(i, []), key=lambda c: (c[1], c[2]))
        t = node["type"]
        if t == "para":
            text, splits = node["text"], []              # [(자르는 자리, 쪽, join)]
            for pi, _, o in cuts:
                c = _cut(text, o)
                if c is None or (splits and c[0] <= splits[-1][0]):
                    out.append((page(pi), -1))          # 단락 앞에서 쪽이 바뀜
                else:
                    splits.append((c[0], pi, c[1]))
            if not splits:
                out.append((node, i))
                continue
            out.append(({**node, "text": text[:splits[0][0]].rstrip()}, i))
            for k, (at, pi, join) in enumerate(splits):
                end = splits[k + 1][0] if k + 1 < len(splits) else len(text)
                out.append((page(pi), -1))
                out.append(({"type": "para", "style": node.get("style", "indented"),
                             "text": text[at:end].rstrip(), "cont": True, "join": join}, i))
        elif t == "list":
            items, from_ = node["items"], 0
            for pi, seg, _ in cuts:                      # 항목 사이에서 나눔(항목 안이면 그 항목 앞)
                if seg > from_:
                    out.append(({**node, "items": items[from_:seg]}, i))
                    from_ = seg
                out.append((page(pi), -1))
            out.append(({**node, "items": items[from_:]}, i))
        else:
            for pi, _, _ in cuts:
                out.append((page(pi), -1))
            out.append((node, i))
    out += [(page(pi), -1) for pi in tail]

    # 각주: 인쇄된 쪽의 끝(다음 page 노드 앞)에, 못 찾았으면 앞 본문 조각 뒤에
    page_pos = {}
    for idx, (n, _) in enumerate(out):
        if n["type"] == "page":
            page_pos.setdefault(labels.index(n["n"]) if n["n"] in labels else -1, idx)
    inserts: list[tuple[int, int, dict]] = []
    for order, (_, note) in enumerate(notes):
        pi = note_page.get(id(note))
        if pi is not None:
            nxt = [page_pos[q] for q in range(pi + 1, len(P)) if q in page_pos]
            pos = nxt[0] if nxt else len(out)
        else:
            pred = main_of[id(note)]
            pos = max((idx + 1 for idx, (_, src) in enumerate(out) if src == pred), default=1)
        inserts.append((pos, order, note))
    for pos, _, note in sorted(inserts, key=lambda x: (x[0], x[1]), reverse=True):
        out.insert(pos, (note, -2))
    # 같은 자리 각주는 원고 순서대로
    result = [n for n, _ in out]
    return {**data, "body": _order_notes(result, [n for _, n in notes])}, alerts


def _order_notes(body: list[dict], order: list[dict]) -> list[dict]:
    """이어진 각주 묶음 안에서 원고 순서를 지킨다."""
    rank = {id(n): k for k, n in enumerate(order)}
    out, run = [], []
    for n in body + [None]:
        if n is not None and n["type"] == "footnote":
            run.append(n)
            continue
        out += sorted(run, key=lambda x: rank.get(id(x), 0))
        run = []
        if n is not None:
            out.append(n)
    return out

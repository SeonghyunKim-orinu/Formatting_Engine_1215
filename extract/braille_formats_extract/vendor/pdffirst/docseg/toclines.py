"""차례 줄 나누기 — kordoc 이 차례(목차) 인쇄 줄 둘 이상을 한 줄 글로 섞어 낸 것을 PDF 인쇄 줄마다 「제목 쪽 번호」 한 줄로 되돌린다.
kordoc 은 무괘선 표로 읽은 차례에서 아래 행을 윗행에 붙여 칸 차례로 잇고(제목 둘 뒤에 쪽 번호 둘),
채움 기호 줄 끝을 한 조각으로 내 줄 경계를 놓치기도 한다(제목·탭·쪽 번호 꼴 두 줄이 한 줄로).
근거는 PDF 글자의 기준선(인쇄 줄)과 줄 끝 쪽 번호 자리다. 줄 끝 쪽 번호로 끝나지 않는 인쇄 줄은 제목이 다음 줄로 꺾인 것이라 잇는다."""
import re
import unicodedata

from .common import LEADERS, TEXT_TYPES
from .marks import put_marks
from .pagefacts import char_lines

PAGE_LABEL = re.compile(r"\d{1,4}|[ivxlc]{1,7}", re.I)       # 쪽 번호 (kordoc 차례 판정과 같은 꼴)
GAP = 2.0                                                    # 채움 기호 없이 쪽 번호를 띄운 거리 (글자 크기 배, 근거 밖 판단: 낱말 사이보다 넉넉히)
BUDGET = 20000                                               # 글 조각 ↔ 인쇄 줄 맞추기 탐색 상한
FILL = set(unicodedata.normalize("NFKC", LEADERS))           # 채움 기호를 비교하는 글(NFKC)과 같은 꼴로 (ㆍ→ᆞ, …→...)


def print_rows(page, r):
    """칸 r 에 든 빈칸 아닌 PDF 글자를 기준선으로 묶은 인쇄 줄 [[(글자, 상자, 크기)]] (위→아래, 줄 안은 왼쪽→오른쪽).
    기준선 차이가 글자 크기 0.3배 안이면 한 줄."""
    inside = lambda b: r[0] - 1 <= (b[0] + b[2]) / 2 <= r[2] + 1 and r[1] - 1 <= (b[1] + b[3]) / 2 <= r[3] + 1
    cs = sorted(((unicodedata.normalize("NFKC", c), b, sz, y) for ln in char_lines(page) for c, b, sz, y in ln
                 if c.strip() and inside(b)), key=lambda c: c[3])
    rows = []
    for c, b, sz, y in cs:
        if rows and y - rows[-1][0] <= 0.3 * max(sz, rows[-1][1]):
            rows[-1][2].append((c, b, sz))
        else:
            rows.append([y, sz, [(c, b, sz)]])
    return [sorted(row, key=lambda c: c[1][0]) for _, _, row in rows]


def label_end(row):
    """인쇄 줄이 차례 줄 끝 쪽 번호로 끝나는가 — 끝 숫자(로마 숫자) 덩어리가 채움 기호 셋 이상 뒤이거나 글자 크기 GAP 배 넘게 떨어져 있고,
    그 앞 제목은 글자로 끝난다(숫자로 끝나면 표의 수 열과 가르지 못해 보지 않는다). 쪽 번호 값(정수) 또는 None."""
    k = len(row)
    while k and (row[k - 1][0].isdigit() or row[k - 1][0].lower() in "ivxlc") \
            and (k == len(row) or row[k][1][0] - row[k - 1][1][2] < 0.5 * row[k][2]):
        k -= 1
    lab = "".join(c[0] for c in row[k:])
    if not PAGE_LABEL.fullmatch(lab) or k == 0:
        return None
    j = k
    while j and all(ch in FILL for ch in row[j - 1][0]):
        j -= 1
    if j == 0 or not (k - j >= 3 or row[k][1][0] - row[k - 1][1][2] >= GAP * row[k][2]):
        return None
    head = row[j - 1][0]
    if head[-1].isdigit() or not any(ch.isalpha() for c in row[:j] for ch in c[0]):
        return None
    return int(lab) if lab.isdigit() else 0


def assign(tokens, rows):
    """글 조각(빈칸 없는 글) 차례대로 인쇄 줄에 맞춘 [(줄 번호, 줄 안 첫 글자 자리)] 또는 None.
    조각 글자는 한 인쇄 줄의 다음 글자들과 차례로 같아야 하고, 그 사이 채움 기호는 건너뛴다. 끝나면 줄마다 채움 기호 말고 남은 글자가 없어야 한다."""
    texts = ["".join(c[0] for c in row) for row in rows]

    def take(i, p, t):
        q = p
        while q < len(texts[i]) and texts[i][q] in FILL and texts[i][q] != t[0]:
            q += 1
        return (q, q + len(t)) if texts[i].startswith(t, q) else None

    def options(k, pos):
        for i, p in enumerate(pos):
            if k < len(tokens) and (hit := take(i, p, tokens[k])):
                yield i, hit[0], pos[:i] + (hit[1],) + pos[i + 1:]

    start = (0,) * len(rows)
    stack, path, seen = [(start, options(0, start))], [], {(0, start)}   # 깊이 우선(재귀 없이, 조각 수가 많은 칸도)
    for _ in range(BUDGET):
        if not stack:
            return None
        pos, it = stack[-1]
        if len(path) == len(tokens) and all(all(ch in FILL for ch in texts[i][p:]) for i, p in enumerate(pos)):
            return list(path)
        nxt = next(it, None)
        if nxt is None:
            stack.pop()
            if path:
                path.pop()
            continue
        i, at, pos = nxt
        if (len(path) + 1, pos) not in seen:
            seen.add((len(path) + 1, pos))
            path.append((i, at))
            stack.append((pos, options(len(path), pos)))
    return None


def split_line(line, at, rows, ends):
    """한 줄 글 line 을 인쇄 줄 묶음마다 [(글, 줄 번호들)] 로. at: 조각 [(시작, 끝, 줄 번호, 줄 안 자리)].
    걸친 인쇄 줄이 모두 한 단(가로로 겹침)일 때만. 줄 끝 쪽 번호가 있는 인쇄 줄 뒤에서 끊고, 묶음 안 조각은 인쇄 줄·줄 안 자리 차례로 잇는다
    (kordoc 에서 바로 이어진 조각 사이는 kordoc 사이 글 그대로, 아니면 빈칸 하나)."""
    used = sorted({a[2] for a in at})
    if max(rows[i][0][1][0] for i in used) >= min(rows[i][-1][1][2] for i in used):
        return None                                  # 가로로 겹치지 않는 줄 = 나란한 단(두 단 차례)의 줄, 위아래 차례가 아니다
    groups, cur = [], []
    for i in used:
        cur.append(i)
        if ends[i] is not None:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    labels = [ends[g[-1]] for g in groups if ends[g[-1]] is not None]
    if len(groups) < 2 or any(b < a for a, b in zip(labels, labels[1:])):   # 차례 쪽 번호는 아래로 갈수록 줄지 않는다
        return None
    out = []
    for g in groups:
        parts = sorted((a for a in at if a[2] in g), key=lambda a: (a[2], a[3]))
        s = line[parts[0][0]:parts[0][1]]
        for p, q in zip(parts, parts[1:]):
            s += (line[p[1]:q[0]] if at.index(q) == at.index(p) + 1 else " ") + line[q[0]:q[1]]
        out.append((s, g))
    return out


def regroup(t, rows):
    """칸 글 t 의 줄(\\n)마다 인쇄 줄 묶음 [[(글, 줄 번호들)]] — 나눌 줄이 없거나 글이 PDF 글자와 다 맞지 않으면 None. rows: print_rows."""
    ends = [label_end(row) for row in rows]
    if len(rows) < 2 or not any(e is not None for e in ends[:-1]):
        return None
    toks = [(m.start(), m.end(), unicodedata.normalize("NFKC", m.group())) for m in re.finditer(r"\S+", t)]
    got = assign([k[2] for k in toks], rows)
    if got is None:
        return None
    start, new = 0, []
    for ln in t.split("\n"):
        at = [(a - start, b - start, i, p) for (a, b, _), (i, p) in zip(toks, got) if start <= a < start + len(ln)]
        parts = split_line(ln, at, rows, ends) if len({a[2] for a in at}) >= 2 else None
        new.append(parts or [(ln, sorted({a[2] for a in at}))])
        start += len(ln) + 1
    return None if all(len(p) == 1 for p in new) else new


def split(doc, out, stats):
    """글 칸마다 줄(\\n) 글이 인쇄 줄 둘 이상에 걸치고 그 가운데 마지막 아닌 인쇄 줄이 쪽 번호로 끝나면 인쇄 줄 묶음마다 나눈다.
    여러 줄 칸(kordoc 이 차례를 한 칸에 줄마다 낸 것)은 칸 안 줄로, 한 줄 칸(차례 줄마다 칸을 낸 것)은 칸으로 나눈다
    (근거 밖 판단: 나눈 줄을 담는 단위는 그 칸을 낸 kordoc 의 단위를 따른다).
    글이 PDF 글자와 다 맞지 않으면 그대로 둔다."""
    res = []
    for x in out:
        t, r = x.get("text"), x.get("bbox")
        if x["type"] not in TEXT_TYPES or not t or not r:
            res.append(x)
            continue
        rows = print_rows(doc[x["page"] - 1], r)
        new = regroup(t, rows)
        if new is None:
            res.append(x)
            continue
        stats["차례 줄 나눔"] += sum(len(p) - 1 for p in new)
        keep = {k: v for k, v in x.items() if k not in ("text", "underline", "links", "bbox")}
        marks = (x.get("underline", []), x.get("links", []))
        if "\n" in t:
            res.append(put_marks({**keep, "bbox": r}, "\n".join(s for p in new for s, _ in p), t, *marks))
            continue
        for s, g in new[0]:
            cs = [c[1] for i in g for c in rows[i]]
            res.append(put_marks({**keep, "bbox": [r[0], round(min(b[1] for b in cs), 2), r[2], round(max(b[3] for b in cs), 2)]}, s, t, *marks))
    return res


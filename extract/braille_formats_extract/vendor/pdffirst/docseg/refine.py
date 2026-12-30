"""추정 보정 — PDF 글자 크기·줄 위치로 kordoc 판정을 다듬는다: 제목 판정, 칸 나누기·잇기, 항목 기호."""
import collections
import re
import unicodedata

from ..pdfpage import Rect

from .common import BULLET, GANADA, HANGUL, HEAD_RATIO, ITEM, ITEM_MARK, NUM_HEAD, TEXT_TYPES, TITLE_OPEN, TOC_LINE, TOC_ROW
from .marks import put_marks, relocate
from .pagefacts import bold, face, per_page, size, textblocks, weights

SENTENCE = re.compile(r"(?:다|요)\.\s*$")
NOT_HEAD = re.compile(r"(?:귀하|귀중|\(인\)|:\s*\S*)\s*$|년\s+월\s+일")    # 서식의 받는 이·서명·빈칸 줄
OPEN_END = re.compile(r"[.?!:)」』\]]\s*$|(?:다|요|음|함|됨|임)\.?\s*$")


def body_sizes(doc, out):
    """쪽 본문 크기 = 그 쪽 문단·목록 칸(과 kordoc 이 제목으로 본 30자 넘는 문장) 글자 크기의 최빈값 — 표·글상자 글,
    짧은 제목은 뺀다. 글이 적은 쪽은 문서 전체 기준, 그래도 모자라면 비워 두고 head_type 이 쪽 전체로 잰다. {쪽 번호(0부터): 크기}"""
    local = {}
    prose = collections.defaultdict(collections.Counter)
    for x in out:
        if x.get("bbox") and not x.get("box") and (x["type"] in ("paragraph", "list")
                                                   or x["type"] == "heading" and len(x.get("text") or "") > 30):
            prose[x["page"]] += size(doc[x["page"] - 1], x["bbox"])
    whole = sum(prose.values(), collections.Counter())
    for n, c in prose.items():
        src = c if sum(c.values()) >= 100 else whole if sum(whole.values()) >= 100 else None
        if src:
            local[n - 1] = src.most_common(1)[0][0]
    return local


def head_types(doc, out, stats, local):
    """제목 판정 보정(head_type)을 칸마다 하고, 새로 제목이 된 칸끼리 바로 위아래로 붙어 이어지면(줄 간격 안) 줄마다 쪼개진
    한 문단이라 되돌린다(원래 제목 칸 밑 소제목은 둔다). local: body_sizes 결과."""
    prose = collections.defaultdict(list)
    for x in out:
        if x.get("bbox") and x["type"] in ("paragraph", "list") and not x.get("box"):
            prose[x["page"]].append(x["bbox"])
    for x in out:
        if x.get("bbox") and x["type"] in TEXT_TYPES and not x.get("box"):
            old = x["type"]
            x["type"] = head_type(x, doc[x["page"] - 1], Rect(x["bbox"]), local, stats, prose[x["page"]])
            if x["type"] == "heading" != old:
                x["_was"] = old
    for a, b in zip(out, out[1:]):
        if (a.get("_was") or a.get("_run")) and b.get("_was") and b["type"] == "heading" and (a["type"] == "heading" or a.get("_run")) and a.get("page") == b.get("page") \
                and a.get("bbox") and b.get("bbox") and 0 <= b["bbox"][1] - a["bbox"][3] <= 0.6 * min(a["bbox"][3] - a["bbox"][1], 14):
            for y in (a, b):
                if y.get("_was"):
                    y["type"], y["_run"] = y.pop("_was"), True
                    stats["제목으로"] -= 1
    for x in out:
        x.pop("_was", None)
        x.pop("_run", None)
    return out


def body_bold(page):
    """쪽 글자 가운데 굵은 글자 비율 — 쪽 전체가 굵으면 굵기는 제목 표시가 아니다."""
    return per_page(page, "_body_bold", lambda p: bold(p, p.cropbox))


def body_face(page):
    """쪽 본문 글꼴·색 — 쪽 전체 글자의 (글꼴, 색) 최빈값."""
    return per_page(page, "_body_face", face)


def page_size(page):
    """쪽에서 가장 많은 글자 크기 — 글자 없는 쪽은 None."""
    return per_page(page, "_page_size", lambda p: next((s for s, _ in size(p).most_common(1)), None))


def demote(x):
    """제목이 아닌 제목 칸의 종류 — 항목 기호가 있으면 목록(목록에는 단계가 없어 level 을 뺀다), 없으면 문단."""
    if not ITEM_MARK.match(x["text"]):
        return "paragraph"
    x.pop("level", None)
    return "list"


NAME = re.compile(r"([^(:：※]+)(?:\([^()]*\)|※.*)*")


def bold_name(page, r, t):
    """항목 줄 이름(항목 기호와 줄 끝 덧말 「(…)」「※ …」을 뺀 글)이 통째로 굵은가 — 굵기를 알 수 있는 글자로 본다.
    이름 뒤에 내용이 이어지는 줄(「이름: 내용」「(이름) 내용」)은 이름만 굵어도 아니다."""
    ws = weights(page, r)[len("".join(ITEM_MARK.match(t)[1].split())):]
    m = NAME.fullmatch("".join(c for c, _ in ws))
    name = [b for c, b in ws[:m.end(1)] if c.isalnum() and b is not None] if m else []
    return bool(name) and all(name)


def head_type(x, page, r, local, stats, prose=()):
    """제목 판정 보정 — 쪽 본문 글자 크기(body_sizes)와 칸 글자 크기를 견준다.
    본문 크기라도 굵게 쓴(획 덧그림 포함) 40자 이하 한 줄은 제목(쪽 본문이 굵지 않을 때).
    본문보다 1.2배(번호 붙은 줄 1.05배, 굵거나 글꼴이 다른 줄 1.1배) 넘게 크고 짧은(60자·두 줄 이하) 칸은 항목 기호·문장 끝·서식 줄이 아니면 제목.
    본문 크기의 제목 칸이 30자 넘는 「…다.」 문장이거나(크게 쓴 칸도 60자 넘는 여러 줄 문장이면), 본문과 크기·굵기·글꼴·색이 같으면(제목 표시가 없다) 목록·문단.
    차례 줄은 제목이 아니다. prose: 그 쪽 문단·목록 칸 위치.
    그 밖은 kordoc 판정 그대로."""
    most = page_size(page)
    body, own = local.get(page.number, most), size(page, r).most_common(1)      # 문단 칸이 없는 쪽 — 쪽 전체
    t = (x.get("text") or "").strip()
    if not body or not own or not t:
        return x["type"]
    if TOC_ROW.search(x["text"]):                  # t 는 줄 끝 탭을 뗀 글
        if x["type"] != "heading":
            return x["type"]
        stats["차례 줄 제목 → 목록·문단"] += 1
        return demote(x)
    sz = own[0][0]
    # 크기 문턱: 본문의 1.2배. 「1.」「(1)」 번호가 붙은 줄은 본문보다 조금(1.05배) 커도 되고, 굵거나 본문과 글꼴·색이 다른 줄은 1.1배
    numbered, heavy = NUM_HEAD.match(t + " ") is not None, bold(page, r) > 0.5
    need = 1.05 if numbered else 1.1 if heavy else HEAD_RATIO
    if need == HEAD_RATIO and 1.1 * body <= sz < need * body and face(page, r) != body_face(page):
        need = 1.1                                # 본문과 다른 글꼴·색(굵은 서체로 쓴 제목)도 굵은 줄처럼
    if x["type"] != "heading" and sz >= need * body and len(t) <= 60 and len(t.splitlines()) <= 2 \
            and not BULLET.match(t) and not SENTENCE.search(t) and not NOT_HEAD.search(t) and "\t" not in t \
            and len(HANGUL.findall(t)) >= 2:          # ponytail: 한국어 문서 기준 — 그림 속 로마자 이름표(「START」) 제외, 영문 문서면 다시 볼 것
        stats["제목으로"] += 1
        return "heading"
    lines = (r.y1 - r.y0) / (sz * 1.2)
    # 본문 크기라도 굵게 쓴 짧은 한 줄(본문은 굵지 않은 쪽) = 소제목. 날짜가 든 줄(보도시점)은 뺀다
    if x["type"] != "heading" and heavy and sz >= body - 0.3 and lines < 1.5 and len(t) <= 40 \
            and not BULLET.match(t) and not SENTENCE.search(t) and not NOT_HEAD.search(t) and "\t" not in t \
            and len(HANGUL.findall(t)) >= 2 and not re.search(r"\d{4}\s*[.년]\s*\d{1,2}", t) and body_bold(page) < 0.3:
        stats["굵은 줄 → 제목"] += 1
        return "heading"
    if x["type"] == "heading" and len(t) > 30 and SENTENCE.search(t) and not BULLET.match(t) \
            and (sz <= body + 0.3 or len(t) > 60 and lines >= 1.8):      # 크게 쓴 안내 문단(여러 줄 「…바랍니다.」)도 제목이 아니다
        stats["제목 → 문단"] += 1
        return "paragraph"
    # 본문과 크기·굵기·글꼴·색이 같은 제목 = 눈에 보이는 제목 표시가 없다(kordoc 이 본문 줄 조각·항목 줄을 제목으로 낸 것).
    # 항목 기호는 본문 항목에도 붙어 제목 표시로 치지 않는다(지침에 없는 판단, 사용자 기준). 항목 줄은 그 쪽에 견줄 본문이 있을 때만
    # — 같은 크기 문단·목록 칸이 있거나, 본문 크기를 잰 쪽에서 가장 많은 글자도 그 크기. 장 표지나 표만 있는 쪽의 큰 줄은 그대로.
    # 줄 전체로는 굵지 않아도 이름이 굵으면 보이는 표시다(bold_name)
    if x["type"] == "heading" and sz <= body + 0.3 and not heavy and face(page, r) == body_face(page) and (
            not ITEM_MARK.match(t) or not bold_name(page, r, t) and (page.number in local and sz <= most + 0.3
            or any(abs(s - sz) <= 0.3 for b in prose for s, _ in size(page, b).most_common(1)))):
        kind = demote(x)
        stats["표시 없는 제목 → " + ("목록" if kind == "list" else "문단")] += 1
        return kind
    return x["type"]


GANADA_ITEM = re.compile(r"\s*(" + GANADA + r")\.\s")
# 「가. 이름: 내용」 — 쌍점 뒤 같은 줄에 글이 있다. 괄호 속 쌍점(「(VPN:Virtual …)」), 숫자 사이 쌍점(「1:1 상담」), 주소의 「://」는 이름과 내용을 가르지 않는다
NAMED = re.compile(GANADA_ITEM.pattern + r"(?:\([^()\n]*\)|(?<=\d):(?=\d)|:(?=//)|[^:：()\n])+(?!(?<=\d):\d|://)[:：][^\S\n]*\S")


def item_groups(out, stats):
    """제목으로 판정된 「가.」 줄 다시 보기 — 제목은 아래 내용을 이끄는 줄이다(지침에 없는 판단, 사용자 기준).
    이어지는 가·나·다 묶음에서 줄 사이에 딸린 칸(글·표·그림)이 하나도 없거나(마지막 줄은 딸린 것의 끝을 알 수 없어 보지 않는다),
    목록 줄 또는 내용을 그 줄에 담은 「이름: 내용」 제목 줄이 하나라도 있으면 묶음의 제목 줄은 모두 목록. 그 밖은 그대로."""
    groups, last = [], None
    for i, x in enumerate(out):
        m = GANADA_ITEM.match(x.get("text") or "") if x["type"] in TEXT_TYPES else None
        if m:
            k = GANADA.index(m[1])
            if last is None or k != last + 1:
                groups.append([])
            groups[-1].append(i)
            last = k
    for g in groups:
        heads = [out[i] for i in g if out[i]["type"] == "heading"]
        bare = len(g) > 1 and g[-1] - g[0] == len(g) - 1          # 칸 번호가 잇달음 = 사이에 딸린 칸 없음
        if bare or any(out[i]["type"] == "list" for i in g) or any(NAMED.match(x["text"]) for x in heads):
            for x in heads:
                stats["가. 제목 → 목록"] += 1
                x["type"] = demote(x)
    return out


DATE = re.compile(r"\s*\d{4}\s*(?:\.|년)\s*\d{1,2}\s*(?:\.|월)?(?:\s*\d{1,2}\s*(?:\.|일)?)?\s*(?:\(\w\))?\s*")


def senders(out, stats):
    """날짜 한 줄 바로 아래 날짜와 오른쪽 끝(또는 가운데)을 맞춘 짧은 제목 칸 = 공문 발신 명의(「부산광역시장」) → 문단.
    보도자료 머리 날짜 아래 제목은 가운데가 달라 그대로."""
    for a, b in zip(out, out[1:]):
        if b["type"] == "heading" and a.get("bbox") and b.get("bbox") and a.get("page") == b.get("page") \
                and DATE.fullmatch(a.get("text") or "") and 0 < len(b.get("text") or "") <= 30:
            (a0, _, a2, _), (b0, _, b2, _) = a["bbox"], b["bbox"]
            if abs(a2 - b2) <= 3 or abs(a0 + a2 - b0 - b2) <= 10:
                b["type"] = "paragraph"
                stats["발신 명의 → 문단"] += 1
    return out


def line_text(ln):
    """rawdict 줄의 글. 글자 사이가 글자 크기 0.2배 넘게 벌어졌는데 빈칸 글자가 없으면 빈칸을 넣는다
    — 글자층에 빈칸 글자가 빠진 문서가 있어(「-현장」), 줄머리 항목 기호는 보이는 간격으로 가른다."""
    out, prev = "", None
    for sp in ln["spans"]:
        for ch in sp["chars"]:
            if prev is not None and not out[-1:].isspace() and not ch["c"].isspace() \
                    and ch["bbox"][0] - prev["bbox"][2] > 0.2 * sp["size"]:
                out += " "
            out += ch["c"]
            prev = ch
    return out


def pdf_lines(page, r):
    """영역 안 PDF 줄 [(x0, y0, y1, 글)] (위→아래)."""
    out = []
    for b in textblocks(page, "rawdict", clip=Rect(r)):
        for ln in b.get("lines", []):
            t = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", line_text(ln))   # 제어 글자(균등 배분 자리 \x01)는 빈칸
            if t.strip():
                x0, y0, _, y1 = ln["bbox"]
                out.append((x0, y0, y1, t.strip()))
    return sorted(out, key=lambda l: (round(l[1]), l[0]))


def find_head(kt, head, at):
    """kt 의 at 뒤에서 head(빈칸 무시) 가 시작하는 자리."""
    pat = r"\s*".join(map(re.escape, re.sub(r"\s", "", head)[:8]))
    m = re.compile(pat).search(kt, at)
    return m.start() if m else -1


CIRCLED = re.compile(r"[①-⑳➀-➓❶-❿]")


def split_merge(doc, out, stats):
    """칸 경계 보정 (글 칸만, 표 제외).
    나누기: 한 칸 안에서 PDF 줄 첫머리가 항목 기호(ㅇ ※ * - □ ①…)면 그 줄부터 새 칸 — kordoc 은 이웃 항목을 한 칸에 잇기도 한다.
    줄 왼쪽 끝이 첫 줄과 같아야 하지만(꺾인 줄 첫머리 「-」와 가른다), 글상자에서 풀어낸 칸은 가운데 맞춘 줄(보도자료 부제)이
    많아 보지 않는다.
    잇기: 같은 쪽 바로 다음 글 칸이 (가) 같은 줄에 바짝 붙은 짧은 조각(15자 이하 둘)이거나 (나) 쪽 폭 60% 넘게 찬 20자+ 앞 칸
    바로 아래 줄 간격(줄 높이 0.6배) 안에 붙어 있고, 앞 칸이 문장·괄호로 끝나지 않고 뒤 칸이 항목 기호·번호로 시작하지 않으면 한 칸
    — 쪼개진 줄·각주 둘째 줄."""
    res = []
    for x in out:
        r, t = x.get("bbox"), x.get("text")
        if x["type"] not in TEXT_TYPES or not r or not t:
            res.append(x)
            continue
        page = doc[x["page"] - 1]
        ls = pdf_lines(page, r)
        cuts, at = [], 0
        for i, (x0, y0, y1, lt) in enumerate(ls):
            inline = CIRCLED.match(lt) and len(CIRCLED.findall(ls[i - 1][3])) >= 2 if i else False   # 「① … ②」 한 줄 나열의 다음 줄 ③
            if i and ITEM.match(lt) and not inline and (x.get("box") or abs(x0 - ls[0][0]) <= 4) and y0 > ls[i - 1][1] + 1:
                k = find_head(t, lt, at + 1)
                if k > at:
                    cuts.append((k, y0))
                    at = k
        if not cuts:
            res.append(x)
            continue
        stats["칸 나눔"] += len(cuts)
        edges = [(0, r[1])] + cuts + [(len(t), r[3])]
        for (a, ya), (b, yb) in zip(edges, edges[1:]):
            part = {k: v for k, v in x.items() if k not in ("text", "underline", "links", "bbox")}
            part["bbox"] = [r[0], round(ya, 2), r[2], round(yb if b < len(t) else r[3], 2)]
            ul, ln = relocate(t[a:b].strip(), t, x.get("underline", []), x.get("links", []))
            put_marks(part, t[a:b].strip(), t[a:b].strip(), ul, ln)
            res.append(part)
    return merge(doc, res, stats)


def ended(t):
    """문장·괄호로 끝난 칸인가 — 마지막 여는 괄호가 닫히지 않았으면 이어진다(「소속직원(파트타임」의 「임」은 끝이 아님)."""
    return OPEN_END.search(t) and t.rfind("(") < t.rfind(")") + (")" not in t)


def same_size(sa, k):
    """앞 칸 글자 크기 분포 sa 에 크기 k 가 글자 30% 이상 있는가 — 한 줄에 괄호 속 작은 글자가 섞인 문단도 같은 크기로 본다."""
    n = sum(sa.values())
    return any(abs(z - k) <= 0.5 and c >= 0.3 * n for z, c in sa.items())


def dropped_mark(lb, t):
    """다음 칸 첫 PDF 줄이 항목 기호로 시작하거나, kordoc 글이 그 줄 맨 앞 한글 아닌 한두 글자를 빼고 시작하는가 — 빠진 글자는 글머리표
    (글자 값이 깨진 기호 「悱」도). lb: 칸 왼쪽 밖까지 읽은 PDF 줄."""
    row = "".join(l[3] for l in sorted((l for l in lb if l[1] < lb[0][2]), key=lambda l: l[0]))
    drop = lambda s: "".join(ch for ch in s if not ch.isspace() and not unicodedata.category(ch).startswith("P"))
    row, t = drop(row), drop(t)      # 빈칸·문장부호(따로 찍힌 쉼표)만 빼고 견준다 — 기호·대응 없는 글자(깨진 글머리표)는 남긴다
    k = row.find(t[:4]) if len(t) >= 4 else -1
    return bool(ITEM.match(row)) or 1 <= k <= 2 and not HANGUL.search(row[:k])     # 겹쳐 찍힌 기호(「悱悱」)까지


def full_last(page, r, lh):
    """칸 r 의 마지막 PDF 줄이 오른쪽 끝(글자 높이 두 개 안)까지 찼는가 — 줄이 꺾여 다음 줄로 이어진 표시."""
    ends = [(ln["bbox"][1], ln["bbox"][2]) for b in textblocks(page, "dict", clip=Rect(r)) for ln in b.get("lines", [])
            if "".join(sp["text"] for sp in ln["spans"]).strip()]
    if not ends:
        return False
    y = max(e[0] for e in ends)
    return max(x1 for y0, x1 in ends if abs(y0 - y) < 2) >= r[2] - 2 * lh


def merge(doc, res, stats):
    """split_merge 의 잇기 — 제목 판정 보정 뒤에도 한 번 더 돈다(kordoc 이 제목으로 낸 문단 끝 줄).
    같은 쪽 바로 다음 글 칸 b 를 앞 칸 a 에 잇는 경우 (앞 칸이 문장·괄호로 끝나지 않고 — 닫는 낫표(법령·문서 이름)로만 끝났으면 줄 간격이
    칸 안 줄 간격과 같고 왼쪽 끝이 같을 때만 —, b 가 항목 기호·번호로 시작하지 않고,
    b 글자가 a 보다 크지 않을 때):
    (가) 같은 줄에 바짝 붙은 짧은 조각 둘(15자 이하) — 쪼개진 날짜 등
    (나) 쪽 폭 60% 넘게 찬 20자+ a 의 바로 아래 줄, 글자 크기가 같음 — 줄 간격이 a 의 실제 줄 간격(두 줄+면 PDF 줄로 잼,
         글자 높이 0.6배를 넘지 않음) 안이거나, 그 줄 간격과 같고(±0.5) 왼쪽 끝이 같거나(줄이 성긴 문서),
         b 가 a 보다 들여 쓰였으면(항목 내어쓰기) 글자 높이 안.
         b 왼쪽 끝은 a 보다 글자 높이 넘게 왼쪽이 아니어야 한다. b 가 항목 기호·번호·여는 괄호 제목으로 시작하면 잇지 않는다.
    그다음 글머리표만 든 칸(「•」)은 같은 줄 오른쪽 가까운 글 칸 앞에 붙인다."""
    merged = []
    for x in res:
        p = merged[-1] if merged else None
        closed = bool(p and p.get("text") and ended(p["text"]))
        bracket = closed and re.search(r"[」』]\s*$", p["text"]) and not SENTENCE.search(p["text"].rstrip("」』 "))   # 법령·문서 이름 낫표
        if p and p["type"] in TEXT_TYPES and x["type"] in TEXT_TYPES and p.get("page") == x.get("page") and p.get("bbox") and x.get("bbox") \
                and not p.get("box") and not x.get("box") and p.get("text") and x.get("text") \
                and (not closed or bracket) and not ITEM.match(x["text"].lstrip()) and not ITEM_MARK.match(x["text"]) \
                and not NUM_HEAD.match(x["text"]) and not TITLE_OPEN.fullmatch(x["text"]) \
                and not TOC_LINE.search(p["text"]) and not TOC_LINE.search(x["text"]):      # 차례 줄은 줄마다 따로
            a, b = p["bbox"], x["bbox"]
            page = doc[x["page"] - 1]
            h = min(a[3] - a[1], b[3] - b[1], 20)
            short = lambda t: len(t) <= 15
            same_line = not closed and abs(a[1] - b[1]) <= 2 and abs(a[3] - b[3]) <= 2 and 0 <= b[0] - a[2] <= h and short(p["text"]) and short(x["text"])
            below = False
            if not same_line:
                la = pdf_lines(page, a)
                lh = min((l[2] - l[1] for l in la), default=h)
                gaps = [n[1] - o[2] for o, n in zip(la, la[1:]) if n[1] > o[2] - 1]
                gap_ok = min(max(gaps) + 2, 0.6 * lh) if gaps else 0.6 * min(lh, 14)   # 줄이 성긴 칸(그림 이름표 등)도 글자 높이 0.6배까지
                hang = b[0] > a[0] + 4
                sa, sb = size(page, a), size(page, b).most_common(1)
                lb = [l for l in pdf_lines(page, Rect(b) + (-h, 0, 0, 0)) if la and l[1] > la[-1][1] + 1]   # 앞 칸 마지막 줄에 걸친 줄은 뺀다, 왼쪽은 칸 밖 글머리표까지
                gap = lb[0][1] - la[-1][2] if la and lb else b[1] - a[3]          # kordoc 위치는 정수로 반올림돼 PDF 줄로 잰다
                exact = bool(gaps) and abs(gap - max(gaps)) <= 0.5 and abs(b[0] - a[0]) <= 2 \
                    and full_last(page, a, lh)                    # 칸 안 줄 간격 그대로, 앞 칸 끝 줄이 꽉 차 꺾인 다음 줄
                # 문턱과 같은 간격은 좌표 계산 오차(1e-6 수준)에 흔들리지 않게 조금 넉넉히 본다
                below = (-1 <= gap <= (min(lh, 14) if hang else gap_ok) + 1e-3 or exact) and b[0] >= a[0] - lh \
                    and len(p["text"]) >= 20 and a[2] - a[0] >= 0.6 * page.cropbox.width \
                    and bool(sa and sb) and same_size(sa, sb[0][0])          # 글자 크기가 같아야 한 문단
                if closed:     # 닫는 낫표로 끝난 칸(「…에 관한 규칙」)은 줄 간격이 칸 안 줄 간격과 같고 왼쪽 끝이 같을 때만 — 문장 중간 꺾임
                    below = below and exact
            if below and lb and dropped_mark(lb, x["text"]):
                below = False
            if same_line or below:
                off = len(p["text"]) + 1
                p["text"] += " " + x["text"]
                p["bbox"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                if x.get("underline"):
                    p.setdefault("underline", []).extend([[s_ + off, e + off] for s_, e in x["underline"]])
                if x.get("links"):
                    p.setdefault("links", []).extend([{**l, "at": [l["at"][0] + off, l["at"][1] + off]} for l in x["links"]])
                stats["칸 이음"] += 1
                continue
        merged.append(x)
    return lone_bullets(merged, stats)


def lone_bullets(res, stats):
    """글머리표 하나만 든 칸 → 같은 줄(위아래 2pt 안) 오른쪽 가까운(글자 높이 두 배 안) 글 칸 앞에 붙인다(포스터 배치)."""
    out, used = [], set()
    for i, x in enumerate(res):
        t = (x.get("text") or "").strip()
        if x["type"] in TEXT_TYPES and x.get("bbox") and t and ITEM.fullmatch(t):
            a = x["bbox"]
            h = a[3] - a[1]
            k = next((j for j, y in enumerate(res) if j != i and j not in used and y["type"] in TEXT_TYPES and y.get("bbox")
                      and y.get("page") == x.get("page") and abs(y["bbox"][1] - a[1]) <= 2 and 0 <= y["bbox"][0] - a[2] <= 2 * h
                      and y.get("text")), None)
            if k is not None:
                y = res[k]
                off = len(t) + 1
                y["text"] = t + " " + y["text"]
                y["bbox"] = [a[0], min(a[1], y["bbox"][1]), y["bbox"][2], max(a[3], y["bbox"][3])]
                for u in y.get("underline", []):
                    u[0] += off; u[1] += off
                for l in y.get("links", []):
                    l["at"] = [l["at"][0] + off, l["at"][1] + off]
                used.add(i)
                stats["글머리표 붙임"] += 1
    return [x for i, x in enumerate(res) if i not in used]


def items(res, stats):
    """항목 기호 — 칸 첫머리 개조식 기호(Ⅰ 1. 가. (1) ① □ ○ ㅇ - ※ 등)를 marker 로 원문 그대로 적는다.
    단계는 매기지 않는다(문서마다 체계가 달라 추출기가 해석하면 틀린다 — 점역 단계가 기호로 판단한다).
    목록 칸인데 기호가 없으면 문단으로 돌린다."""
    for x in res:
        m = ITEM_MARK.match(x.get("text") or "") if x["type"] in TEXT_TYPES else None
        if m:
            x["marker"] = m.group(1)
            stats["항목 기호"] += 1
        elif x["type"] == "list":                 # 기호 없는 목록 = kordoc 이 날짜·「붙임」 줄을 목록으로 읽은 것
            x["type"] = "paragraph"
            stats["기호 없는 목록 → 문단"] += 1

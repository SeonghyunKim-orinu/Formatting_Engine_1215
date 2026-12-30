"""글 짓기와 보정 — PDF 줄을 글로, 줄 이음·조사 붙임·프라임·로마 숫자·표 칸 원문자."""
import collections
import functools
import json
import os
import re
import sys
from pathlib import Path

from .. import pdfpage

from .. import profiles as PROF
from ..textlayer.eq_tokens import JOIN_HEAD, LABEL, MATH, SOFT, TEXT_CLASSES, math_text_on


EDGE = r"[\"'.,?!:;()\[\]<>〈〉「」『』…~·]"
# 줄머리에 홀로 설 수 없는 조사(「이」「도」「한」 하나는 지시어·관형어·단위와 겹쳐 뺀다) — 하나짜리, 겹친 것(「에서보다」「으로부터」, 첫 조사는 「가는」 같은 낱말과 안 겹치는 것만),
# 서술격 조사(「이고」「이다」)
LONE_PARTICLE = re.compile(r"(?:(?:는|은|가|를|을|의|에|에서|에게|보다|로|으로|와|과|까지|부터|만큼)"
                           r"|(?:에서|에게|으로|로|까지|부터|보다)(?:는|은|의|보다|부터|도|만)|(?:와|과)(?:의|는)"
                           r"|이(?:고|다|며|므로|지만|었다|라))[,.]?")         # 「와도」「과도」「이면」「이어서」는 낱말과 겹쳐 뺀다
WRAP_HEAD = re.compile(r"(?:일|인|라|형)(?![가-힣])")   # 수식·로마자 뒤 「일 때」「인」「라 할 때」「n형」
FIG_MARK = re.compile(r"\((?:그림|표|글상자)\d*(?:#\d+)?\)")      # 항목 표식 「(그림)」「(표1)」
WRAP_MARK = re.compile(FIG_MARK.pattern + "$")


VOCAB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vocab")


def vocab():
    return _vocab(PROF.ACTIVE.key if PROF.ACTIVE else None)


@functools.lru_cache(maxsize=None)
def _vocab(subject):
    """교과 어휘 — 저장소의 고정 파일 vocab/<교과>.json 이 먼저, 없으면 교과 PDF 들에서 읽는다(corpus_vocab).
    고정 파일이 있으면 말뭉치 PDF 없이 PDF 하나만 받아도 같은 띄어쓰기가 나온다. 다시 만들기는 harness/make_vocab.py."""
    path = os.path.join(VOCAB_DIR, f"{subject}.json")
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        if isinstance(v, dict):
            return collections.Counter(v)
    except FileNotFoundError:
        return corpus_vocab(subject)
    except (OSError, ValueError):
        pass
    print(f"경고: 어휘 고정 파일을 못 읽어 교과 PDF 에서 읽는다 — {path}", file=sys.stderr)
    return corpus_vocab(subject)


def corpus_vocab(subject):
    """같은 교과 PDF 들의 어절 빈도 — 줄 안쪽 어절과 빈칸으로 끝난 줄의 끝 어절만 (줄바꿈에 잘린 조각은 뺀다).
    교과 PDF 전체를 읽어 느리므로 캐시 폴더(PDFFIRST_CACHE, 없으면 작업 뿌리의 work/vocab_cache)에 굳혀 둔다.
    열쇠는 PDF(경로·수정 시각·크기)와 쪽 정보 층(pdfpage 소스·엔진)과 이 함수 소스라, 어느 하나가 바뀌면 다시 읽는다."""
    files = [PROF.ACTIVE.resolve_pdf(*key) for key in (PROF.ACTIVE.targets() if PROF.ACTIVE else [])]
    cache = os.path.join(_cache_dir(), f"{subject}-{_vocab_key(files)}.json") if files else None
    try:
        with open(cache, encoding="utf-8") as f:
            return collections.Counter(json.load(f))
    except (TypeError, OSError, ValueError):
        pass
    v = collections.Counter()
    for path in files:
        for pg in pdfpage.open(path):
            for line in pdfpage.text(pg, "text").split("\n"):
                _count_line(v, line)
    if cache:
        tmp = f"{cache}.{os.getpid()}"
        try:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(v, f, ensure_ascii=False)
            os.replace(tmp, cache)               # 여러 프로세스가 함께 써도 반쯤 쓴 파일을 읽지 않게
        except OSError:                          # 굳히지 못해도 어휘는 쓴다
            try:
                os.remove(tmp)
            except OSError:
                pass
    return v


def _count_line(v, line):
    """줄 하나의 어절을 v 에 센다 — 줄 안쪽 어절과, 빈칸으로 끝난 줄의 끝 어절."""
    w = line.split()
    for x in w[1:-1] + (w[-1:] if line.endswith(" ") else []):
        x = re.sub(f"^{EDGE}+|{EDGE}+$", "", x)
        if re.fullmatch("[가-힣]+", x):
            v[x] += 1
        elif t := re.search(r"(?<=[^가-힣\s])[가-힣]+$", x):
            v[TAIL + t[0]] += 1      # 기호·로마자 뒤 한글 꼬리(「C에서가」「x축상의」의 「에서가」「축상의」)


def _cache_dir():
    return os.environ.get("PDFFIRST_CACHE") or os.path.join(PROF.ROOT, "work", "vocab_cache")


def _vocab_key(files):
    import hashlib
    import inspect
    import sys
    import pypdfium2
    h = hashlib.sha1()
    for f in files:
        st = os.stat(f)
        h.update(f"{os.path.abspath(f)}\0{st.st_mtime_ns}\0{st.st_size}\n".encode())
    for src in sorted(Path(pdfpage.__file__).parent.rglob("*.py")):
        h.update(src.read_bytes())
    h.update(f"{pdfpage.ENGINE}\0{sys.version}\0{pypdfium2.PYPDFIUM_INFO}\0{pypdfium2.PDFIUM_INFO}\0{EDGE}\0{TAIL}".encode())
    h.update((inspect.getsource(corpus_vocab) + inspect.getsource(_count_line)).encode())
    return h.hexdigest()[:16]


TAIL = "~"                                       # vocab 안 한글 꼬리 열쇠 머리 — 낱말 열쇠와 섞이지 않게


def word_heads(v):
    """어휘 낱말의 앞 조각 모음 — 줄바꿈에 잘린 뒤 조각이 낱말이 아닐 때 앞 조각과 이어 낱말 머리가 되는지 본다."""
    if _HEADS[0] is not v:                     # ponytail: 마지막 어휘 하나만 기억
        _HEADS[:] = [v, {k[:i] for k in v if not k.startswith(TAIL) for i in range(2, len(k) + 1)}]
    return _HEADS[1]


_HEADS = [None, None]


HADA = re.compile(r"하(?:시오|여|였다|였을|였고|고|는|는지|면|며|지|기|게|도록|다)|했(?:다|는지|을|고|으며|으므로)?|한다|합니다"
                  r"|하므로|하였는지|하는지를|함|할|해|해야|해서|해도|해진다|해졌다")         # 하다 활용 어절 (줄머리 낱말 전체)
_HADA_STEMS = [None, None]


def hada_stems(v):
    """어휘에서 「…하다」 꼴로 쓰인 2자 이상 앞말(「확인」「흡수」). 조사·어미로 끝난 것(「은하는」의 「은」)은 뺀다."""
    if _HADA_STEMS[0] is not v:                # ponytail: 마지막 어휘 하나만 기억, 어휘를 바꿔 가며 부르면 다시 계산
        end = re.compile(f"(?:{HADA.pattern})$")
        _HADA_STEMS[:] = [v, {k[:m.start()] for k in v if not k.startswith(TAIL) and (m := end.search(k)) and m.start() > 1
                              and not re.search("(?:[은는을를라고게며면]|도록)$", k[:m.start()])}]
    return _HADA_STEMS[1]


def arrow_spacing(t):
    """수식 밖 화살표 「→」「←」 앞뒤를 한 칸씩 띄운다 — 원문 빈칸은 타자 흔적이라 들쭉날쭉하고, 점자는 앞뒤를 띄운다."""
    # 두 낱말 사이에 놓인 화살표만 — 범례 「→: …」처럼 문장 부호가 붙은 것은 그대로
    # 줄머리 화살표(앞 줄에서 넘어온 것)는 뒤만 띄운다
    # 수식은 한 글자(\x01)로 가려 수식 사이 화살표(「\( c \) →◯G →\( d \)」)도 낱말 사이로 본다
    if "\x01" in t:
        return t
    maths = MATH.findall(t)
    nxt = r"(?=[^\s:：,.)」』\]}’”<|])"           # 뒤가 낱말일 때만(문장 부호·닫는 부호·표 칸 끝은 그대로)
    m = re.sub(r"(?<=[^\s|(「『\[{‘“>])[ \t]*([→←]+)[ \t]*" + nxt, r" \1 ", MATH.sub("\x01", t))
    m = re.sub(r"(?m)^([→←]+)[ \t]*" + nxt, r"\1 ", m)                       # 줄머리: 뒤만
    m = re.sub(r"(?<=[^\s|(「『\[{‘“>])[ \t]*([→←]+)(?=\n)", r" \1", m)     # 줄끝: 앞만
    it = iter(maths)
    return re.sub("\x01", lambda _: next(it), m)


def join_wraps(text, v=None):
    """원본 줄바꿈(\\n) 가운데 낱말 중간에서 잘린 자리를 붙인다. PDF 는 줄 끝 빈칸이 있으면 어절 경계지만
    없을 때는 알 수 없어(경계인 줄도 빈칸이 자주 빠진다) 어휘로 정한다:
    잘린 두 한글 조각을 이은 말이 어휘에 있거나, 짧은 조각이 끼고 둘 다 어휘에 없으면 붙인다.
    한글 아닌 끝(「매질 A」「<보기>」「\\)」) 뒤에 조사·어미가 오면 붙인다. 표식 줄 앞뒤도 같은 판정으로 잇는다."""
    v = vocab() if v is None else v

    def glue(prev, nxt):
        A = prev.rstrip().split(" ")[-1] if prev.strip() else ""
        B = nxt.lstrip().split(" ")[0] if nxt.strip() else ""
        b = re.match("[가-힣]+", B)
        a = re.search("[가-힣]+$", A)
        if not (b and A) or WRAP_MARK.search(prev.strip()):
            return False
        if HADA.fullmatch(b[0]) and (a and a[0] in hada_stems(v) or re.search(r"[가-힣]\([가-힣]+\)$", A)):
            return True                         # 명사 + 하다 활용(「확인/하시오」「(표기)/했는지」)은 한 낱말 — 띄어 쓰지 않는다
        b = b[0]
        if a:
            a = a[0]
            if a != A and v[TAIL + a + b]:      # 기호·로마자 뒤 꼬리가 이어진 꼴로 쓰인다(「C에/서가」「\)축/상의」)
                return True
            return bool(v[a + b]) or (not v[a] and not v[b] and min(len(a), len(b)) <= 2) \
                or bool(LONE_PARTICLE.fullmatch(B)) \
                or (not v[b] and not JOIN_HEAD.match(b) and a + b[0] in word_heads(v))   # 뒤 조각이 낱말이 아니고 이으면 낱말 머리(「회/전한」「중성/자수를」)
        return bool(re.search(r"[A-Za-z0-9)>〉Ⅰ-Ⅹ]$", A) and (JOIN_HEAD.match(B) or WRAP_HEAD.match(B) or v[TAIL + b] > 1))

    # 표식이 낱말·문장을 끊으면(「B가 행 / (그림1) / 성의 중심…」) 앞뒤를 잇고 표식은 이어진 줄이 끝난 뒤에 둔다.
    # 그림·표의 실제 자리는 build_ir 이 PDF 좌표로 정한다
    ls = text.split("\n")
    out, pend, i = [], [], 0
    while i < len(ls):
        ln = ls[i]
        if out and WRAP_MARK.fullmatch(ln.strip()) and out[-1].strip() and not WRAP_MARK.fullmatch(out[-1].strip()):
            k = i
            while k < len(ls) and (not ls[k].strip() or WRAP_MARK.fullmatch(ls[k].strip())):
                k += 1
            if k < len(ls) and glue(out[-1], ls[k]):
                pend += [x.strip() for x in ls[i:k] if x.strip()]
                out[-1] = out[-1].rstrip() + ls[k].lstrip()
                i = k + 1
                continue
        if out and glue(out[-1], ln):
            out[-1] = out[-1].rstrip() + ln.lstrip()
        else:
            out += pend + [ln]
            pend = []
        i += 1
    out += pend
    return "\n".join(out)


ROMAN = {"I": "Ⅰ", "II": "Ⅱ", "III": "Ⅲ", "IV": "Ⅳ"}


def roman_numerals(rows):
    """한 문항에 로마 숫자(Ⅰ·Ⅱ)가 있으면 OCR 이 영문자로 읽은 「I, II」「E_{I}」도 로마 숫자로 — 같은 문항의 같은 이름."""
    texts = [t for cls, items in rows if cls in TEXT_CLASSES + ("표",) for _, t in items]
    if not any(re.search("[ⅠⅡⅢⅣ]", t) or re.search(r"(?<![A-Za-z\\])II(?![A-Za-z])", t) for t in texts):   # 「II」는 변수로 안 쓴다
        return rows

    def fix(t):
        out, last = [], 0
        for m in MATH.finditer(t):
            out.append(re.sub(r"(?<![A-Za-z\\])(III|II|IV|I)(?![A-Za-z])", lambda r: ROMAN[r[1]], t[last:m.start()]))
            out.append(re.sub(r"_\{\s*(III|II|IV|I)\s*\}", lambda r: "_{" + ROMAN[r[1]] + "}", m.group(0)))
            last = m.end()
        out.append(re.sub(r"(?<![A-Za-z\\])(III|II|IV|I)(?![A-Za-z])", lambda r: ROMAN[r[1]], t[last:]))
        return "".join(out)
    return [(cls, [(bb, fix(t)) for bb, t in items] if cls in TEXT_CLASSES + ("표",) else items) for cls, items in rows]


CELL_ONE = re.compile(r"(?<=\|)[ \t]*1[ \t]*(?=\|)|(?<=<td>)\s*1\s*(?=</td>)|(?<=<th>)\s*1\s*(?=</th>)")


def table_circled(rows):
    """표 칸의 ㉠·㉡ 을 OCR 이 「1」로 읽은 것을 되돌린다. 표는 그림으로 들어 있어 PDF 글자로 대조할 수 없으므로
    지문·글상자가 가리키는 원문자가 표에 하나도 없고, 그 개수와 홀로 선 「1」 칸 수가 같을 때만
    표를 행 순서로 읽은 차례대로 바꾼다. 개수가 다르면 정상값(중성자수 1 등)으로 보고 둔다."""
    body = " ".join(t for cls, items in rows if cls in ("문제(텍스트)", "글상자(텍스트)") for _, t in items)
    refs = sorted(set(re.findall(r"[㉠-㉻]", body)))         # ⓐ·ⓑ 는 그림 기호로도 쓰여 뺀다
    tables = [(i, j) for i, (cls, items) in enumerate(rows) if cls == "표" for j in range(len(items))]
    if not refs or any(re.search(r"[㉠-㉻]", rows[i][1][j][1]) for i, j in tables):
        return rows
    ones = [(i, j, m.start(), m.end()) for i, j in tables for m in CELL_ONE.finditer(rows[i][1][j][1])]
    if len(ones) != len(refs):
        return rows
    rows = [(cls, list(items)) for cls, items in rows]
    for (i, j, a, b), r in reversed(list(zip(ones, refs))):
        bb, t = rows[i][1][j]
        pad = " " if t[a:b].startswith(" ") else ""
        rows[i][1][j] = (bb, t[:a] + pad + r + (" " if t[a:b].endswith(" ") else "") + t[b:])
    return rows
MARK_BLOCK = re.compile(r"\((그림|표|글상자)\d*(?:#\d+)?\)(?:[ \t]*\n[ \t]*\(\s*(?:" + LABEL + r"|[0-9])?\s*\)[ \t]*(?=\n|$))*")


EQ_TAG = re.compile(r"\s*(?:\\\(\s*)?(⋯⋯|……|⋯|…)(?:\s*\\\))?\s*([㉠-㉻])\s*$")   # 줄 끝 식 번호 「⋯⋯ ㉠」
DISPLAY_INDENT = 15.0   # 블록 수식 줄은 요소 왼쪽 끝보다 이만큼 넘게 들여 놓인다 (가운데 정렬)
WORD_SPACE = 3.0        # 낱말 사이 빈칸 폭 어림 — 줄 끝 빈 자리에 다음 낱말이 들어가나 볼 때 더한다


def pdf_text(toks, eqs, box=None):
    """breaks 토큰 → 줄 [[윗변 y, 앞 줄과 이을 수 있나, 글(, 단 x 범위)]]. 이을 수 있는 줄 = 앞 줄이 빈칸·문장 부호 없이 끝난 것.
    단 x 범위는 단으로 나눈 줄에만 붙는다. box: 글상자 안쪽 x 범위 (왼쪽, 오른쪽).
    수학(math_text_on): 수식만 든 줄이 따로 놓였으면 블록 수식 「\\[ … \\]」 한 줄 — 원문·교정사 점자 모두 따로 한 줄이다.
    따로 놓인 줄 = 들여 놓였거나, 줄바꿈이 줄 폭 때문이 아닌 것(display_break). 표지 「(가)」 줄은 항목 줄바꿈이라 들여쓰기로만 본다."""
    brs = [t for t in toks if isinstance(t, tuple) and t[0] == "BR"]
    xs = [t[3] for t in brs] + ([box[0]] if box else [])
    left = min(xs, default=None)                # 요소 왼쪽 끝 — 줄들과 글상자 왼쪽 끝 중 작은 것 (첫 줄이 블록인 글상자)
    right = {}                                  # 단마다 오른쪽 끝 — 줄들과 글상자(단으로 나뉘면 그 단) 오른쪽 끝 중 큰 것
    for t in brs:
        edge = min(box[1], t[4][1]) if box and t[4] else box[1] if box else t[5]
        right[t[4]] = max(right.get(t[4], edge), t[5])
    out = []
    for t in toks:
        if isinstance(t, tuple) and t[0] == "BR":
            out.append([t[2], not t[1], "", t[3], False, False, t[4], t[5], t[6]])   # …, 왼쪽 x, 수식 있나, 수식 밖 글 있나,
                                                                                   # 단 x 범위, 오른쪽 x, 첫 낱말 오른쪽 x
        elif out:
            if isinstance(t, tuple):
                out[-1][2] += eqs[id(t[1])]
                out[-1][4] = True
            else:
                out[-1][2] += t
                out[-1][5] |= not re.fullmatch(r"[\s,.;:()′']*", t) and t != SOFT    # 상자 표지 「(가)」는 아래에서 줄 전체로 다시 본다
    rows = []
    for i, (y, soft, txt, x, has_eq, has_text, span, _, _) in enumerate(out):
        col = [span] if span else []
        txt = re.sub(r"\s+", " ", txt).strip()
        if math_text_on():
            txt = re.sub(r"^(\(" + LABEL + r"\))(?=\S)", r"\1 ", txt)       # 줄 머리 표지 「(가)」 뒤 한 칸 (원문 간격)
        # 수식 밖에 남은 것이 문장 부호·프라임(본문 글꼴 「′」)·상자 표지 「(가)」뿐이어야 블록. 줄 끝 식 번호 「⋯⋯ ㉠」는
        # 식에 딸린 꼬리표라 블록 안에 둔다
        tag, core = EQ_TAG.search(txt) if math_text_on() else None, txt
        if tag and MATH.search(txt[:tag.start()]):
            core = txt[:tag.start()]
        else:
            tag = None
        plain = MATH.sub("", core)
        bare = re.sub(r"\(" + LABEL + r"\)", "", plain)
        has_text = has_text and not re.fullmatch(r"[\s,.;:()′']*", bare)
        if txt and math_text_on() and has_eq and not has_text and left is not None \
                and (x - left > DISPLAY_INDENT or bare == plain and display_break(out, i, right)):   # bare == plain: 표지 없는 줄
            body = re.sub(r"\\[(\[]\s*|\s*\\[)\]]", "", core).replace("′", "'").strip()   # 줄 안 수식 감싸개는 벗긴다
            if re.fullmatch(r"[A-Z]{1,4}", body):
                continue                        # 대문자만 든 따로 놓인 줄 = 그림 꼭짓점 라벨 「AD」 (시험지 수식으로는 나오지 않는다)
            rows.append([y, False, "\\[ " + body + (f" \\quad {tag[1]} {tag[2]}" if tag else "") + " \\]"] + col)
        elif txt:
            rows.append([y, soft, txt] + col)
    return rows


def display_break(out, i, right):
    """pdf_text 줄 out[i] 앞뒤 줄바꿈이 줄 폭 때문이 아닌가 — 줄 폭을 다 써서 넘어온 본문 속 수식이 아니다.
    뒤: 다음 줄 첫 낱말이 이 줄 끝 빈 자리에 들어가는데 줄을 바꿨다.
    앞: 요소 첫 줄이거나 앞 줄이 문장 끝이고, 이 줄 뒤로 이어지는 줄이 없다 (문장 밖에 홀로 놓인 식).
    다른 단의 줄은 앞뒤 줄로 보지 않는다."""
    cur = out[i]
    prev = out[i - 1] if i and out[i - 1][6] == cur[6] else None
    nxt = out[i + 1] if i + 1 < len(out) and out[i + 1][6] == cur[6] else None
    if nxt is not None:
        return right[cur[6]] - cur[7] >= nxt[8] - nxt[3] + WORD_SPACE
    return prev is None or bool(re.search(r"[.?!][\s" + SOFT + "]*$", prev[2]))


def hada_head(prev, t, v=None):
    """줄 끝 빈칸이 있어도 이어 쓰는 「명사 + 하다 활용」(「기입(표기)/했는지」) — 하다 활용은 홀로 선 낱말이 아니다."""
    a = re.search(r"([가-힣]+)\)?$", prev)
    return bool(HADA.fullmatch(t.split(" ")[0]) and a and (re.search(r"[가-힣]\([가-힣]+\)$", prev)
                                                          or a[1] in hada_stems(vocab() if v is None else v)))


REF_HEAD = re.compile(r"\([가-힣A-Za-z0-9]{1,2}\)[을를은는이가의에와과도로]")   # 조사가 붙은 「(나)를」 — 항목 표지가 아닌 본문 참조


def join_rows(rows, v=None):
    """줄 → [[윗변 y 목록, 글(, 단 x 범위)]] — 빈칸 없이 끝난 줄은 join_wraps 어휘 판정으로 붙이고, 나머지는 줄바꿈.
    문장이 이어지는 줄의 머리가 조사뿐인 낱말이면 붙이고, 본문 참조 「(나)를」이면 빈칸으로 잇는다. 다른 단의 줄은 잇지 않는다."""
    out = []
    for y, soft, t, *col in rows:
        prev = out[-1][1] if out else ""
        cont = bool(prev) and not re.search(r"[.?!:)>〉\]]$", prev)
        if prev.endswith("\\]") or t.startswith("\\[") or (out and out[-1][2:] != col):   # 블록 수식 줄은 앞뒤와 잇지 않는다
            out.append([[y], t] + col)
        elif out and (soft and "\n" not in join_wraps(prev + "\n" + t, v) or hada_head(prev, t, v)
                    or re.search(r"[A-Za-z0-9)]$", prev) and LONE_PARTICLE.fullmatch(t.split(" ")[0])):
            out[-1][0].append(y)
            out[-1][1] += t
        elif cont and REF_HEAD.match(t):
            out[-1][0].append(y)
            out[-1][1] += " " + t
        else:
            out.append([[y], t] + col)
    return out


HEADING = re.compile(r"\s*[\[〔［]\s*([^\]〕］]{2,12}?)\s*[\]〕］]\s*")


def join_primes(t):
    """본문 글꼴 프라임 「′」「″」이 수식을 끊은 것을 한 수식으로 — 「\\( f \\)′\\( (t) \\)」「f″\\( (2) \\)」「\\( A \\)′」.
    프라임은 「'」로(「″」는 둘). 수식에 붙지 않은 점 이름(「FF′Q」)은 그대로."""
    q = lambda p: "'" * (len(p) + p.count("″"))
    t = re.sub(r"\s*\\\)([′″]+)\\\(\s*", lambda m: q(m[1]), t)
    t = re.sub(r"(?<![A-Za-z가-힣])([A-Za-z])([′″]+)\\\(\s*", lambda m: "\\( " + m[1] + q(m[2]), t)
    t = re.sub(r"\s*\\\)([′″]+)", lambda m: q(m[1]) + " \\)", t)
    return re.sub(r"\\overline\{([^{}]*)\}('+)", r"\\overline{\1\2}", t)   # 선분 「PF′」 윗줄은 프라임까지 덮는다


PARTICLE = re.compile(r"(?:(?<=[A-Za-z0-9′'})\]])|(?<=\\\)))[ \t]+(?=(?:으로|에서|에게|까지|부터|보다|이다|이고|이며|이라|가|이|을|를|의|에|는|은|와|과|로|도|만|일|인|라|므로|면|지만|어야|어서|라고|라는|라면)+(?=[ \t\n,.)?]|$)|(?:축|좌표|절편|평면))")   # 조사, 변수에 붙는 명사 「x축」「x좌표」


def attach_particles(t):
    """영문·숫자·수식 바로 뒤 조사는 붙여 쓴다 「점 P 의」→「점 P의」「\\( g(x) \\) 가」→「\\( g(x) \\)가」.
    글에 남은 배점 「[4점]」도 지운다(발문 끝 배점은 pdf_first_rows 가 PDF 값으로 다시 붙인다)."""
    t = re.sub(r"[ \t]*\[\s*\d\s*(?:\\\))?\s*점\s*\]", "", t)
    t = re.sub(r"(?:(?<=[A-Za-z0-9)\]}'])|(?<=\\\)))[ \t]+(?=,)", "", t)      # 쉼표 앞 빈칸 「B , C」
    return PARTICLE.sub("", t)

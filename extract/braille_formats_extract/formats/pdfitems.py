"""PDF 칸 → 추출 항목 공통 조각. 공문서 경로(pdf.items_of, kordoc 칸)와 시험지 경로(pdf_exam, 문항 JSON 요소)가 같이 쓴다.

인쇄 줄 → 문단(cell_paragraphs)·글 조각(text_pieces), 수식 구간 → $…$(tex), 표 칸 → 표 payload(cells_table),
그림 칸 → 그림 항목(image_item), 쪽 경계(turn), 교과 프로파일 잠금(PROFILE_LOCK). 칸 꼴은 pdffirst.segment.blocks 설명(kordoc 칸)을 따른다.
"""
import base64
import re
import threading

from ..common import tally
from ..equations.mathtex import escape_dollar
from ..parsing import EMPHASIS_CLOSE, EMPHASIS_OPEN, grid_to_rows, put_cell, table_payload
from ..qr import put_urls

# PDF 칸 안 줄바꿈은 '문단 경계'와 '칸 폭 때문에 꺾임'이 구분되지 않는다(형식 한계).
# 번호·글머리로 시작하는 줄만 항목 경계로 승격 — 지침 예 3-10·3-15의 항목별 줄바꿈을
# PDF에서도 최대한 살린다. 나머지 줄바꿈은 공백으로 잇는다.
# 로마 숫자는 뒤에 빈칸이 올 때만(「Ⅱ 추진계획」「Ⅱ. 평가」「IV. 접수」) — 로마자 꼴(I·V·X)은 낱말 「I 유형」과
# 갈리도록 마침표까지 요구하고, 붙여 쓴 「Ⅳ-1-3」은 번호가 아니다. 기호 글머리(□ ■ ※)도 빈칸이 뒤따를 때만.
# 한글 항목 글자는 가나다 차례 글자뿐 — 음절 범위(가~하)로 잡으면 낱말 끝 「죠.」「등)」이 줄 첫머리에서 항목이 된다
SPACED_START = re.compile(r"^(?:\d{1,2}[.)]\s|[①-⑳]|[㉮-㉻]|[가나다라마바사아자차카타파하][.)]\s|\(\d{1,2}\)\s|[-•▶❍○●◦*□■※]\s"
                          r"|[Ⅰ-Ⅻ]\.?\s|[IVX]{1,4}\.\s)")
# 지침 밖 판단: • ❍ ◦ 는 글에 붙여 쓴 줄(「◦노사…」)도 항목이다 — 다른 쓰임이 드문 글머리 전용 기호다. 나머지 기호는 붙으면 음수(-5)·
# 각주(*주)·자리 표시(○○시)·확인란(□남 □여)일 수 있어 빈칸을 요구한다. 뒤 글자는 엔진이 글머리 뒤를 띄우는 글자
# (ko blanks._HEAD_GLUED)와 글머리 글꼴의 빈칸 U+F020. 온도 단위(◦C·◦F), 수뿐인 줄(곱셈점 「•10」), 같은 기호가 줄 안에서 빈칸
# 뒤에 다시 글자에 붙는 줄(자리 표시 「◦월 ◦일」·선택 칸 「❍예 ❍아니오」)은 항목이 아니다 — ko marks.placeholder_mark 기준에서 앞말에도
# 붙은 기호(「◦시방서 ( )◦도면()」, 「25◦C」)만 뺐다.
# 알려진 한계: 앞줄을 보지 않아 가운뎃점 •(「서울•부산⏎•대구」)와 한 글자 익명(「김⏎◦수」)이 그 앞에서 꺾이면 항목으로 나뉜다
ITEM_START = re.compile(SPACED_START.pattern + r"|^(?!◦[CF](?![A-Za-z])|.\d[\d.,]*$)([•❍◦])(?=[가-힣A-Za-z0-9(\[「『‘“\uf020])"
                                               r"(?!.*\s\1(?!\1)\S)"
                        # 지침 밖 판단: 빈칸이 뒤따르는 글머리 전용 기호 — 도형 칸(U+25A0~25FF), 그 밖의 글머리·확인란 기호, 글자 ㅇ, 그림 글꼴의
                        # 사설 영역 글자. ▲ △ 는 한 문단 안에 이어 적는 나열(2장 3절 5. 2), 예 2-33)에 쓰여 인쇄 줄 첫머리가 줄 꺾임일 수
                        # 있고, 화살표와 ▼ ▽ ◀ ◁ 는 앞 글의 흐름·증감을, √ 는 수식을 적을 수 있어 뺀다. 알려진 한계: 사설 영역의 화살표·
                        # 수식 글자와 ▷ 로 이은 흐름이 그 앞에서 꺾이면 항목으로 나뉜다
                        r"|^(?![▲△▼▽◀◁])[■-◿✓✔➢❏-❒❖☐☑☞⬥￭‣⦁∎∘＊ㅇ\ue000-\uf8ff]\s"
                        # 지침 밖 판단: 빈칸이 뒤따르는 가운뎃점·줄표 — 낱말을 잇는 가운뎃점은 앞뒤를 붙여 적어 꺾여도 빈칸이 뒤따르지
                        # 않는다. 같은 무리 기호가 이어지는 줄(점선 「· · ·」)과 숫자가 오는 줄표 줄(기간 「2024⏎– 2025」)은 뺀다.
                        # 알려진 한계: 앞뒤를 띄운 나열(「교육⏎· 훈련」)이 그 앞에서 꺾이면 항목으로 나뉜다
                        r"|^(?:[·∙‧․･]\s+|[–‑‒]\s+(?!\d))(?![\s·∙‧․･–‑‒])")
# 지침 밖 판단: 글에 붙여 쓴 가운뎃점 줄은 항목(「·신청⏎·접수」)과 낱말 사이에서 꺾인 줄(「창업⏎·벤처」)이, 띄어 쓴 줄표+숫자 줄은 항목과
# 기간이 같은 꼴이다 — 그 글에서 같은 기호로 여는 줄이 둘 이상일 때만 항목이다. 붙여 쓴 수뿐인 줄(곱셈점 「·10」)과 붙여 쓴 줄표(음수)는
# 보지 않는다. 알려진 한계: 하나뿐인 항목 줄은 앞줄에 이어지고, 이은 글이 같은 기호 앞에서 두 번 꺾이면 항목으로 나뉜다
_REPEAT_START = re.compile(r"^(?:[·∙‧․･](?!\s*\d[\d.,]*$)\s*|[–‑‒]\s+)[^\s·∙‧․･–‑‒]")
_DATE_LIKE = re.compile(r"^\d{1,2}[.)]\s*\d{1,2}\.")  # "4. 17.(금)" — 날짜 꺾임, 항목 아님

# pdffirst 수식 칸 글의 수식 구간 (\( … \), \[ … \])
_TEX = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
TEXT_TYPES = ("heading", "paragraph", "list")

# 교과 프로파일 자리 뿌리(profiles.ROOT, 모듈 전역)를 바꾸거나 읽는 구간 — 시험지 빌드와 공문서 경로 칸 나누기(pdf.extract)가 같이 잡아
# 한 프로세스의 다른 스레드가 바뀐 뿌리로 돌지 않게 한다(ACTIVE 는 스레드마다 따로)
PROFILE_LOCK = threading.Lock()


def cell_paragraphs(text: str, start=ITEM_START) -> str:
    """셀 텍스트의 시각적 줄바꿈 → 항목 시작(start) 줄 앞만 \\n(문단 경계)으로 보존. 항목 시작은 밑줄 표지를 빼고 본다.
    ITEM_START 로 나눌 때는 되풀이되는 가운뎃점·줄표 줄(_REPEAT_START)도 항목 시작이다.
    나눈 자리를 걸친 밑줄은 앞 문단 끝에서 닫고 뒤 문단 첫머리에서 다시 연다 — 문단마다 표지 짝이 맞게."""
    o, c = EMPHASIS_OPEN["underline"], EMPHASIS_CLOSE["underline"]
    lines = [(ln, ln.replace(o, "").replace(c, "").lstrip()) for ln in map(str.strip, text.split("\n")) if ln]
    marks = [bare[0] for _, bare in lines if start is ITEM_START and _REPEAT_START.match(bare)]
    out = []
    for ln, bare in lines:
        if out and (start.match(bare) and not _DATE_LIKE.match(bare) or marks.count(bare[:1]) > 1 and _REPEAT_START.match(bare)):
            if out[-1].count(o) > out[-1].count(c):
                out[-1], ln = out[-1] + c, o + ln
            out.append(ln)
        elif out:
            out[-1] += " " + ln
        else:
            out.append(ln)
    return "\n".join(out)


def tex(t: str) -> str:
    """글의 $ → \\$, 수식 구간 \\( … \\) → $…$ (게이트웨이 계약, mathtex)."""
    return _TEX.sub(lambda m: "$" + (m[1] if m[1] is not None else m[2]).strip() + "$", escape_dollar(t))


def text_pieces(t: str, size: float, heading: bool = False, start=ITEM_START) -> list:
    """글(수식·밑줄 표지를 단 것) → 문단마다 글 조각 ("text", (글, 크기[, False, False, 제목 추정])).
    줄바꿈은 cell_paragraphs 대로 — 항목 시작(start)으로 여는 줄 앞에서만 문단을 나누고 나머지는 빈칸으로 잇는다."""
    v = (False, False, True) if heading else ()
    return [("text", (part, size) + v) for part in filter(None, cell_paragraphs(t, start).split("\n"))]


def _cell_text(c, start) -> str:
    return cell_paragraphs(tex(c.get("text") or "").replace("\t", " "), start)


def _free_col(covered, r, c) -> int:
    """행 r 에서 열 c 부터 병합 칸이 덮지 않은 첫 열."""
    while (r, c) in covered:
        c += 1
    return c


def _blocks_text(blocks, r, c, files, notes, subs, pics, start) -> str:
    """칸 안 블록 → 칸 글(글 블록만 이음). 표는 subs 에 자리 [행, 격자 열, 앞 문단 수] 와 함께, 그림은 pics 에 더한다."""
    paras = []
    for sb in blocks:
        if sb.get("table"):
            subs.append(dict(cells_table(sb["table"], files, notes, start=start),
                             anchor=[r, c, sum(1 for p in "\n".join(paras).split("\n") if p.strip())]))
        elif sb["type"] == "image":
            pics.append(image_item(sb, files, notes)[1])
        elif sb["type"] in TEXT_TYPES and sb.get("text"):
            paras.append(_cell_text(sb, start))
    return "\n".join(p for p in paras if p)


def cells_table(cells, files, notes, packed=False, start=ITEM_START):
    """표 칸 [[{text, colSpan, rowSpan, blocks}]] → 표 payload. kordoc 표는 덮인 칸도 빈 칸으로 제자리에 두므로
    칸 자리가 곧 격자 자리다 — 병합 칸이 덮은 자리는 건너뛴다 (글이 든 덮인 칸은 버리지 않고 제자리에 둔다).
    packed: 덮인 칸을 두지 않는 꼴(선으로 다시 지은 표, segment 의 source="pdf") — 칸은 행마다 덮이지 않은 다음 열에
    놓는다(hwpx 가 칸 주소로 놓는 것과 같은 격자). 칸 안 표는 kordoc 꼴이다.
    칸 안 블록(blocks)이 있으면 칸 글은 글 블록만 잇고, 표는 subs 로(자리 [행, 격자 열, 앞 문단 수]), 그림은 pics 로
    (hwpx 와 같은 꼴). start: 칸 글의 항목 시작 꼴(cell_paragraphs)."""
    grid, covered, subs, pics, max_r, max_c = {}, set(), [], [], 0, 0
    for r, row in enumerate(cells):
        c = 0
        for k, cell in enumerate(row):
            c = _free_col(covered, r, c) if packed else k
            if (r, c) in covered and not (cell.get("text") or "").strip():
                continue
            if (r, c) in covered:
                tally(notes, "표 병합 칸이 덮은 자리의 글 → 제자리 칸으로 살림")
            rs, cs = max(1, cell.get("rowSpan") or 1), max(1, cell.get("colSpan") or 1)
            if cell.get("blocks"):
                text = _blocks_text(cell["blocks"], r, c, files, notes, subs, pics, start)
            else:
                text = _cell_text(cell, start)
            put_cell(grid, r, c, rs, cs, text)
            covered |= {(r + i, c + j) for i in range(rs) for j in range(cs)} - {(r, c)}
            max_r, max_c = max(max_r, r + rs), max(max_c, c + cs)
            c += cs
    rows = grid_to_rows(grid, max_r, max_c)
    return table_payload(rows, **({"pics": pics} if pics else {}), **({"subs": subs} if subs else {}))


def image_item(b, files, notes):
    """그림 칸 → 그림 항목. 크기(pt)는 장식 판정용(build_body), 바이트는 kordoc 이 꺼낸 그림(지금 쓰는 곳 없음).
    그림 속 QR 의 웹 주소는 content 로 싣는다(qr.put_urls)."""
    x0, y0, x1, y1 = b.get("bbox") or (0, 0, 0, 0)
    info = {"w": (x1 - x0) or None, "h": (y1 - y0) or None, "desc": None, "name": None}
    put_urls(info, b.get("qr") or [], notes)
    f = files.get(b.get("text"))
    if f and f.get("data"):
        ext = (b["text"].rsplit(".", 1)[-1] if "." in b["text"] else "png").lower()
        info["data"], info["mime"] = base64.b64decode(f["data"]), f"image/{'jpeg' if ext == 'jpg' else ext}"
    return ("image", info)


def turn(items, page, n) -> int:
    """쪽 page 뒤로 쪽 n 까지 쪽 경계 항목 ("page", 쪽 번호, None) 을 items 에 더한다 — 쪽마다 하나, 빈 쪽도. → 지금 쪽."""
    while page < n:
        page += 1
        items.append(("page", page, None))
    return page

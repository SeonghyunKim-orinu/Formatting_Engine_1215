"""시험지 PDF 경로 — PDF 우선 엔진의 시험지 빌드(pdffirst.exam.build.build)를 부르고(build_exam), 빌드가 낸 문항
JSON(pdffirst.exam.schema)을 공문서 PDF 와 같은 추출 결과 {meta, items, notes} 로 옮긴다(extract). 엔진 입력 계약은 그대로다 —
문항은 엔진이 글(「N. …」 발문, 선택지)에서 다시 찾는다.

  빌드 산출                    → 항목
  구획 첫 쪽 머리 시험 이름·교시·영역 → text (표지 줄, 예 3-55 차례). 첫 구획 표지는 엔진 시험지 종류 규칙이 표지로 옮긴다.
                               뒤 구획(수학 선택과목) 표지 줄은 그 구획 쪽 경계 뒤 본문에 남고, 시험 이름 줄에 「문제지」를 두어
                               첫 줄부터 시험 표지 줄 꼴이다 — 엔진이 앞 구획 확인 사항 덩어리를 다음 표지 앞으로 옮길 때(kinds.exam_notice)
                               표지 가운데에 끼지 않게
  문항·세트 지문 (쪽, 번호 차례) → 요소를 읽는 순서(reading_order)대로, 글의 (그림N)(표N)(글상자N) 표식 자리에 그 요소
  문제·글상자 글               → text — 인쇄 줄은 잇고 항목 머리(EXAM_START) 줄과 물음 문장(_ask_split) 앞에서만 문단을 나눈다
  글상자                       → box (안 글·그림·표)
  선택지                       → text 한 문단, 표 꼴 선택지는 table
  그림                         → image (위치 크기만, 설명 없음). 선택지 그림은 선택지 글 「[그림 ①]」이 자리라 싣지 않는다
  표 (마크다운·HTML)           → table (pdfitems.cells_table, 칸 안 그림은 pics). 선 없는 표(줄 글)는 줄마다 text
  확인 사항                    → text (머리·항목 줄), 그 과목 마지막 문항 뒤 — 다음 구획 표지 줄 앞
  쪽이 바뀌는 자리             → page (문항·요소의 쪽)
  수식 \\( … \\)                → $…$ (pdfitems.tex)
문항 플래그·스키마 오류, 빠진 표지 줄·요소는 notes 에 센다. 읽기 실패는 다른 형식처럼 ParseError.
"""
import html
import re
from pathlib import Path

from ..common import load_env, parse_errors, tally
from ..parsing import file_title, plain_result
from .pdfitems import PROFILE_LOCK, SPACED_START, cell_paragraphs, cells_table, image_item, tex, text_pieces, turn


def build_exam(subject, exam_id, work, elective=None):
    """교과 subject("math"·"science")의 회분 exam_id(과탐은 과목 elective)를 빌드 → (index, 스키마 오류 목록) (build.build 그대로).
    work: 작업 폴더. 프로파일의 기본 자리 뿌리를 여기로 옮긴다 — 문항 JSON 은 work/out/<교과>/<회분>/, 검수용 문항 그림은
    work/crops/<교과>/<회분>/, 교과 어휘 캐시는 work/work/vocab_cache/. PDF 는 프로파일이 회분으로 찾는다.
    고른 프로파일(profiles.ACTIVE)은 스레드마다 따로지만 자리 뿌리(profiles.ROOT)는 모듈 전역이므로, 빌드 뒤 둘 다 되돌린다.
    빌드하는 동안 PROFILE_LOCK 을 잡는다 — 다른 스레드의 시험지 빌드·공문서 칸 나누기는 ROOT 가 돌아올 때까지 기다린다."""
    from ..pdffirst_api import build, profiles
    load_env()   # 교과 원본 PDF 폴더(MATH_PDF_ROOT·SCIENCE_PDF_ROOT)는 .env 에 둘 수 있다
    with PROFILE_LOCK:
        saved = profiles.ROOT, profiles.ACTIVE
        try:
            profiles.ROOT = str(Path(work).resolve())
            profiles.use(subject)
            return build.build(exam_id, elective)
        finally:
            profiles.ROOT, profiles.ACTIVE = saved


_SIZE = 10.0   # 글자 크기 — 문항 JSON 에 없다. 공문서 PDF 가 위치를 모르는 칸에 쓰는 값과 같다

# 시험지 글의 항목 머리 — 번호와 빈칸이 뒤따르는 글머리(SPACED_START)에 더해 〈보기〉 항목 「ㄱ. 」, 실험 단계·조건 「(가) 」, 빈칸 없는 글머리
# 「◦D가 …」·범례 기호 「⊙ 나오는 방향」, 줄 전체가 머리인 「[실험 과정]」「<보 기>」. 「(나) → (다)는」「(다) 에 알맞은」처럼 화살표·조사가 뒤따르면 꺾인
# 줄이다(항목 글은 내용으로 시작한다).
# 교정사 따름: 시험지 PDF 줄바꿈은 인쇄 폭 꺾임과 문단 경계가 갈리지 않아, 교정사 점자가 문단을 나눈 이 꼴(〈보기〉 항목·실험 단계·
# 범례·머리 줄)과 물음 문장(_ask_split) 앞에서만 문단을 나눈다
EXAM_START = re.compile(SPACED_START.pattern + r"|^(?:[ㄱ-ㅎ]\.\s|\([가-하]\)\s(?![→에을를은는이가와과의도로])|[◦○∘∙⊙⊗]"
                                               r"|\[[^\[\]]{1,15}\]$|<[^<>]{1,10}>$)")
_MARK = re.compile(r"\((그림|표|글상자)(\d*)\)")
_CLASS = {"그림": "그림", "표": "표", "글상자": "글상자(텍스트)"}
_CHOICE_FIG = re.compile(r"[①-⑤]")   # 선택지 그림의 그림 글 (pdffirst fig_choices)
_TEX_SPAN = re.compile(r"(\\\(.*?\\\)|\\\[.*?\\\])")   # 수식 구간 — 칸 경계 「|」를 찾지 않는 자리
# 문장 끝 「…다.」, 발문 물음 문장 머리 「이에 대한·이에 대해」 (_ask_split)
_SENT_END = re.compile(r"다\.[)\]’”]*(?=\s)")
_ASK_HEAD = "이에 대"
_STEM_NO = re.compile(r"\d{1,2}\.\s")   # 발문 번호
# 구획 첫 쪽 머리 표지 줄 (예 3-55: 시험 이름·교시·영역 차례) — 꼴마다 앞 꼴부터 찾고, 없을 때만 다음 꼴. 성명·수험 번호·선택 칸,
# 쪽 배지 숫자는 싣지 않는다. 교시는 줄 안 어디든(쪽 배지 숫자가 같은 줄에 붙는다), 시험 이름·영역은 줄 전체가 그 꼴일 때.
# 영역 이름이 글자층에 없는 쪽(평가원 수학 선택과목 「(확률과 통계)」)은 괄호 과목 줄만 — 「(홀수형)」 같은 문제지 유형은 아니다.
# 교정사 따름: 표지는 시험 이름·교시·영역 세 줄만 두고 첫 구획 시험 이름의 「문제지」는 뺀다 — 지침은 「과목명, 시험 교시 등」
# (3장 3절 2. 1) (2))이라 고를 줄을 정하지 않는다. 뒤 구획 시험 이름은 「문제지」를 둔다(수학 문제지 제작 BRF 꼴, _cover later)
_COVER = (("시험 이름", (re.compile(r"^(.*\d{4}\s*학년도.*?)\s*(?:문\s*제\s*지)?$"),)), ("교시", (re.compile(r"제?\s*\d\s*교\s*시"),)),
          ("영역", (re.compile(r"^.*영\s*역(?:\s*[(（][^()（）]+[)）])?$"), re.compile(r"^\s*[(（][^()（）]+(?<!형)[)）]\s*$"))))


def _cover(pdf, page, top, notes, later=False):
    """PDF 쪽 page(1부터)에서 첫 문항 위(top) 글 줄 가운데 표지 줄 → [시험 이름, 교시, 영역] (있는 것만, 원문 글 그대로).
    꼴마다 가장 큰 글자 줄 — 영역은 머리 띠의 작은 영역 이름이 아니라 큰 제목 줄이다. 시험 이름 줄 안에 교시가 있으면 교시 줄을
    따로 싣지 않는다. 여는 괄호가 닫히지 않은 줄은 같은 높이에서 바로 옆에 이어 찍힌 다음 줄과 잇는다(「과학탐구 영역(물리학」
    「)」). 찾지 못한 줄은 notes 에 센다.
    later: 뒤 구획 표지 — 시험 이름 줄의 「문제지」를 둔다. 엔진은 교시·문제지·수험 번호가 든 줄을 시험 표지 줄로 읽어
    (questions.EXAM_HEAD) 확인 사항 덩어리를 알아보면 그 줄 앞으로 옮기므로(kinds.exam_notice), 표지 첫 줄이 그 꼴이어야
    표지가 갈라지지 않는다."""
    from ..pdffirst_api import pdfpage
    with pdfpage.open(str(pdf)) as doc:
        lines = []
        for b in pdfpage.text(doc[page - 1], "dict")["blocks"]:
            for ln in b.get("lines", []):
                if not ln["spans"]:
                    continue
                t, bb, size = "".join(sp["text"] for sp in ln["spans"]).strip(), ln["bbox"], max(sp["size"] for sp in ln["spans"])
                if lines and _opens(lines[-1][0]) and _beside(lines[-1][1], bb):
                    pt, pb, ps = lines.pop()
                    t, bb, size = pt + t, [min(pb[0], bb[0]), min(pb[1], bb[1]), max(pb[2], bb[2]), max(pb[3], bb[3])], max(ps, size)
                lines.append((t, bb, size))
    out, name = [], ""
    for key, pats in _COVER:
        if key == "교시" and pats[0].search(name):   # 시험 이름 줄에 든 교시
            continue
        for p in pats:
            hits = [(size, t, m) for t, bb, size in lines if t and bb[3] <= top for m in [p.search(t)] if m]
            if hits:
                break
        if hits:
            _, t, m = max(hits, key=lambda h: h[0])
            out.append((m.group(1) if p.groups and not later else m.group()).strip())
            name = t if key == "시험 이름" else name
        else:
            tally(notes, f"표지 줄 없음({key}) → 뺌")
    return out


def _beside(a, b):
    """사각형 b 가 a 와 같은 높이에서 바로 옆에 있다 — a 끝과 b 첫머리의 틈이나 겹침이 a 글자 높이를 넘지 않는다.
    지침 밖 판단: 글자 상자는 글꼴마다 옆으로 넘치기도 해 겹침도 틈과 같은 폭까지 받는다. 한계: 같은 높이에 글자 높이 안으로
    붙어 찍힌 다른 글도 잇는다(여는 괄호가 닫히지 않은 줄 뒤에서만 보므로 드물다)."""
    return b[1] < a[3] and a[1] < b[3] and abs(b[0] - a[2]) <= a[3] - a[1]


def _opens(t):
    """여는 괄호가 닫는 괄호보다 많은 줄."""
    return sum(map(t.count, "(（")) > sum(map(t.count, ")）"))


def _grid(t):
    """칸 꼴 표 글 — 마크다운 「| a | b |」 또는 HTML <table>."""
    return t.lstrip().startswith(("|", "<table"))


def _row(ln):
    """마크다운 표 줄 → 칸 글. 칸 경계 「|」는 수식 구간 밖에서만 본다 — 칸 안 \\( |x-1| \\) 은 한 칸이다."""
    cells, cur = [], ""
    for i, part in enumerate(_TEX_SPAN.split(ln.strip()[1:-1])):
        if i % 2:
            cur += part
            continue
        first, *more = part.split("|")
        cur += first
        for x in more:
            cells.append(cur)
            cur = x
    return [c.strip() for c in cells + [cur]]


def _ask_split(t):
    """문제 글 → 물음 문장 앞에서 나눈 글 [앞, 물음] (나눌 자리가 없으면 [글]). 물음 문장은 마지막 「?」 앞 마지막 문장 끝
    「…다.」 뒤에서 「이에 대」로 시작하는 줄이다. 그 앞 문단이 발문 번호 문단 「N. …」이 아닐 때만 나눈다 — 범례
    「⊗ … 들어가는 방향」·그림 이름 「(나)」에 물음이 붙지 않게. 발문 번호 문단에 이어지는 물음 문장은 잇는다(발문은 한 문단,
    3장 3절 2. 2) (1)).
    교정사 따름: 자료(그림·표·범례) 뒤의 발문 끝 물음 문장을 새 문단으로 둔다 — 발문을 한 문단으로 보는 지침과 다르다.
    PDF 줄바꿈으로는 문단 끝을 알 수 없어 물음 문장 머리 꼴로만 나눈다.
    「…다.」 바로 다음 줄에서 시작하는 물음 문장(b == end)은 잇는다 — 교정사는 여기서도 나누지만, 빌드가 그 사이 그림을 글 끝
    표식으로 두어 나누면 엔진 문항 판별이 발문을 놓친다.
    알려진 한계: 그래서 그림 뒤라도 「…다.」 뒤 물음 문장은 발문 번호 문단에 그대로 붙는다"""
    q = max(t.rfind("?"), 0)
    end = max((m.end() for m in _SENT_END.finditer(t, 0, q)), default=None)
    b = t.rfind("\n" + _ASK_HEAD, end or 0, q)
    if b < 0 or b == end or _STEM_NO.match(cell_paragraphs(t[:b], EXAM_START).rsplit("\n", 1)[-1]):
        return [t]
    return [t[:b], t[b + 1:]]


def _choice_fig(it):
    """선택지 그림 — 그림 글이 선택지 번호 「①」뿐이다."""
    return bool(_CHOICE_FIG.fullmatch(it["text_description"].strip()))


def _rect(it):
    """요소 첫 사각형 [x0, y0, x1, y1]."""
    r = it["Type_value"][0]
    return r[0] if isinstance(r[0], (list, tuple)) else r


def _cells(t, picture):
    """표 글(마크다운 「| a | b |」 또는 병합 칸 HTML <table>) → 표 칸 [[{text, rowSpan, colSpan[, blocks]}]] (덮인 칸 없는 꼴).
    칸 글의 (그림N)·(그림) 표식은 picture(번호, 없으면 0) 가 준 그림 칸으로 — 칸 안 그림(pics)이 된다. picture 가 None 이면 뺀다."""
    span = lambda a, k: int((re.search(k + r'="(\d+)"', a) or [0, 1])[1])
    if t.lstrip().startswith("<table"):
        rows = [[(html.unescape(x), span(a, "rowspan"), span(a, "colspan")) for a, x in re.findall(r"<td([^>]*)>(.*?)</td>", r, re.S)]
                for r in re.findall(r"<tr>(.*?)</tr>", t, re.S)]
    else:
        rows = [[(c, 1, 1) for c in _row(ln)] for ln in t.splitlines()
                if ln.strip().startswith("|") and not re.fullmatch(r"\|[\s:|-]*\|", ln.strip())]
    out = []
    for row in rows:
        out.append([])
        for x, rs, cs in row:
            cell = {"text": _MARK.sub("", x).strip(), "rowSpan": rs, "colSpan": cs}
            if _MARK.search(x):
                parts = _MARK.split(x)
                cell["blocks"] = [{"type": "paragraph", "text": p.strip()} for p in parts[::3] if p.strip()] + [
                    b for c, k in zip(parts[1::3], parts[2::3]) if c == "그림" for b in [picture(int(k or 0))] if b]
            out[-1].append(cell)
    return out


def _elements(d, notes):
    """문항(또는 세트 지문) JSON → 항목 [(종류, 내용)]. 읽는 순서(reading_order, 없으면 요소 차례)대로, 글 속 표식 자리에는
    그 요소를 넣는다. 번호 없는 표식은 그 종류에서 아직 쓰지 않은 첫 요소다. 어디에도 불리지 않은 요소는 끝에 둔다."""
    els, seq = {}, []
    for g in d["learning_data_info"]:
        for it in g["class_info_list"]:
            els.setdefault(g["class_name"], []).append(it)
            seq.append((g["class_name"], len(els[g["class_name"]])))
    order = [(m[1], int(m[2])) for m in (re.fullmatch(r"(.+?)(\d+)", i) for i in d["source_data_info"].get("reading_order") or [])]
    used = set()

    def take(cls, k, fits=lambda it: True):
        """종류 cls 의 k 번째 요소(k 가 0 이면 아직 안 쓴 첫 요소 가운데 fits 인 것)를 쓴 것으로 표시하고 돌려준다.
        없거나 이미 썼으면 notes 에 세고 None."""
        if not k:
            k = next((j for j, it in enumerate(els.get(cls, []), 1) if (cls, j) not in used and fits(it)), 0)
        if (cls, k) in used or not 0 < k <= len(els.get(cls, [])):
            tally(notes, "가리킬 요소가 없는 표식 → 뺌" if k else "남은 요소가 없는 표식 → 뺌")
            return None
        used.add((cls, k))
        return els[cls][k - 1]

    def picture(k):   # 표 칸 안 (그림k) — 칸 그림. 번호 없는 (그림)은 선택지 그림(선택지 글 자리)을 가져가지 않는다
        it = take("그림", k, lambda it: not _choice_fig(it))
        return it and {"type": "image", "bbox": _rect(it)}

    def emit(cls, k):
        it = take(cls, k)
        if it is None:
            return []
        t = it["text_description"]
        if cls == "그림":
            if _choice_fig(it):
                tally(notes, "선택지 그림 → 선택지 글의 「[그림 ①]」 자리")
                return []
            return [image_item({"bbox": _rect(it)}, {}, notes)]
        if cls in ("표", "선택지(텍스트)") and _grid(t):
            return [("table", cells_table(_cells(t, picture), {}, notes, packed=True, start=SPACED_START))]
        if cls == "선택지(텍스트)":
            return [("text", (tex(" ".join(t.split("\n"))), _SIZE))]
        if cls == "표":   # 지침 밖 판단: 선 없는 표 글은 줄이 행이라 줄마다 문단으로
            tally(notes, "선 없는 표 → 글")
        out, parts = [], _MARK.split(t)
        for i in range(0, len(parts), 3):
            segs = parts[i].split("\n") if cls == "표" else _ask_split(parts[i]) if cls == "문제(텍스트)" else [parts[i]]
            for seg in segs:
                out += text_pieces(tex(seg), _SIZE, start=EXAM_START)
            if i + 1 < len(parts):
                out += emit(_CLASS[parts[i + 1]], int(parts[i + 2] or 0))
        return [("box", out)] if cls == "글상자(텍스트)" else out

    items = [x for c, k in (order or seq) if (c, k) not in used for x in emit(c, k)]
    rest = [(c, k) for c, k in seq if (c, k) not in used]
    if rest:
        tally(notes, "읽는 순서·표식에 없는 요소 → 문항 끝", len(rest))
    return items + [x for c, k in rest for x in emit(c, k)]


@parse_errors("시험지 PDF")
@plain_result()
def extract(subject, exam_id, work, elective=None):
    """시험지 회분(과탐은 과목) 하나를 빌드(build_exam)해 추출 결과 {meta, items, notes} (parsing 「추출 결과」)로 옮긴다.
    문항은 (쪽, 번호) 차례, 세트 지문은 세트 첫 문항 앞, 확인 사항은 그 과목 마지막 문항 뒤. 표지 줄은 구획(공통·선택과목)마다
    그 과목을 처음 만난 문항 쪽 머리 글에서 한 번 — 첫 구획은 첫 쪽 경계 앞, 뒤 구획은 그 쪽 경계 뒤(_cover later).
    차례에서 앞서 지나간 과목이 다시 나오면 표지를 되풀이하지 않고 notes 에 센다.
    놓을 자리(세트 첫 문항·과목 마지막 문항)를 못 찾은 세트 지문·확인 사항은 notes 에 센다."""
    import json
    from ..pdffirst_api import profiles
    index, errs = build_exam(subject, exam_id, work, elective)
    out = Path(work).resolve() / "out" / subject / exam_id
    pdf = profiles.REGISTRY[subject]().resolve_pdf(exam_id, elective)
    load = lambda name: json.loads((out / name).read_text())
    notes = {}
    if errs:
        tally(notes, "스키마 오류 문항", len(errs))
    qs = sorted(index["questions"], key=lambda q: (q["page"], q["num"]))
    passages, notices = index.get("passages") or [], index.get("notices") or []
    sets = {int(p["set"].split("-")[0]): p["name"] for p in passages}
    last = {q["elective"]: q["name"] for q in qs}
    tail = {last.get(n["elective"], qs[-1]["name"] if qs else None): n for n in notices}
    lost = {"세트 지문": len(passages) - len(sets), "확인 사항": len(notices) - len(tail)}   # 같은 자리를 가리켜 겹친 것
    items, page, part, seen = [], 0, object(), set()
    for q in qs:
        if q["elective"] != part and q["elective"] in seen:
            part = q["elective"]
            tally(notes, "과목 차례 섞임 → 표지 처음 한 번만")
        elif q["elective"] != part:   # 과목 첫 문항 — 그 쪽 첫 문항 위 표지 줄. 뒤 구획 표지는 그 쪽 경계 뒤
            part = q["elective"]
            seen.add(part)
            if page:
                page = turn(items, page, q["page"])
            top = min((_rect(it)[1] for g in load(q["name"] + ".json")["learning_data_info"] for it in g["class_info_list"]),
                      default=0)
            items += [("text", (t, _SIZE), None) for t in _cover(pdf, q["page"], top, notes, later=bool(page))]
        for name in ([sets.pop(q["num"])] if q["num"] in sets else []) + [q["name"]]:
            d = load(name + ".json")
            page = turn(items, page, d["source_data_info"]["page"])
            for f in d.get("extraction_info", {}).get("flags") or []:
                tally(notes, f"문항 플래그 {f.split(':')[0]}")
            items += [x + (None,) for x in _elements(d, notes)]
        n = tail.pop(q["name"], None)
        if n:
            d = load(n["name"])
            page = turn(items, page, n["page"])
            items += [x + (None,) for it in d["learning_data_info"][0]["class_info_list"] if it.get("note")
                      for x in text_pieces(tex(it["text_description"]), _SIZE, start=EXAM_START)]
    turn(items, page, index["pages"])
    lost["세트 지문"] += len(sets)
    lost["확인 사항"] += len(tail)
    for k, n in lost.items():
        if n:
            tally(notes, f"{k} 자리 없음 → 뺌", n)
    return {"meta": {"title": file_title(pdf)}, "items": items, "notes": notes}

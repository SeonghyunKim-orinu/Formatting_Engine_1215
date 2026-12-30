#!/usr/bin/env python3
"""2차 산출 JSON 스키마 — 조립 + 검증. 규격은 SCHEMA.md."""
import re
from datetime import date

# 문서별 허용 클래스 — 문제지에는 정답이 없다(시험 문제지는 답안 미기재)
CLASS_NAMES = {
    "문제지": ("문제(텍스트)", "글상자(텍스트)", "선택지(텍스트)", "그림", "표"),
    "해설지": ("출제의도(텍스트)", "해설(텍스트)", "정답(텍스트)", "그림", "표"),
}
# 문항에 속하지 않는 문서 수준 산출물 → 회분·과목당 파일 1개
ANSWER_TABLE_CLASSES = ("표",)
CELL_NOTES = ("문항번호", "정답")
# 섹션 끝 안내문(`* 확인 사항 …`). 한점도 BRF에 정답표와 같은 ⠿ 테두리 상자로 점역돼 있어 남긴다.
NOTICE_CLASSES = ("안내(텍스트)",)
NOTICE_NOTES = ("머리", "항목")
EXAM_TYPES = ("학력평가", "모의평가", "수능")
DOCS = ("문제지", "해설지")
PROBLEM_TYPES = ("객관식", "단답형")
# 문항 번호 「24.」와 배점 「[N점]」은 따로 요소가 아니라 발문 글이다 — 번호는 첫 줄 앞, 배점은 마지막 줄 뒤(원문처럼 한 칸).
# 값은 source_data_info.question_number·points. 이전 규격의 두 요소 이름은 MERGED
MERGED = ("문항번호", "배점")
NUM_HEAD = re.compile(r'^[ \t]*(\d{1,2})[.．](?!\d)[ \t]*')
POINTS_RE = re.compile(r'\[\s*(\d)\s*점\s*\]')
TAIL_MARKS = re.compile(r'(?:\s*\((?:그림|표|글상자)\d*\))*\s*$')

from ..exam import correct  # noqa: E402
from .. import profiles as PROF          # noqa: E402  교과별 값(electives·num_max)은 프로파일에서


def item(bbox, text="", *, page=None, note=None):
    """class_info_list 원소 1개. page/note는 문항 본문과 출처가 다를 때만 넣는다."""
    rects = bbox if bbox and isinstance(bbox[0], (list, tuple)) else [bbox]
    d = {"Type": "Bounding_Box", "Type_value": [[round(v, 2) for v in r] for r in rects],
         "text_description": text}
    if page:
        d["page"] = page
    if note:
        d["note"] = note
    return d


def with_points(t, pt):
    """발문 글 끝에 배점 글 한 번 — 마지막 줄 뒤 한 칸. 끝에 놓인 그림·표·글상자 자리 표식은 배점 뒤로(원문은 배점 줄 아래).
    글 안 다른 배점 글은 지운다."""
    t = re.sub(r"[ \t]*" + POINTS_RE.pattern, "", t)
    m = TAIL_MARKS.search(t)
    return f"{t[:m.start()].rstrip()} {pt.strip()}".strip() + re.sub(r"^[ \t]+(?=\n)", "", t[m.start():])


def with_number(t, num):
    """발문 글 앞에 문항 번호 글 한 번 — 번호 뒤 한 칸. 이미 번호로 시작하면 그대로."""
    num = num.strip()
    if not num or NUM_HEAD.match(t):
        return t
    return num + " " + t.lstrip(" \t") if t.strip() else num


def _rects(bb):
    return [list(r) for r in (bb if bb and isinstance(bb[0], (list, tuple)) else [bb])]


def points_at(items, marks):
    """배점 글자 사각형(marks)이 테두리 안에 든 첫 발문 항목 차례, 없으면 None. items = [(bbox, text)].
    배점은 인쇄된 자리의 항목 끝 글이다 — 발문 첫 줄 끝에 찍힌 배점이 아래 구간 항목으로 가지 않게."""
    return next((i for i, (bb, _) in enumerate(items) if bb and any(
        r[0] - 2 <= p[0] and r[1] - 2 <= p[1] and p[2] <= r[2] + 2 and p[3] <= r[3] + 2 for p in marks for r in _rects(bb))), None)


def marks_into_stem(rows):
    """번호·배점 요소가 따로 있는 행 목록(이전 규격)을 지금 규격으로 — 번호 글은 첫 발문 항목 앞, 배점 글은 그 사각형이 든
    발문 항목(없으면 마지막 발문 항목) 뒤 한 칸에 붙이고, 그 사각형이 어느 요소 테두리에도 들지 않으면 그 항목 테두리에 더한다.
    발문에 이미 있는 글은 붙이지 않는다. rows = [(class_name, [(bbox, text)])]. 두 요소나 발문이 없으면 두 요소만 뺀다."""
    marks = {c: [(bb, t) for cc, items in rows if cc == c for bb, t in items] for c in MERGED}
    rows = [(c, list(items)) for c, items in rows if c not in MERGED]
    stems = [i for i, (c, items) in enumerate(rows) if c == "문제(텍스트)" and items]
    if not any(marks.values()) or not stems:
        return rows
    owned = [r for _, items in rows for b, _ in items for r in _rects(b)]
    pts = [p for pb, _ in marks["배점"] for p in _rects(pb)]
    home = next(((k, i) for k in stems if (i := points_at(rows[k][1], pts)) is not None), (stems[-1], -1))
    for c, k, i in (("문항번호", stems[0], 0), ("배점", *home)):
        if not marks[c]:
            continue
        bb, t = rows[k][1][i]
        if c == "문항번호":
            t = with_number(t, marks[c][0][1])
        elif not any(POINTS_RE.search(x) for _, x in rows[k][1]):
            t = with_points(t, marks[c][0][1])
        out = [p for pb, _ in marks[c] for p in _rects(pb)
               if not any(r[0] - 2 <= p[0] and r[1] - 2 <= p[1] and p[2] <= r[2] + 2 and p[3] <= r[3] + 2 for r in owned)]
        rows[k][1][i] = (_rects(bb) + out if out else bb, t)
    return rows


def box(class_name, *items):
    """박스 그룹 1개 = learning_data_info 원소. 선택지 5개처럼 여러 항목을 담을 수 있다."""
    return {"class_name": class_name, "class_info_list": list(items)}


def answer_table_json(exam, elective, page, table_bbox, table_text, cells, extraction):
    """정답표 파일. cells = [(bbox, text, note)] — note는 '문항번호' | '정답'."""
    items = [item(table_bbox, table_text)]
    items += [item(b, t, note=n) for b, t, n in cells]
    return {
        "raw_data_info": {**exam, "extracted_date": date.today().isoformat(), "ocr": None},
        "source_data_info": {"source_data_name": f"{exam['exam_id']}_정답표_{elective}",
                             "elective": elective, "page": page},
        "learning_data_info": [{"class_num": 0, **box("표", *items)}],
        "extraction_info": extraction,
    }


def notice_json(exam, elective, page, block_bbox, logical, extraction):
    """섹션 끝 안내문 파일. logical = [(bbox, text, note)] — note는 '머리' | '항목'. raw_data_info.ocr 는 늘 None."""
    items = [item(block_bbox, '\n'.join(t for _, t, _ in logical))]
    items += [item(b, t, note=nt) for b, t, nt in logical]
    return {
        "raw_data_info": {**exam, "extracted_date": date.today().isoformat(), "ocr": None},
        "source_data_info": {"source_data_name": f"{exam['exam_id']}_확인사항_{elective}",
                             "elective": elective, "page": page},
        "learning_data_info": [{"class_num": 0, **box("안내(텍스트)", *items)}],
        "extraction_info": extraction,
    }


def question_json(exam, question, boxes, extraction):
    """exam=회분 메타(dict), question=문항 메타(dict), boxes=box() 리스트. raw_data_info.ocr 는 늘 None."""
    if PROF.flag("rbmt_math"):
        st = {'label': 0, 'blank': {}}
        for b in boxes:
            for it in b["class_info_list"]:
                it["text_description"] = correct.rbmt_math(it["text_description"], st)
    raw = {**exam, "extracted_date": date.today().isoformat(), "ocr": None}
    qnum = question["question_number"]
    src = {"source_data_name": f"{exam['exam_id']}_q{qnum:02d}_{question['elective']}",
           **question}
    return {
        "raw_data_info": raw,
        "source_data_info": src,
        "learning_data_info": [{"class_num": qnum, **b} for b in boxes],
        "extraction_info": extraction,
    }


def _check_raw(raw, errs):
    for k in ("exam_id", "exam_name", "exam_type", "issuer", "target_grade",
              "subject", "doc", "pdf", "extracted_date"):
        if k not in raw:
            errs.append(f"raw_data_info.{k} 없음")
    if raw.get("exam_type") not in EXAM_TYPES:
        errs.append(f"exam_type={raw.get('exam_type')!r}")
    if raw.get("doc") not in DOCS:
        errs.append(f"doc={raw.get('doc')!r}")


def _check_source(raw, src, kind, errs):
    """출처 칸 점검 → 문항 번호(정답표·확인사항은 0)."""
    if src.get("elective") not in PROF.ACTIVE.electives:
        errs.append(f"elective={src.get('elective')!r}")
    if not isinstance(src.get("page"), int) or src["page"] < 1:
        errs.append(f"page={src.get('page')!r} (1-based)")
    if kind == "정답표":
        qnum = 0
        expect = f"{raw.get('exam_id')}_정답표_{src.get('elective')}"
        if raw.get("doc") != "해설지":
            errs.append("정답표는 해설지 산출물이어야 함")
    elif kind == "확인사항":
        qnum = 0
        expect = f"{raw.get('exam_id')}_확인사항_{src.get('elective')}"
        if raw.get("doc") != "문제지":
            errs.append("확인사항은 문제지 산출물이어야 함")
    else:
        if src.get("types_of_problems") not in PROBLEM_TYPES:
            errs.append(f"types_of_problems={src.get('types_of_problems')!r}")
        qnum = src.get("question_number")
        if not isinstance(qnum, int) or not 1 <= qnum <= PROF.ACTIVE.num_max:
            errs.append(f"question_number={qnum!r}")
        expect = (f"{raw.get('exam_id')}_q{qnum:02d}_{src.get('elective')}"
                  if isinstance(qnum, int) else None)
    if expect and src.get("source_data_name") != expect:
        errs.append(f"source_data_name={src.get('source_data_name')!r} != {expect!r}")
    return qnum


def _check_item(i, cname, it, kind, page_size, errs):
    t = it.get("text_description") or ""
    if cname == "문제(텍스트)" and POINTS_RE.search(t) \
            and not re.search(r"[가-힣A-Za-z0-9]", POINTS_RE.sub("", NUM_HEAD.sub("", t))):
        errs.append(f"[{i}] 발문 항목에 배점 글만 있음: {t!r}")      # 배점은 인쇄된 본문 항목 끝 글이다
    if it.get("note") and kind == "정답표" and it["note"] not in CELL_NOTES:
        errs.append(f"[{i}] note={it['note']!r} (정답표 셀은 {CELL_NOTES})")
    if it.get("note") and kind == "확인사항" and it["note"] not in NOTICE_NOTES:
        errs.append(f"[{i}] note={it['note']!r} (안내문 줄은 {NOTICE_NOTES})")
    bbox = (it.get("Type_value") or [[]])[0]
    if len(bbox) != 4:
        errs.append(f"[{i}] Type_value={it.get('Type_value')!r}")
        return
    x1, y1, x2, y2 = bbox
    w, h = page_size if page_size else (None, None)
    if not (0 <= x1 < x2 and 0 <= y1 < y2):
        errs.append(f"[{i}] 박스 좌표 역순/음수: {bbox}")
    elif w and not (x2 <= w and y2 <= h):
        errs.append(f"[{i}] 박스가 페이지({w}x{h}) 밖: {bbox}")


def validate(d, page_size=None):
    """어긋난 곳을 문자열 리스트로 반환. 빈 리스트 = 통과.

    page_size=(w,h)를 주면 박스가 페이지 안에 있는지도 본다 (산출 JSON에는 판형을 담지 않으므로
    파서가 PDF page.rect를 넘겨준다).
    """
    errs = []
    raw, src = d.get("raw_data_info", {}), d.get("source_data_info", {})
    doc = raw.get("doc")
    name = str(src.get("source_data_name"))
    kind = "정답표" if "정답표" in name else "확인사항" if "확인사항" in name else "문항"
    _check_raw(raw, errs)
    qnum = _check_source(raw, src, kind, errs)

    ldi = d.get("learning_data_info")
    if not ldi:
        errs.append("learning_data_info 비어 있음")
    allowed = {"정답표": ANSWER_TABLE_CLASSES, "확인사항": NOTICE_CLASSES}.get(kind) or CLASS_NAMES.get(doc, ())
    for i, g in enumerate(ldi or []):
        if g.get("class_name") not in allowed:
            errs.append(f"[{i}] class_name={g.get('class_name')!r} — {doc}에 허용되지 않음")
        if g.get("class_num") != qnum:
            errs.append(f"[{i}] class_num={g.get('class_num')!r} != {qnum!r}")
        cil = g.get("class_info_list") or []
        if not cil:
            errs.append(f"[{i}] class_info_list 비어 있음")
        if g.get("class_name") == "선택지(텍스트)" and len(cil) != 1:
            errs.append(f"[{i}] 선택지 항목 {len(cil)}개 (①~⑤를 한 박스로 합쳐 1개여야 함)")
        for it in cil:
            _check_item(i, g.get("class_name"), it, kind, page_size, errs)
    return errs

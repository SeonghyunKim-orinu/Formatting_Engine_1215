#!/usr/bin/env python3
"""문제지 문서 → 문항별 JSON + 확인사항 파일 + index. 교과는 프로파일이 정한다.
엔진에서는 formats.pdf_exam.build_exam 으로 부른다. 아래 명령 줄은 원본 저장소 src 기준이다.

    cd src && python3 -m exam.build --profile science --exam 202609 --elective 물리학1
    cd src && python3 -m exam.build --profile math --exam 202403 --qnums 1-5
    cd src && python3 -m exam.build --profile science --all --electives 물리학1,물리학2
    cd src && python3 -m exam.build --profile science --pdf 2025_06모평_과탐_05_물리학2_문제.pdf
    cd src && python3 -m exam.build --profile math --pdf 시험지.pdf --exam 202406

--pdf 는 PDF 파일을 바로 받는다. 시험 id·과목은 파일 이름에서 읽고, 이름 규약에 맞지 않으면 --exam·--elective 로 준다.

요소 뼈대(PDF 상자·영역)에 PDF 글자층 글을 짓는다. 글을 못 지은 글 요소는 *_text_missing 플래그로 남는다.
실패한 문항은 index의 flags로 남고 다른 문항을 막지 않는다.
"""
import argparse
import collections
import json
import re
import sys
import time
from pathlib import Path

from .. import pdfpage
from ..pdfpage import Rect

from ..exam import correct
from ..exam import pdftext
from ..textlayer.eq_decode import units_out
from ..exam import elements as E
from ..exam import layout as L
from .. import profiles as PROF
from ..exam import schema as S

HEAD_MARK = re.compile(r'^[*※]')
CROP_DPI = 300


def _crop(page, rect, out_path):
    """문항 영역 그림(PNG, 검수용) — 쪽 밖으로 나간 영역은 쪽 안으로 줄인다."""
    clip = Rect(max(rect[0], 0), max(rect[1], 0), min(rect[2], page.rect[2]), min(rect[3], page.rect[3]))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    pdfpage.pixmap(page, clip=clip, dpi=CROP_DPI).save(out_path)


def _plain(page, reg, bounds, col):
    return ' '.join(t for ci, x, y, t, bb in L.rows(page, bounds)
                    if ci == col and reg[1] - 1 <= y <= reg[3] + 1)


def _default_points(info):
    """[N점] 무표기 문항에 프로파일 기본 배점 적용. 무표기가 정상인 교과에서는
    no_points_box가 결함이 아니므로 플래그를 걷어낸다."""
    dp = PROF.ACTIVE.default_points
    if dp and info["points"] is None:
        info["points"] = dp
        info["flags"] = [f for f in info["flags"] if f != "no_points_box"]
    return info


def _clean(rows, elective):
    """머리글·잡문자를 지우고 선택지 번호 뒤 한 칸."""
    return [(cls, [(bb, (lambda t: correct.choice_spacing(t) if cls == "선택지(텍스트)" else t)(
        correct.strip_noise(t, elective or ""))) for bb, t in items]) for cls, items in rows]


def _tidy(page, rows, flags, elective):
    """요소 글을 PDF 글자층으로 짓고 머리글·잡문자를 정리한다. 조립 못 해 글자만 옮긴 수식이 있으면 flags 에 남긴다."""
    st = collections.Counter()
    rows = _clean(pdftext.pdf_first_rows(page, rows, stats=st), elective)
    if st["수식 글자 그대로"]:
        flags.append("eq_unassembled")
    return rows


def _finish(d):
    """단위를 수식 밖으로(교정사 관례) — 점역 엔진 수식 꼴 교과(rbmt_math)만, 그 정리 뒤."""
    for g in d["learning_data_info"] if PROF.flag("rbmt_math") else ():
        for it in g["class_info_list"]:
            it["text_description"] = units_out(it["text_description"])
    return d


def _ext(flags, crop):
    return {"hangul_match_rate": None, "katex_ok": None, "verified_by": "auto", "flags": flags, "corrections": [],
            "crop_rect": [round(v, 2) for v in crop], "crop_dpi": CROP_DPI}


def _write(path, d):
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def _protected(prev, r):
    """사람이 검수·수정한 파일(claude_fixed)이면 그 index 항목, 아니면 None — 재빌드로 덮지 않고 index 에는 싣는다."""
    if not prev.exists():
        return None
    try:
        pd = json.loads(prev.read_text())
        if "claude_fixed" not in pd["extraction_info"]["flags"]:
            return None
        return {"name": prev.stem, "num": r["num"], "elective": r["elective"],
                "page": pd["source_data_info"]["page"],
                "points": pd["source_data_info"]["points"],
                "type": pd["source_data_info"]["types_of_problems"],
                "classes": [g["class_name"] for g in pd["learning_data_info"]], "flags": pd["extraction_info"]["flags"],
                "corrections": len(pd["extraction_info"].get("corrections", [])),
                "hangul": pd["extraction_info"]["hangul_match_rate"],
                "schema_errors": []}
    except Exception:
        return None


def _question(doc, regs, i, meta, exam_id, outdir, cropdir, elective):
    """문항 하나 → (index 항목, 스키마 오류, 문항 dict). 문항 JSON·검수 그림을 쓴다."""
    r = regs[i]
    page = doc[r["page"] - 1]
    name = f"{exam_id}_q{r['num']:02d}_{r['elective']}"
    crop = L.crop_rect(doc, regs, i)
    _crop(page, crop, cropdir / f"{name}.png")
    plain = _plain(page, r["region"], r["_bounds"], r["col"])
    rows, info = E.skeleton_rows(E.element_skeleton(page, r["region"], pdf_plain=plain, qnum=r["num"]))
    info = _default_points(info)
    # 대화형 문항: 말풍선 발언은 그림 화소에만 있어 추출이 안 된다 — 눈검수 명단에 올린다. 점역 방식이 정해지기 전까지는 표시만 한다.
    if PROF.flag("postpass_always") and re.search(
            r'대화하는|학생\s*[A-Z가-힣]\s*,\s*[A-Z가-힣]|말풍선|의견을\s*제시', plain):
        info["flags"] = info["flags"] + ["dialogue_in_figure"]
    if r.get("set_passage"):
        info["flags"] = info["flags"] + [f"set_passage:{r['set_passage']}"]

    if PROF.flag("stem_unit"):
        E.link_markers(rows)                 # 최종 텍스트의 표식에 요소 번호 부여
    info["flags"] = list(info["flags"])
    rows = _tidy(page, rows, info["flags"], elective)
    info["flags"] = info["flags"] + E.text_missing_flags(rows)
    boxes = [S.box(cls, *[S.item(bb, t) for bb, t in items]) for cls, items in rows]
    question = {"question_number": r["num"], "elective": r["elective"],
                "points": info["points"] or 0,
                "types_of_problems": info["types_of_problems"],
                "page": r["page"], "column": r["col"] + 1}
    if r.get("set_passage"):              # 세트문항: 공통 지문 파일을 가리킨다
        sa, sb = r["set_passage"].split("-")
        question["set_passage"] = f"{exam_id}_set{int(sa):02d}-{int(sb):02d}_{r['elective']}"
    if PROF.flag("stem_unit"):
        question["reading_order"] = E.reading_order(rows)
    d = _finish(S.question_json(meta, question, boxes, _ext(info["flags"], crop)))

    errs = S.validate(d, page_size=tuple(page.rect[2:]))
    _write(outdir / f"{name}.json", d)
    print(f"  q{r['num']:2d} {r['elective']:6s} {question['types_of_problems']} "
          f"{question['points']}점 요소 {len(rows)}개 교정 0 "
          f"{'flags=' + str(info['flags']) if info['flags'] else ''}"
          f"{' ★' + str(errs) if errs else ''}", flush=True)
    entry = {"name": name, "num": r["num"], "elective": r["elective"], "page": r["page"],
             "points": question["points"], "type": question["types_of_problems"],
             "classes": [c for c, _ in rows], "flags": info["flags"],
             "corrections": 0, "hangul": None, "schema_errors": errs}
    return entry, errs, question


def _passage(doc, r, meta, pname, outdir, cropdir, elective):
    """세트문항 공통 지문 → 별도 파일 (문항 JSON과 같은 구조, 문항 메타 대신 세트 메타). index 항목을 돌려준다."""
    page = doc[r["page"] - 1]
    preg = r["passage_region"]
    # 아래로는 여유를 주지 않는다 — 지문 바로 아래가 세트 첫 문항 첫 줄이다
    pcrop = (preg[0] - 6, preg[1] - 6, preg[2] + 6, preg[3])
    _crop(page, pcrop, cropdir / f"{pname}.png")
    pplain = _plain(page, preg, r["_bounds"], r["col"])
    prows, pinfo = E.skeleton_rows(E.element_skeleton(page, preg, pdf_plain=pplain))
    pflags = [f for f in pinfo["flags"] if f not in
              ("no_number_box", "no_points_box", "choice_box_missing", "choice_text_missing")]
    if PROF.flag("stem_unit"):
        E.link_markers(prows)
    prows = _tidy(page, prows, pflags, elective)          # 문항과 같은 글 정리 (PDF 맞대기·머리글) — 수식 정리는 question_json
    pflags += E.text_missing_flags(prows)
    pd_ = _finish(S.question_json(meta, {"question_number": r["num"], "elective": r["elective"],
                                         "points": 0, "types_of_problems": "세트지문",
                                         "page": r["page"], "column": r["col"] + 1},
                                  [S.box(c, *[S.item(bb, t) for bb, t in its]) for c, its in prows],
                                  _ext(pflags, pcrop)))
    sa, sb = r["set_passage"].split("-")
    pd_["source_data_info"] = {"source_data_name": pname, "set_passage": r["set_passage"],
                               "questions": list(range(int(sa), int(sb) + 1)),
                               "elective": r["elective"], "page": r["page"],
                               "column": r["col"] + 1}
    if PROF.flag("stem_unit"):
        pd_["source_data_info"]["reading_order"] = E.reading_order(prows)
    _write(outdir / f"{pname}.json", pd_)
    print(f"  세트지문 {r['set_passage']} 요소 {len(prows)}개 → {pname}.json", flush=True)
    return {"name": pname, "set": r["set_passage"], "classes": [c for c, _ in prows], "flags": pflags}


def _logical_rows(rows):
    """확인사항 줄 → 논리 줄 [bbox, 글, 머리|항목] — 머리표(*·※)·◦·○ 로 시작하는 줄이 새 줄, 나머지는 앞 줄에 잇는다."""
    logical = []
    for t, bb in rows:
        new = HEAD_MARK.match(t) or t.startswith(('◦', '○'))
        if new or not logical:
            logical.append([list(bb), t, "머리" if HEAD_MARK.match(t) else "항목"])
        else:
            g = logical[-1]
            g[0] = [min(g[0][0], bb[0]), min(g[0][1], bb[1]),
                    max(g[0][2], bb[2]), max(g[0][3], bb[3])]
            g[1] += ' ' + t
    return logical


def _notice(doc, nz, meta, exam_id, outdir):
    """확인사항 하나 → (index 항목, 스키마 오류). 파일을 쓴다."""
    logical = _logical_rows(nz["rows"])
    flags = ["notice_next_mismatch"] if nz["next_mismatch"] else []
    d = S.notice_json(meta, nz["elective"], nz["page"], nz["bbox"],
                      [(tuple(b), t, nt) for b, t, nt in logical],
                      {"hangul_match_rate": 1.0, "katex_ok": True,
                       "verified_by": "auto", "flags": flags})
    errs = S.validate(d, page_size=tuple(doc[nz["page"] - 1].rect[2:]))
    fn = f"{exam_id}_확인사항_{nz['elective']}.json"
    _write(outdir / fn, d)
    print(f"  확인사항 {nz['elective']:6s} {len(logical)}줄 "
          f"{'★불일치 ' + str(nz['next_declared']) + '≠' + str(nz['next_actual']) if nz['next_mismatch'] else ''}")
    return {"name": fn, "elective": nz["elective"], "page": nz["page"],
            "lines": len(logical), "flags": flags,
            "next_declared": nz["next_declared"],
            "next_actual": nz["next_actual"]}, errs


def build(exam_id, elective=None, qnums=None, pdf=None, out=None, crops=None):
    """문서 1개(수학: 회분 전체, 과탐: 회분×과목) 추출 → (index, 스키마 오류 목록). elective는 단일 과목 문서용.
    pdf: 바로 받은 PDF 경로 — 없으면 프로파일이 시험 id 로 찾는다. 시험 id 는 메타 정보와 출력 이름에 쓴다.
    out·crops: 문항 JSON·검수 그림을 둘 뿌리 폴더 — 없으면 프로파일 기본 자리. 그 아래 <시험 id>/ 에 쓴다.
    요소 뼈대는 PDF 상자·영역, 글은 PDF 글자층(pdftext.pdf_first_rows)."""
    P = PROF.ACTIVE
    pdf = Path(pdf or P.resolve_pdf(exam_id, elective, "문제지"))
    meta = P.meta(exam_id, elective, "문제지", pdf=str(pdf))
    doc = pdfpage.open(pdf)
    regs = L.assign(doc, L.regions(doc, "문제지"), elective)
    outdir = Path(out or P.out_dir()) / exam_id
    cropdir = Path(crops or P.crops_dir()) / exam_id
    outdir.mkdir(parents=True, exist_ok=True)

    index = {"exam_id": exam_id, "elective": elective, "pdf": meta["pdf"],
             "pages": doc.page_count,
             "columns": [round(x, 1) for x in regs[0]["_bounds"]] if regs else [],
             "questions": [], "notices": [], "built_at": time.strftime("%Y-%m-%d %H:%M")}
    errs_all = []

    for i, r in enumerate(regs):
        if qnums and r["num"] not in qnums:
            continue
        # 사람이 검수·수정한 파일은 재빌드로 덮지 않는다 — 갱신하려면 파일의 claude_fixed 플래그를 지우고 실행
        kept = _protected(outdir / f"{exam_id}_q{r['num']:02d}_{r['elective']}.json", r)
        if kept:
            index["questions"].append(kept)
            print(f"  q{r['num']:2d} {r['elective']:6s} claude_fixed 보호 — 건너뜀")
            continue
        entry, errs, question = _question(doc, regs, i, meta, exam_id, outdir, cropdir, elective)
        if errs:
            errs_all.append((entry["name"], errs))
        index["questions"].append(entry)
        if r.get("passage_region"):
            index.setdefault("passages", []).append(_passage(doc, r, meta, question["set_passage"], outdir, cropdir, elective))

    for nz in L.notices(doc, elective):
        entry, errs = _notice(doc, nz, meta, exam_id, outdir)
        if errs:
            errs_all.append((f"확인사항_{nz['elective']}", errs))
        index["notices"].append(entry)

    # 부분 실행(--qnums)이 전체 index를 덮어쓰지 않게 기존 항목과 병합한다.
    idx_path = outdir / (f"index_{elective}.json" if elective else "index.json")
    if qnums and idx_path.exists():
        old = json.loads(idx_path.read_text())
        keep = [q for q in old.get("questions", []) if q["num"] not in qnums]
        index["questions"] = sorted(keep + index["questions"],
                                    key=lambda q: (q["page"], q["num"]))
    # 배점 합 검증 (프로파일이 정한 교과만, 전체 빌드일 때만 의미 있음)
    if P.points_total and not qnums:
        total = sum(q["points"] for q in index["questions"])
        index["points_total_ok"] = (total == P.points_total)
        if total != P.points_total:
            errs_all.append((f"{exam_id}_{elective}", [f"배점 합 {total} != {P.points_total}"]))
    _write(idx_path, index)
    nq = len(index["questions"])
    nf = sum(1 for q in index["questions"] if q["flags"])
    print(f"\n{exam_id}{' ' + elective if elective else ''}: 문항 {nq}개 · "
          f"안내문 {len(index['notices'])}개 · 플래그 {nf}개 · "
          f"스키마 오류 {len(errs_all)}건 → {outdir}")
    return index, errs_all


def _parse_qnums(spec):
    if not spec:
        return None
    out = set()
    for part in spec.split(','):
        if '-' in part:
            a, b = part.split('-')
            out |= set(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True, choices=sorted(PROF.REGISTRY))
    ap.add_argument("--exam", default=None, help="exam_id (예: 202609, 2023_수능)")
    ap.add_argument("--elective", default=None, help="단일 과목 문서 교과의 과목명")
    ap.add_argument("--all", action="store_true", help="프로파일 대상 전체")
    ap.add_argument("--electives", default=None, help="--all에서 과목 필터 (쉼표 구분)")
    ap.add_argument("--qnums", default=None, help="예: 1-5,22")
    ap.add_argument("--pdf", default=None, help="PDF 파일을 바로 받는다 (시험 id·과목은 파일 이름 또는 --exam·--elective)")
    a = ap.parse_args()
    P = PROF.use(a.profile)

    if a.pdf:
        if a.all:
            ap.error("--pdf 와 --all 은 함께 쓰지 않는다")
        eid, el = P.identify(a.pdf)
        exam, elective = a.exam or eid, a.elective or el
        if not exam:
            ap.error("파일 이름에서 시험 id 를 못 읽었다 — --exam 이 필요하다 (예: 202609, 2023_수능)")
        if not P.label_electives and not elective:   # 과목마다 문서가 따로인 교과
            ap.error(f"파일 이름에서 과목을 못 읽었다 — --elective 가 필요하다 ({', '.join(P.electives)})")
        if elective and elective not in P.electives:
            ap.error(f"모르는 과목 {elective!r} — {', '.join(P.electives)}")
        build(exam, elective, _parse_qnums(a.qnums), pdf=a.pdf)
        sys.exit(0)

    if a.all:
        subj = tuple(a.electives.split(",")) if a.electives else None
        targets = P.targets(subjects=subj) if subj else P.targets()
        done = 0
        for eid, el in targets:
            print(f"\n===== [{done + 1}/{len(targets)}] {eid} {el or ''} =====", flush=True)
            build(eid, el)
            done += 1
        print(f"\n완료: 문서 {done}개")
    else:
        if not a.exam:
            ap.error("--exam 또는 --all이 필요하다")
        build(a.exam, a.elective, _parse_qnums(a.qnums))

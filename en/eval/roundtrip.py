"""왕복 검증(RT): 서식 결과를 쪽 틀까지 걷어내 되찾은 블록이 엔진에 넣은 블록과 같은지 (12-21 사용자 결정).

실행: python eval/roundtrip.py [무작위 원고 수, 기본 300]   →  out/roundtrip_대조.md

① 점자: 블록 점자(B1, run(trace=True)의 단위와 서명 줄) ↔ 걷어낸 점자(B2, review.unformat.unformat_pages).
   기준 차이 0. 줄 끝 ⠤는 종이만으로 나눈 꼴인지 하이픈인지 모르므로 원문과 견주어 같아지면 「⠤ 모호」로 따로 셈.
② 구조: 블록 종류·순서·원본 쪽 경계. 종이로 가를 수 없는 종류 짝(review.roundtrip.SAME_LOOK)은 「모양 같음」으로 따로 셈.
③ 글: 원문(T0) ↔ 역번역(T1, 로컬 ueb_braille grade 2 — 이식 때 /grade2/backtranslate). 번역기 몫이라 지표만.
   두 번째 역번역기 liblouis(tools/louis_back.py, .env LIBLOUIS_PATH)로 ueb 역번역기 착오를 가름.
   합격선(12-21 사용자 결정): ①② 서식 엔진 몫은 차이 0, ③ 번역기 몫은 수치 없이 다른 낱말 목록과 원인.
   ①이 같으면 T2(걷어낸 점자의 역번역) = T1이므로 따로 내지 않음.

문서: 시험 원고(로컬 엔진), 동화책(정렬 CSV 사전), 골든 25개(정답 사전 — 글이 열쇠라 ③ 없음),
무작위 원고(tools/fuzz_layout.py의 생성기·가짜 번역기 — ③ 없음). 결과는 out/ 보고서(시험·주간 지표와 섞지 않음).
"""
import difflib
import json
import random
import re
import sys
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from datetime import date
from pathlib import Path

from en_braille_formats import pipeline as api
from en_braille_formats.review import roundtrip as rt
from en_braille_formats.review import unformat as uf
from en_braille_formats import config
from en_braille_formats.brf import BLANK, to_brf
from en_braille_formats import ir
from en_braille_formats import translate as translators

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))   # louis_back (두 번째 역번역기)
import workspace  # noqa: E402
import fuzz_layout  # noqa: E402  (불러올 때는 원고를 돌리지 않음)
import dashboard_data  # noqa: E402  (동화책 IR·사전을 같은 조건으로)


def expected_pieces(res, doc: ir.Document, tr) -> list[rt.Piece]:
    """엔진에 넣은 블록: 서명 줄(meta.title, 추적에는 줄마다 조각이라 다시 점역) + 추적 단위(블록·각주 단락·목록 항목)."""
    out = []
    if doc.meta.title and any(e.kind == "title" for e in res.trace.elements):
        out.append(rt.Piece("title", translators.normalize(tr.translate([doc.meta.title])[0])))
    # 각주는 그 원본 쪽 끝(다음 쪽 바뀜 표시 앞)에 놓이므로(R16-012~015) 기대 차례도 원본 쪽마다 본문 뒤로
    pages = [k for k, n in enumerate(doc.body) if isinstance(n, ir.Page)]
    seg = lambda node: sum(k <= node for k in pages)          # noqa: E731
    groups: dict[int, tuple[list, list]] = {}
    for u in res.trace.units:
        if u.kind in ("box_note", "cont_note_before", "cont_note_after"):
            continue                    # 엔진이 넣은 전사자 주 — 되찾기(unformat)도 전사자 주는 건너뜀
        body, notes = groups.setdefault(seg(u.node), ([], []))
        (notes if u.kind == "footnote" else body).append(rt.Piece(u.kind, u.braille))
    for k in sorted(groups):
        out += groups[k][0] + groups[k][1]
    return out


def got_pieces(r: uf.Unformatted) -> list[rt.Piece]:
    out = []
    for b in r.blocks:
        if b.kind == "page":
            continue
        if b.kind == "footnote":
            out += [rt.Piece("footnote", p, list(h)) for p, h in zip(b.paras, b.para_hyphens or [[]] * len(b.paras))]
        else:
            out.append(rt.Piece(b.kind, b.braille, list(b.hyphens), b.cont, b.blank_before))
    return out


def _page_label(n, last) -> str | None:
    if n is None:
        return None
    return f"{n}-{last}" if last else str(n)


def expected_pages(doc: ir.Document) -> list[str | None]:
    """IR 쪽 경계 중 본문이 시작된 뒤의 것(그 앞 쪽은 쪽 바뀜 표시 없이 1줄 번호로만 나옴).

    본문 없이(제목만 있어도) 이어지는 번호 있는 원본 쪽은 엔진이 결합 번호 하나로 쓰므로(R01-117·119, 번호 체계가
    같을 때만 R01-115) 기대 경계도 그렇게 합친다.
    """
    marks: list[list] = []                    # [첫 번호, 끝 번호, 번호 없음?, 그 뒤 본문 있음?]
    started = False
    for node in doc.body:
        if isinstance(node, ir.Page):
            prev = marks[-1] if marks else None
            if (prev is not None and not prev[3] and not prev[2] and node.kind != "unnumbered" and node.n
                    and prev[0] and ir.numbering_system(prev[0]) == ir.numbering_system(node.last or node.n) != "mixed"):
                prev[1] = node.last or node.n
                continue
            # 결합 못 한 본문 없는 번호 있는 쪽 뒤의 번호 있는 쪽은 문서 첫머리에서도 쪽 바뀜 표시로 나옴
            # (12-22 /fix-page-loss P1 사용자 결정 ⓐ). 뒤가 번호 없는 쪽이면 그대로(전수 검사 B, Q9)
            shown = started or (prev is not None and bool(prev[0]) and not prev[2]
                                and node.kind != "unnumbered" and bool(node.n))
            marks.append([node.n, node.last, node.kind == "unnumbered", False, shown])
        elif isinstance(node, ir.Break) and node.kind != "termination" and not node.symbol:
            if marks:                         # 기호 없는 문맥 전환은 빈 줄뿐 — 문서 첫머리면 아무것도 놓이지 않지만
                marks[-1][3] = True           # 제목만 있는 쪽으로 보지 않음(엔진 결합은 제목 블록 사이만)
        else:
            started = True
            if marks and not (isinstance(node, ir.Heading)):
                marks[-1][3] = True
    return [_page_label(m[0], m[1]) for m in marks if m[4]]


def got_pages(r: uf.Unformatted) -> list[str | None]:
    return [_page_label(b.page.get("n"), b.page.get("last")) for b in r.blocks if b.kind == "page"]


_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")                   # 유니코드 글자·숫자째로(Đuro를 「uro」로 쪼개지 않음, 12-21)


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("’", "'").replace("‘", "'"))


def classify_diffs(t0: list[str], ueb: list[str], louis: list[str] | None):
    """ueb 역번역의 다른 곳마다 (종류, 원문, 역번역, 문맥, 원인). liblouis가 그 원문 낱말을 모두 되찾으면
    「ueb 역번역기」(점자는 맞음), 아니면 「사람이 가름」(번역기 잘못 또는 점자만으로 모호) — 12-21 사용자 결정."""
    ok = set()
    if louis is not None:
        for b in difflib.SequenceMatcher(a=t0, b=louis, autojunk=False).get_matching_blocks():
            ok.update(range(b.a, b.a + b.size))
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=t0, b=ueb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        cause = "ueb 역번역기" if louis is not None and i2 > i1 and all(k in ok for k in range(i1, i2)) else "사람이 가름"
        out.append((op, t0[i1:i2], ueb[j1:j2], " ".join(t0[max(0, i1 - 2):i2 + 1]), cause))
    return out


def text_metric(res, back, back2=None) -> dict:
    """③ 원문 낱말 수, ueb 역번역·liblouis 역번역과 차례대로 같은 낱말 수, ueb 쪽 다른 낱말 전부와 원인.
    합격선은 수치가 아니라 원인 목록(12-21 사용자 결정)."""
    total = same = same2 = 0
    diffs = []
    for u in res.trace.units:
        if not u.text:
            continue
        t0, t1 = words(u.text), words(back(u.braille))
        t2 = words(back2(u.braille)) if back2 else None
        total += len(t0)
        same += sum(b.size for b in difflib.SequenceMatcher(a=t0, b=t1, autojunk=False).get_matching_blocks())
        if t2 is not None:
            same2 += sum(b.size for b in difflib.SequenceMatcher(a=t0, b=t2, autojunk=False).get_matching_blocks())
        diffs += classify_diffs(t0, t1, t2)
    return {"total": total, "same": same, "same2": same2 if back2 else None, "diffs": diffs}


def run(name: str, data, tr, cfg, *, end_statement=False, back=None, back2=None) -> dict:
    doc = ir.validate(data) if isinstance(data, dict) else data
    res = api.run(data, tr, cfg, end_statement=end_statement, trace=True)
    if res.engine_errors or res.trace is None:
        return {"name": name, "error": "; ".join(res.engine_errors) or "추적 없음"}
    r, _ = uf.unformat_pages(res.pages, cfg)
    rep = rt.compare(expected_pieces(res, doc, tr), got_pieces(r), expected_pages(doc), got_pages(r))
    out = {"name": name, "pages": len(res.pages), "rep": rep, "amb": r.ambiguous, "res": res}
    if back is not None:
        out["text"] = text_metric(res, back, back2)
    return out


def _skip_tables(data: dict) -> dict:
    """표를 예전처럼 건너뛴 IR (rows를 뺌 → TABLE_SKIPPED). 걷어내기(check.unformat)는 표를 모름 — 왕복 검증은 동결(O2),
    표 서식(12-24)은 단위·골든 시험으로 확인한다."""
    body = [{k: v for k, v in n.items() if k not in ("rows", "header_rows")} if n.get("type") == "table" else n
            for n in data["body"]]
    return {**data, "body": body}


def docs(n_fuzz: int, local):
    cfg = config.load()
    if local is not None:
        m = workspace.manuscript_dir()
        docx, pdf = next(m.glob("*.docx"), None), next(m.glob("*.pdf"), None)
        if docx and pdf:
            yield "시험 원고 (CNN, 로컬 엔진)", _skip_tables(api.read(docx, pdf)), local, cfg, True
    book = _book()
    if book:
        yield "동화책 「보이지 않아도 괜찮아」 (정렬 CSV)", book[0], book[1], cfg, True
    for path in sorted((ROOT / "tests" / "golden").glob("*.toml")):
        g = tomllib.loads(path.read_text(encoding="utf-8"))
        if "ir" not in g or '"type": "table"' in g["ir"]:      # 표 골든은 걷어내기 밖 (_skip_tables)
            continue
        tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
        gcfg = config.load(overrides=g.get("config")) if g.get("config") else cfg
        yield f"골든 {path.stem}", json.loads(g["ir"]), tr, gcfg, False
    cfg_rh = config.load(overrides={"page": {"running_head": True}})
    for seed in range(n_fuzz):
        rng = random.Random(seed)
        d = fuzz_layout.doc(rng)
        c = cfg_rh if rng.random() < .5 else cfg
        try:
            ir.validate(d)
        except Exception:
            continue
        yield f"무작위 seed {seed}", d, fuzz_layout.FakeTr(rng.choice(["plain", "space", "messy"])), c, False


def _book():
    """동화책 IR과 사전 번역기 (dashboard_data.book_doc와 같은 조건)."""
    import csv
    if not dashboard_data.BOOK_CSV.exists():
        return None
    m = tomllib.loads(dashboard_data.BOOK_MAP.read_text(encoding="utf-8"))
    with dashboard_data.BOOK_CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    title = rows[m["title"]]
    entries, body = {title["text"]: title["uni_brl"]}, []
    for pg in m["pages"]:
        sent = rows[pg["first"]: pg["last"] + 1]
        text = " ".join(r["text"] for r in sent)
        entries[text] = BLANK.join(translators.normalize(r["uni_brl"]) for r in sent)
        body += [{"type": "page", "n": pg["n"]}, {"type": "para", "style": "indented", "text": text}]
    data = {"meta": {"language": "en", "title": title["text"]}, "body": body}
    return data, translators.DictTranslator(entries)


def _cell(p: rt.Piece | None) -> str:
    return "" if p is None else f"{p.kind} `{to_brf(p.braille)[:40]}`"


def louis_back():
    """두 번째 역번역기(liblouis). 없으면 None — ③ 원인은 모두 「사람이 가름」."""
    import louis_back as lb
    try:
        b = lb.LouisBack()
    except lb.LouisMissing as e:
        print(f"liblouis 없음 — ③ 두 번째 역번역을 건너뜀: {e}")
        return None
    print(f"liblouis {b.version}")
    return b


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    n_fuzz = int(argv[0]) if argv else 300
    try:
        local = translators.LocalUebTranslator()
        conv = local._conv
        back = lambda b: conv.braille_to_text(b, 2)          # noqa: E731
    except translators.TranslatorError as e:
        print(f"로컬 엔진 없음 — 시험 원고와 ③ 글 비교를 건너뜀: {e}")
        local, back = None, None
    back2 = louis_back()
    results = []
    for name, data, tr, cfg, has_text in docs(n_fuzz, local):
        try:
            results.append(run(name, data, tr, cfg, back=back if has_text else None,
                               back2=back2 if has_text else None))
        except Exception as e:                                 # 무작위 원고의 IR 거부 등은 보고서에 남김
            results.append({"name": name, "error": f"{type(e).__name__}: {e}"[:200]})
    write(results, n_fuzz)
    return 0


def write(results: list[dict], n_fuzz: int) -> None:
    ok = [x for x in results if "rep" in x]
    err = [x for x in results if "error" in x]
    tot = lambda f: sum(f(x["rep"]) for x in ok)              # noqa: E731
    head = [f"# 왕복 검증 — 서식 결과를 걷어내 되찾은 블록 ({date.today().isoformat()} 만듦)", "",
            "① 점자: 엔진에 넣은 블록 점자 ↔ 완성된 쪽에서 `review.unformat.unformat_pages`로 걷어 되찾은 점자. "
            "기준 차이 0, 줄 끝 ⠤(나눈 꼴인지 하이픈인지)는 원문과 견주어야 정해지므로 「⠤ 모호」로 따로 셈.",
            "② 구조: 블록 종류와 원본 쪽 경계. 종이로 가를 수 없는 짝(가운데 한 줄 = 문맥 전환·종결선·가운데 제목, "
            "1칸·이월 없음 = 목록 항목·블록 단락 등)은 「모양 같음」으로 따로 셈. 빈 줄 없이 이어진 단락·목록(또는 같은 cell 제목) "
            "블록들의 점자는 같고 경계만 다르면 「경계 모호」(시작 칸·이월 칸이 1·3칸뿐이라 종이로 가를 수 없음).",
            "③ 글: 원문 ↔ 역번역(로컬 ueb_braille grade 2, 두 번째로 liblouis en-ueb-g2) 낱말 일치. 번역기 몫이라 수치 합격선 없이 "
            "다른 낱말을 모두 아래에 냄 — liblouis가 원문을 되찾으면 [ueb 역번역기], 아니면 [사람이 가름](12-21 사용자 결정). "
            "서식 엔진 몫(①②)의 합격선은 차이 0.", "",
            f"문서 {len(results)}개(무작위 {n_fuzz}개 포함) · 비교함 {len(ok)} · 엔진 오류·IR 거부 {len(err)} · "
            f"① 다른 문서 {sum(not x['rep'].braille_ok for x in ok)} · ② 다른 문서 {sum(not x['rep'].structure_ok for x in ok)}", "",
            "| 합계 | 블록 | ① 같음 | ① ⠤ 모호 | ① 이어진 가운데 줄 | ① 경계 모호 | ① 점자 다름 | ① 빠짐 | ① 남음 | ② 종류 같음 | ② 모양 같음 | ② 종류 다름 | 쪽 경계 다른 문서 |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
            f"| {len(ok)}개 문서 | {tot(lambda r: len(r.rows))} | {tot(lambda r: r.count('status', 'same'))} | "
            f"{tot(lambda r: r.count('status', 'hyphen'))} | {tot(lambda r: r.count('status', 'joined'))} | "
            f"{tot(lambda r: r.count('status', 'regrouped'))} | {tot(lambda r: r.count('status', 'braille'))} | "
            f"{tot(lambda r: r.count('status', 'missing'))} | {tot(lambda r: r.count('status', 'extra'))} | "
            f"{tot(lambda r: r.count('kind', 'same'))} | {tot(lambda r: r.count('kind', 'look'))} | "
            f"{tot(lambda r: r.count('kind', 'diff'))} | {sum(not x['rep'].pages_ok for x in ok)} |", ""]
    table = ["| 문서 | 쪽 | 블록 | ① | ② | 쪽 경계 | ⠤ 모호 | 모양 같음 | ③ 낱말 일치 |", "|---|---|---|---|---|---|---|---|---|"]
    body = []
    for x in results:
        if "error" in x:
            table.append(f"| {x['name']} | | | 오류 | | | | | {x['error'][:80]} |")
            continue
        rep = x["rep"]
        text = ""
        if "text" in x:
            m = x["text"]
            t, sm = m["total"], m["same"]
            text = f"{sm}/{t} ({sm / t:.1%})" if t else ""
            if m["same2"] is not None and t:
                text += f" · liblouis {m['same2']}/{t} ({m['same2'] / t:.1%})"
        bad = not (rep.braille_ok and rep.structure_ok)
        name = f"[{x['name']}](#{_anchor(x['name'])})" if bad else x["name"]
        table.append(f"| {name} | {x['pages']} | {len(rep.rows)} | {'같음' if rep.braille_ok else '**다름**'} | "
                     f"{'같음' if rep.structure_ok else '**다름**'} | {'같음' if rep.pages_ok else '**다름**'} | "
                     f"{rep.count('status', 'hyphen') or ''} | {rep.count('kind', 'look') or ''} | {text} |")
        if bad or ("text" in x and x["text"]["diffs"]):
            body += ["", f"## {x['name']}", ""]
            if not rep.pages_ok:
                body.append(f"- 쪽 경계: IR {rep.pages_expected} / 되찾음 {rep.pages_got}")
            for row in rep.rows:
                if row.status in ("same", "hyphen", "joined", "regrouped") and row.kind in ("same", "look"):
                    continue
                got = " + ".join(_cell(g) for g in row.got)
                body.append(f"- {row.status}·{row.kind or '-'}: 엔진 {_cell(row.expected)} / 되찾음 {got}")
            for i, why in x["amb"][:8]:
                body.append(f"- 걷어내기 모호: {i + 1}줄째 — {why}")
            if "text" in x:
                for op, a, b, ctx, cause in x["text"]["diffs"]:
                    body.append(f"- ③ {op} [{cause}]: 원문 `{' '.join(a)}` / ueb 역번역 `{' '.join(b)}` — 문맥 「{ctx}」")
    dest = ROOT / "out" / "roundtrip_대조.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(head + table + body) + "\n", encoding="utf-8")
    print(f"문서 {len(results)}개 → {dest.relative_to(ROOT)}")
    print("\n".join(head[-3:-1]))


def _anchor(name: str) -> str:
    return re.sub(r"[^\w\- 가-힣]", "", name).strip().lower().replace(" ", "-")


if __name__ == "__main__":
    sys.exit(main())

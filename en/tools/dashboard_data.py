"""확인 대시보드 데이터 만들기 (12-18) — 원문 · UEB 점역 · 서식 결과를 한 화면에 나란히 보는 화면의 data.json.

    python tools/dashboard_data.py
    python tools/dashboard_data.py --docx 원고.docx --pdf 인쇄.pdf --text 글.txt
    (dashboard/에서) npm run data -- --text 글.txt

출력: dashboard/public/data.json (커밋하지 않음). 화면은 dashboard/(Vite, 12-21): 골격 index.html,
디자인 src/styles/, 동작 src/js/. `npm run dev`로 띄우면 화면이 data.json을 받아 그린다.

문서: ① 골든 정답(tests/golden/*.toml 중 IR이 있는 것, 정답 사전 번역기 — 골든 시험과 같은 조건) ② 시험 원고
(data/sample/manuscript DOCX + PDF) ③ 동화책(정렬 CSV, 사전 번역기 — test_book과 같은 조건) ④ --docx/--pdf ⑤ --text.
②④⑤는 LocalUebTranslator로 점역한다. UEB_BRAILLE_PATH가 없으면 건너뛰었다고 출력한다.
엔진의 서식 동작은 바꾸지 않는다: run(trace=True)의 읽기 전용 추적 기록만 쓴다.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import subprocess
import sys
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats.brf import BLANK, to_brf
from en_braille_formats.review.trace import sentences_of
from en_braille_formats import ir
from en_braille_formats import translate as translators

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dashboard" / "public" / "data.json"
GOLDEN = ROOT / "tests" / "golden"
sys.path.insert(0, str(ROOT / "tests"))
import workspace  # noqa: E402  작업 공간 자료 경로(EN_BF_DATA_PATH, 없으면 ../data)
MANUSCRIPT = workspace.manuscript_dir()
BOOK_CSV = workspace.book_csv()
BOOK_MAP = ROOT / "tests" / "data" / "book_pages.toml"

_WHERE = re.compile(r"쪽 (\d+) 줄 (\d+)")
_PAGE = re.compile(r"쪽 (\d+):")
_BLOCK = re.compile(r"블록 (\d+)")
_LINT_BLOCK = re.compile(r"^블록 (\d+):")


def _commit() -> str:
    """기준 커밋 (작업 트리에 고친 것이 있으면 +dirty)."""
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
        return head + ("+dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "?"


def _first_cell(units) -> dict:
    """단위들 가운데 처음 결과 칸 → {page, line, col} (없으면 빈 dict)."""
    for u in units:
        if u.cells:
            p, ln, c = u.cells[0]
            return {"page": p, "line": ln, "col": c}
    return {}


def locate(where: str, trace) -> dict:
    """알림·검사 위치 글 → 결과 쪽 자리. 「쪽 p 줄 l」은 그대로, 「쪽 p:」는 쪽만, 「블록 n」(IR 번호)은 그 블록의 첫
    결과 칸. 놓지 않은 블록(표·그림)은 뒤에 오는 첫 블록 자리에 approx=True. 풀 수 없으면 빈 dict(「문서 전체」 등)."""
    m = _WHERE.search(where)
    if m:
        return {"page": int(m.group(1)), "line": int(m.group(2))}
    m = _PAGE.search(where)
    if m:
        return {"page": int(m.group(1))}
    m = _BLOCK.search(where)
    if not m or trace is None:
        return {}
    n = int(m.group(1))
    at = _first_cell([u for u in trace.units if u.node == n])
    if at:
        return at
    later = sorted({u.node for u in trace.units if u.node > n})
    for k in later:
        at = _first_cell([u for u in trace.units if u.node == k])
        if at:
            return {**at, "approx": True}
    return {}


def locate_lint(text: str, trace) -> dict:
    """lint 문구의 자리. check_headings의 「블록 k」는 IR 번호가 아니라 각주를 뺀 블록 순서(api.run의 kinds)."""
    m = _LINT_BLOCK.match(text)
    if m and trace is not None:
        heads = [u for u in trace.units if u.part == 0 and u.kind != "footnote"]
        k = int(m.group(1))
        return _first_cell([heads[k]]) if k < len(heads) else {}
    return locate(text, trace)


def golden_compare(g: dict, pages: list[list[str]]) -> list[dict]:
    """골든 정답 줄마다 엔진 결과와 칸 단위로 비교한다 — tests/test_golden.py의 _cells·_diffs와 같은 방법.

    cells 범위가 있으면 그 칸만(정답은 범위 첫 칸부터의 글), 없으면 줄 전체를 칸 수만큼 빈칸으로 채워 비교.
    돌려줌: 줄마다 {page, line, start·end(비교하는 칸), expected, brf, skip, same, diff(다른 칸 번호, 1부터), missing}.
    """
    width = config.load(overrides=g.get("config")).cells_per_line
    rows = []
    for ln in g["lines"]:
        try:
            got = pages[ln["page"] - 1][ln["line"] - 1]
        except IndexError:
            got = None
        rng = ln.get("cells")
        if rng:
            a, b = (int(x) for x in rng.split("-"))
            exp = ln["expected"].ljust(b - a + 1, BLANK)
            seg = None if got is None else got.ljust(width, BLANK)[a - 1:b]
        else:
            a = 1
            exp = ln["expected"].ljust(width, BLANK)
            seg = None if got is None else got.ljust(width, BLANK)
        diff = [] if seg is None else [a + k for k in range(max(len(exp), len(seg)))
                                       if (exp[k] if k < len(exp) else None) != (seg[k] if k < len(seg) else None)]
        rows.append({"page": ln["page"], "line": ln["line"], "start": a, "end": a + len(exp) - 1, "expected": ln["expected"],
                     "brf": ln.get("brf", ""), "skip": ln.get("skip", ""), "same": seg is not None and seg == exp,
                     "diff": diff, "missing": seg is None})
    return rows


def _node_label(node) -> tuple[str, str]:
    """IR 노드 → (종류 표시, 낱말이 없는 노드의 설명)."""
    if isinstance(node, ir.Page):
        if node.kind == "unnumbered" or not node.n:
            return "쪽", "원본 쪽 시작 (번호 없음)"
        rng = f"{node.n}-{node.last}" if node.last else node.n
        return "쪽", f"원본 {rng}쪽 시작"
    if isinstance(node, ir.Para):
        return ("이어지는 단락" if node.cont else {"indented": "들여쓴 단락", "blocked": "블록 단락"}.get(node.style, "단락")), ""
    if isinstance(node, ir.Heading):
        return f"제목 {node.level}", ""
    if isinstance(node, ir.List):
        return "목록", ""
    if isinstance(node, ir.Footnote):
        return "각주", ""
    if isinstance(node, ir.Break):
        if node.kind == "termination":
            return "종결선", "종결선 (엔진이 만듦)"
        return "문맥 전환", "" if node.symbol else "문맥 전환 (빈 줄)"
    if isinstance(node, ir.Table):
        return "표", "표 — 1차 범위 밖, 배치하지 않음 (TABLE_SKIPPED)"
    if isinstance(node, ir.Image):
        return "그림", "그림 — 배치하지 않음 (IMAGE_SKIPPED)"
    return type(node).__name__, ""


_PLACEHOLDER = re.compile(r"^\[[^\]]*\]")


def _reason(u) -> str:
    """블록 단위로 낮춘 사유. 골든의 자리 표시 글([앞 채움 21줄] 등)은 원문이 아니라 채움 점자의 이름표라고 덧붙인다."""
    if u.mode == "block" and u.text and _PLACEHOLDER.match(u.text):
        return u.reason + " — 골든 자리 표시 글(채움 점자를 대신하는 이름표, 원문 아님)"
    return u.reason


def _encode_ref(r) -> str | int:
    """칸 대응을 짧은 글로: w단위.낱말 · u단위 · e요소 · 0(없음)."""
    if r is None:
        return 0
    if r[0] == "w":
        return f"w{r[1]}.{r[2]}"
    return f"{r[0]}{r[1]}"


def _checks(res, trace, golden_rows) -> list[dict]:
    """2단계 검증 패널의 목록: 알림·lint·점자 보존·engine_errors·골든 대조를 종류·글·위치로 모은다 (파이썬이 계산)."""
    out = []
    for group, items in (("findings", res.findings), ("asks", res.asks)):
        for a in items:
            out.append({"kind": group, "code": a.code, "rules": list(a.rules),
                        "text": f"{a.code} · {a.where}" + (f" — {a.message}" if a.message else ""),
                        "at": locate(a.where, trace)})
    out += [{"kind": "lint", "text": v, "at": locate_lint(v, trace)} for v in res.lint]
    out += [{"kind": "preserve", "text": v, "at": locate(v, trace)} for v in res.preserve_problems]
    out += [{"kind": "engine_errors", "text": v, "at": {}} for v in res.engine_errors]
    for r in golden_rows or []:
        if r["same"]:
            continue
        where = f"쪽 {r['page']} 줄 {r['line']}"
        if r["missing"]:
            text = f"{where}: 정답 줄이 결과에 없음"
        else:
            text = f"{where}: 정답과 다른 칸 {len(r['diff'])}개 ({r['diff'][0]}~{r['diff'][-1]}칸)"
        if r["skip"]:
            text += f" — 알려진 차이: {r['skip']}"
        at = {"page": r["page"], "line": r["line"]}
        if r["diff"]:
            at["col"] = r["diff"][0]
        out.append({"kind": "golden", "text": text, "at": at, "known": bool(r["skip"])})
    return out


def build_doc(name: str, kind: str, data: dict, tr, tr_name: str, *, overrides=None, end_statement=True,
              golden: dict | None = None, golden_src: dict | None = None) -> dict:
    """문서 하나를 run(trace=True)로 돌려 대시보드 데이터로 만든다."""
    cfg = config.load(overrides=overrides)
    res = api.run(data, tr, overrides=overrides, end_statement=end_statement, trace=True)
    doc = data if isinstance(data, ir.Document) else ir.validate(data)
    t = res.trace
    rows = golden_compare(golden_src, res.pages) if golden_src is not None else None
    if golden is not None and rows is not None:
        golden = {**golden, "rows": rows, "ir_note": golden_src.get("ir_note", "")}
    out = {
        "meta": {"name": name, "kind": kind, "translator": tr_name, "translator_version": res.translator_version,
                 "engine_version": res.version, "commit": COMMIT, "created": CREATED,
                 "cells": cfg.cells_per_line, "lines": cfg.lines_per_page, "title": doc.meta.title},
        "checks": {
            "findings": [{"code": a.code, "where": a.where, "rules": list(a.rules), "message": a.message,
                          "at": locate(a.where, t)} for a in res.findings],
            "asks": [{"code": a.code, "where": a.where, "rules": list(a.rules), "message": a.message,
                      "at": locate(a.where, t)} for a in res.asks],
            "engine_errors": res.engine_errors,
            "lint": [{"text": v, "at": locate_lint(v, t)} for v in res.lint],
            "preserve_ok": res.preserve_ok,
            "preserve_problems": [{"text": v, "at": locate(v, t)} for v in res.preserve_problems],
            "checks": _checks(res, t, rows),   # 2단계 검증 패널 목록 (파이썬이 계산, 페이지는 표시만)
        },
    }
    nodes = []
    unit_ids: dict[int, list[int]] = {}
    if t is not None:
        for u in t.units:
            unit_ids.setdefault(u.node, []).append(u.id)
    for i, node in enumerate(doc.body):
        label, desc = _node_label(node)
        nodes.append({"i": i, "label": label, "desc": desc, "units": unit_ids.get(i, [])})
    out["nodes"] = nodes
    if t is None:                              # engine_errors: 결과 없음
        out.update(units=[], elements=[], pages=[], cells=[], coverage=None, fallback=[])
        return out
    out["units"] = [{
        "id": u.id, "node": u.node, "item": u.item, "part": u.part, "kind": u.kind, "mode": u.mode,
        "reason": _reason(u), "text": u.text, "braille": u.braille,
        "words": [{"t": w.text, "s": w.sentence, "b": w.braille, "st": w.start, "en": w.end,
                   "cells": [list(c) for c in w.cells]} for w in u.words],
        "cells": [list(c) for c in u.cells],
    } for u in t.units]
    out["elements"] = [{"id": e.id, "kind": e.kind, "desc": e.desc, "braille": e.braille,
                        "cells": [list(c) for c in e.cells], "word": list(e.word) if e.word else None}
                       for e in t.elements]
    out["pages"] = [{"lines": page, "tags": tags[: len(page)] + [""] * (len(page) - len(tags))}
                    for page, tags in zip(res.pages, t.tags)]
    out["cells"] = [[[_encode_ref(r) for r in line] for line in page] for page in t.cells]
    out["coverage"] = t.coverage
    out["fallback"] = [{"unit": u.id, "node": u.node, "reason": _reason(u)} for u in t.units if u.mode == "block"]
    if golden is not None:
        out["golden"] = golden
        golden_roles(out)
    return out


# ---- 골든 = 예시 조각 대조 (12-18) ------------------------------------------------------------------
# 골든 IR은 원고가 아니라 BANA 예시 조각을 PDF와 같은 줄·칸에 놓는 시험 장치다(golden_review.md:59, tests/golden/README.md:91).
# - 앞 채움 「[앞 채움 N줄] …」: 사전 점자 앞쪽이 x 낱말(⠭…)이라 예시 줄이 PDF와 같은 줄 번호에 온다. 뒤에 예시 점자가
#   이어질 수 있다(1-3·1-4·1-5·1-9·Sample 1-2). 예시 부분은 예시 블록과 같은 기준(낱말 수가 같으면 낱말 대응)
# - 예시 글 끝의 「[앞 채움]」: 예시 점자 뒤 x 낱말이 생략(444) 자리를 채움(Sample 1-3·1-4)
# - 「[뒤 본문]」「[비교하지 않음] …」: R04-016(제목 뒤 본문)·R01-082(전체 블록 단락 → 3-1)를 피하려고 넣은 비교하지 않는 단락
_FIXTURE = re.compile(r"^\[(앞 채움[^\]]*|뒤 본문|비교하지 않음)\]\s*")
_FILLER_RUN = re.compile("^(?:⠭{2,}(?:⠀|$))+")
_TAIL_FIXTURE = re.compile(r"\s*\[(앞 채움[^\]]*)\]\s*$")       # 예시 글 끝의 뒤 채움 (Sample 1-3·1-4)
_TAIL_RUN = re.compile("(?:(?<=⠀)|^)⠭{2,}(?:⠀⠭{2,})*$")


def _word_groups(b: str, lo: int, hi: int) -> list[tuple[int, int]]:
    """점자 b[lo:hi]를 빈칸으로 나눈 묶음의 (시작, 끝) — 전체 점자 안 위치."""
    out, start = [], None
    for k in range(lo, hi + 1):
        ch = b[k] if k < hi else BLANK
        if ch != BLANK and start is None:
            start = k
        elif ch == BLANK and start is not None:
            out.append((start, k))
            start = None
    return out


def _tail_filler(out: dict, u: dict) -> None:
    """예시 + 뒤 채움 단락: 예시 낱말은 낱말 대응(낱말 수가 같을 때), 끝 x 낱말 칸은 시험 장치."""
    m, b = _TAIL_FIXTURE.search(u["text"]), u["braille"]
    run = _TAIL_RUN.search(b)
    if not run:
        u["role"] = "example"
        return
    t0 = run.start()
    u["role"], u["filler_from"] = "example+filler", t0
    u["role_note"] = f"[{m.group(1)}] 예시 뒤 x 낱말 {len(b) - t0}칸 — 예시의 생략(444) 자리를 채운 시험 장치"
    nonblank = [k for k, ch in enumerate(b) if ch != BLANK]
    aligned = len(nonblank) == len(u["cells"])
    cell_at = dict(zip(nonblank, u["cells"])) if aligned else {}
    u["filler_cells"] = [cell_at[k] for k in sorted(cell_at) if k >= t0]
    for cell in u["filler_cells"]:
        _set_ref(out, cell, f"f{u['id']}")
    words = u["text"][:m.start()].split()
    groups = _word_groups(b, 0, len(b[:t0].rstrip(BLANK)))
    if aligned and len(words) == len(groups):
        sents = sentences_of(words)
        u["words"] = [{"t": w, "s": sents[k], "b": b[s0:e0], "st": s0, "en": e0,
                       "cells": [cell_at[j] for j in range(s0, e0)]} for k, (w, (s0, e0)) in enumerate(zip(words, groups))]
        for k, w in enumerate(u["words"]):
            for cell in w["cells"]:
                _set_ref(out, cell, f"w{u['id']}.{k}")
        u["mode"], u["reason"] = "word", ""
    u["cells"] = [cell_at[k] for k in sorted(cell_at) if k < t0] if aligned else u["cells"]


def _set_ref(out: dict, cell, ref) -> None:
    p, ln, c = cell
    out["cells"][p - 1][ln - 1][c - 1] = ref


def golden_roles(out: dict) -> None:
    """골든 문서의 단위마다 role을 단다: example(예시 블록) · filler(앞 채움뿐) · filler+example(앞 채움 뒤 예시) ·
    example+filler(예시 뒤 채움) · uncompared(비교하지 않는 블록).

    채움 칸은 칸 대응을 「f단위」(시험 장치)로 바꾸고, 대응률은 시험 장치 칸을 뺀 예시 칸만으로 다시 센다.
    """
    for u in out["units"]:
        m = _FIXTURE.match(u["text"] or "")
        if not m:
            u["role"] = "example"
            if _TAIL_FIXTURE.search(u["text"] or ""):
                _tail_filler(out, u)
            continue
        if not m.group(1).startswith("앞 채움"):
            u["role"] = "uncompared"
            u["role_note"] = f"[{m.group(1)}] 비교하지 않는 블록 — 엔진 규칙(R04-016·R01-082 등)을 피하려고 넣은 시험 장치"
            continue
        b = u["braille"]
        run = _FILLER_RUN.match(b)
        n = run.end() if run else 0
        u["filler_len"] = n
        u["role_note"] = f"[{m.group(1)}] x 낱말 {n}칸 — 예시 줄을 PDF와 같은 줄 번호에 두려고 넣은 시험 장치"
        nonblank = [k for k, ch in enumerate(b) if ch != BLANK]
        aligned = len(nonblank) == len(u["cells"])           # 블록 단위 칸은 점자 순서대로 기록됨(나눈 꼴 없을 때)
        cell_at = dict(zip(nonblank, u["cells"])) if aligned else {}
        for k, cell in cell_at.items():
            if k < n:
                _set_ref(out, cell, f"f{u['id']}")
        u["filler_cells"] = [cell_at[k] for k in sorted(cell_at) if k < n]
        u["cells"] = [cell_at[k] for k in sorted(cell_at) if k >= n] if aligned else u["cells"]
        rest_b, rest_t = b[n:], (u["text"] or "")[m.end():]
        if not rest_b.strip(BLANK):
            u["role"], u["mode"], u["reason"], u["words"] = "filler", "filler", "", []
            if not aligned:
                for cell in u["cells"]:
                    _set_ref(out, cell, f"f{u['id']}")
                u["filler_cells"] = u["cells"]
            u["cells"] = []
            continue
        u["role"] = "filler+example"
        groups, words = _word_groups(b, n, len(b)), rest_t.split()
        if aligned and len(groups) == len(words):                # 예시 블록과 같은 기준: 낱말 수가 같으면 낱말 대응
            sents = sentences_of(words)
            u["words"] = [{"t": w, "s": sents[k], "b": b[s0:e0], "st": s0, "en": e0,
                           "cells": [cell_at[j] for j in range(s0, e0)]}
                          for k, (w, (s0, e0)) in enumerate(zip(words, groups))]
            for k, w in enumerate(u["words"]):
                for cell in w["cells"]:
                    _set_ref(out, cell, f"w{u['id']}.{k}")
            u["mode"], u["reason"] = "word", ""
        else:
            u["words"], u["mode"] = [], "block"
            u["reason"] = (f"앞 채움 뒤 예시 점자 묶음 {len(groups)}개와 사전 열쇠 낱말 {len(words)}개(「{rest_t}」)가 다름 — "
                           "골든의 영어는 예시에 없어 점자를 찾는 열쇠로만 쓴 글(golden_review.md:59)")
    keep = {u["id"] for u in out["units"] if u["role"] in ("example", "example+filler", "filler+example")}
    words = body = 0
    for page in out["cells"]:
        for line in page:
            for r in line:
                if isinstance(r, str) and r[0] in "wu":
                    uid = int(r[1:].split(".")[0])
                    if uid in keep:
                        body += 1
                        words += r[0] == "w"
    out["coverage"] = words / body if body else None    # 예시 칸이 없으면 셀 것이 없음
    out["coverage_scope"] = "예시 블록"
    blocks = [u for u in out["units"] if u["id"] in keep and u["mode"] == "block"]
    out["fallback"] = [{"unit": u["id"], "node": u["node"], "reason": u["reason"]} for u in blocks]
    # 예시가 모두 사전 열쇠로만 찾는 블록(1-3·1-4·1-5)이면 대응률 0은 실패가 아님 — 화면은 이 표시를 씀
    out["coverage_note"] = ("블록 단위(사전 열쇠)" if body and not words and blocks
                            and all(u["role"] == "filler+example" for u in blocks) else None)


def golden_docs() -> list[dict]:
    """골든 정답 중 IR이 있는 것: 정답 사전 번역기로 (tests/test_golden.py의 _run과 같은 조건)."""
    docs = []
    for path in sorted(GOLDEN.glob("*.toml")):
        g = tomllib.loads(path.read_text(encoding="utf-8"))
        if "ir" not in g:
            continue
        tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
        opts = g.get("options", {})
        gold = {"file": f"tests/golden/{path.name}", "verified": g["review"]["verified"],
                "source": g.get("source", {}).get("example", ""), "pdf_page": g.get("source", {}).get("pdf_page", ""),
                "rules": g.get("rules", []),
                "lines": [{"page": ln["page"], "line": ln["line"], "cells": ln.get("cells", ""),
                           "expected": ln["expected"], "skip": ln.get("skip", "")} for ln in g["lines"]]}
        name = f"골든 {path.stem} — {gold['source']}"
        docs.append(build_doc(name, "golden", json.loads(g["ir"]), tr, "DictTranslator (골든 사전)",
                              overrides=g.get("config"), end_statement=opts.get("end_statement", False), golden=gold,
                              golden_src=g))
        print(f"  골든 {path.stem}: {len(docs[-1]['pages'])}쪽, 대응률 "
              f"{docs[-1].get('coverage_note') or _pct(docs[-1]['coverage'])}")
    return docs


def book_doc() -> dict | None:
    """동화책 「보이지 않아도 괜찮아」: 정렬 CSV를 사전 번역기로 (tests/test_book.py와 같은 조건)."""
    if not BOOK_CSV.exists():
        print("  동화책: 정렬 CSV 없음 — 건너뜀")
        return None
    m = tomllib.loads(BOOK_MAP.read_text(encoding="utf-8"))
    with BOOK_CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    title = rows[m["title"]]
    entries, body = {title["text"]: title["uni_brl"]}, []
    for pg in m["pages"]:
        sent = rows[pg["first"]: pg["last"] + 1]
        text = " ".join(r["text"] for r in sent)
        entries[text] = BLANK.join(translators.normalize(r["uni_brl"]) for r in sent)
        body += [{"type": "page", "n": pg["n"]}, {"type": "para", "style": "indented", "text": text}]
    data = {"meta": {"language": "en", "title": title["text"]}, "body": body}
    return build_doc("동화책 「보이지 않아도 괜찮아」", "book", data, translators.DictTranslator(entries),
                     "DictTranslator (정렬 CSV)")


def text_ir(path: Path) -> dict:
    """텍스트 파일 → 단순 IR: 빈 줄로 단락을 나눈다(들여쓴 단락)."""
    raw = path.read_text(encoding="utf-8")
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", raw) if p.strip()]
    return {"meta": {"language": "en"}, "body": [{"type": "para", "text": p} for p in paras]}


def write_data(docs: list[dict], out: Path) -> Path:
    """화면이 받을 data.json 쓰기: 문서 목록과 유니코드 점자 → BRF 표(보기 바꾸기용)."""
    brf_table = {chr(0x2800 + k): to_brf(chr(0x2800 + k)) for k in range(64)}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"docs": docs, "brf": brf_table}, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    return out


def _pct(x) -> str:
    return "–" if x is None else f"{x * 100:.1f}%"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--docx", action="append", default=[], help="원고 DOCX (여러 번 가능)")
    ap.add_argument("--pdf", action="append", default=[], help="--docx와 같은 순서의 인쇄 PDF")
    ap.add_argument("--text", action="append", default=[], help="텍스트 파일 (빈 줄로 단락)")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    docs: list[dict] = []
    print("골든 정답:")
    docs += golden_docs()

    try:
        local = translators.LocalUebTranslator()
        local_name = "LocalUebTranslator"
    except translators.TranslatorError as e:
        local = None
        print(f"로컬 엔진 없음 — 시험 원고·인자 원고·텍스트는 건너뜀 ({e})")

    if local is not None:
        expect = json.loads((ROOT / "tests" / "data" / "manuscript_expect.json").read_text(encoding="utf-8"))
        manus = [(MANUSCRIPT / expect["docx"], MANUSCRIPT / expect["pdf"], "시험 원고 (CNN 기사, DOCX + PDF)")]
        for k, d in enumerate(args.docx):
            pdf = Path(args.pdf[k]) if k < len(args.pdf) else None
            manus.append((Path(d), pdf, f"원고 {Path(d).name}"))
        for docx, pdf, name in manus:
            if not docx.exists():
                print(f"  {name}: 파일 없음 — 건너뜀 ({docx})")
                continue
            try:
                data = api.read(docx, pdf)
            except Exception as e:                 # extract 사본 없음 등 — 다른 문서는 계속
                print(f"  {name}: 읽지 못함 — 건너뜀 ({type(e).__name__}: {e})")
                continue
            docs.append(build_doc(name, "manuscript", data, local, local_name))
            print(f"  {name}: {len(docs[-1]['pages'])}쪽, 대응률 {_pct(docs[-1]['coverage'])}")
        for tp in args.text:
            p = Path(tp)
            docs.append(build_doc(f"텍스트 {p.name}", "text", text_ir(p), local, local_name))
            print(f"  텍스트 {p.name}: {len(docs[-1]['pages'])}쪽, 대응률 {_pct(docs[-1]['coverage'])}")

    print("동화책:")
    b = book_doc()
    if b is not None:
        docs.append(b)
        print(f"  {b['meta']['name']}: {len(b['pages'])}쪽, 대응률 {_pct(b['coverage'])}")

    out = write_data(docs, Path(args.out))

    print("\n문서별 대응률 (낱말 단위로 대응된 점자 칸 / 엔진 요소를 뺀 점자 칸):")
    for d in docs:
        fb = d["fallback"]
        print(f"  {_pct(d['coverage']):>7}  {d['meta']['name']}  — 블록 단위로 낮춘 단위 {len(fb)}개")
        for f in fb:
            print(f"           · 단위 {f['unit']} (블록 {f['node']}): {f['reason']}")
    for d in docs:
        if d.get("golden"):
            bad = [r for r in d["golden"]["rows"] if not r["same"]]
            known = sum(1 for r in bad if r["skip"])
            if bad:
                print(f"  골든 대조 {d['meta']['name'][:40]}: 다른 줄 {len(bad)}개 (알려진 차이 {known})")
    print(f"\n만듦: {out}  ({len(docs)}개 문서, {out.stat().st_size // 1024} KB)")
    print("화면: dashboard/에서 npm run dev → http://127.0.0.1:5500/")
    return 0


COMMIT = _commit()
CREATED = dt.datetime.now().isoformat(timespec="seconds")

if __name__ == "__main__":
    sys.exit(main())

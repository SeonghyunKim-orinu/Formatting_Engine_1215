"""4단계 시험 원고 한 권: DOCX + 인쇄 PDF → IR(4-1·4-2) → BRF(4-4). 정답은 tests/data/manuscript_expect.json.

정답은 scripts/make_manuscript.py가 Word로 원고를 만들 때 Word가 잰 쪽 정보로 만든 것(엔진과 무관).
원고 파일은 기사 글이라 저장소 밖(data/sample/manuscript/)에 있다. 없거나 extract 사본이 없으면 건너뛴다.
"""
import json
from pathlib import Path

import pytest

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.layout import numbers
from en_braille_formats.model import ir
from en_braille_formats.reader import document

import workspace

ROOT = Path(__file__).resolve().parents[2]
EXPECT = json.loads((ROOT / "tests" / "data" / "manuscript_expect.json").read_text(encoding="utf-8"))
DIR = workspace.manuscript_dir()   # EN_BF_DATA_PATH, 없으면 ../data
DOCX, PDF = DIR / EXPECT["docx"], DIR / EXPECT["pdf"]

if not (DOCX.exists() and PDF.exists()):
    pytest.skip("시험 원고 없음 — scripts/make_manuscript.py로 만든다", allow_module_level=True)
try:
    document.load_extract("docx")
except document.ExtractUnavailable as e:
    pytest.skip(str(e), allow_module_level=True)


class LenTr:
    """낱말 길이를 지키는 가짜 번역기 (낱말 → ⠁ 반복). 서식만 본다."""

    def translate(self, texts):
        return ["⠀".join("⠁" * len(w) for w in t.split()) for t in texts]


@pytest.fixture(scope="module")
def data():
    return api.parse_file(DOCX, PDF)


def _blocks(body):
    """IR 노드 → 정답 블록 모양 (page·cont 조각 빼고)."""
    out = []
    for n in body:
        t = n["type"]
        if t == "page" or n.get("cont"):
            continue
        if t == "para":
            out.append({"type": "para", "style": n["style"]})
        elif t == "heading":
            out.append({"type": "heading", "level": n["level"]})
        elif t == "list":
            out.append({"type": "list", "items": len(n["items"])})
        elif t == "footnote":
            out.append({"type": "footnote", "mark": n["mark"], "paras": len(n["text"].split("\n"))})
        elif t == "break":
            out.append({"type": "break", "kind": n["kind"], "symbol": n["symbol"]})
        elif t == "table":
            out.append({"type": "table"})
        else:
            out.append({"type": t})
    return out


@pytest.mark.rule("R01-079")
@pytest.mark.rule("R01-080")
@pytest.mark.rule("R08-009")
@pytest.mark.rule("R01-085")
def test_manuscript_blocks(data):
    """4-1: 원고가 정답 블록 목록대로 IR이 된다 (각주 자리는 아래 시험에서)."""
    ir.validate(data)
    got = [b for b in _blocks(data["body"]) if b["type"] != "footnote"]
    want = [b for b in EXPECT["blocks"] if b["type"] != "footnote"]
    assert got == want
    notes = [b for b in _blocks(data["body"]) if b["type"] == "footnote"]
    assert notes == [b for b in EXPECT["blocks"] if b["type"] == "footnote"]
    assert data["meta"]["title"] == EXPECT["meta"]["title"]


@pytest.mark.rule("R01-091")
@pytest.mark.rule("R01-092")
def test_manuscript_page_boundaries(data):
    """4-2: 원본 쪽 경계가 Word가 잰 정답과 같다 (문단 중간 쪽 바뀜 포함)."""
    body = data["body"]
    pages = [i for i, n in enumerate(body) if n["type"] == "page"]
    assert [body[i]["n"] for i in pages] == [p["n"] for p in EXPECT["pages"]]
    for p, i in zip(EXPECT["pages"][1:], pages[1:]):
        nxt = body[i + 1]
        before = [n for n in body[:i] if n["type"] not in ("page", "footnote") and not n.get("cont")]
        nf = sum(1 for b in EXPECT["blocks"][:p["at"]] if b["type"] != "footnote")
        if p["split"] is None:
            assert len(before) == nf and not nxt.get("cont"), p
            assert nxt.get("text", "").startswith(p["head"]) or nxt["type"] in ("list", "table"), p
        else:
            assert len(before) == nf + 1, p
            assert nxt["cont"] and nxt["join"] == p["split"]["join"], p
            assert nxt["text"].startswith(p["split"]["head"]), p
            prev = next(n for n in reversed(body[:i]) if n["type"] == "para")
            assert prev["text"].endswith(p["split"]["before"]), p
    assert data.get("alerts") == []


@pytest.mark.rule("R16-012")
def test_manuscript_footnotes_on_their_print_page(data):
    body = data["body"]
    page_of, cur = [], None
    for n in body:
        if n["type"] == "page":
            cur = n["n"]
        if n["type"] == "footnote":
            page_of.append((n["mark"], cur))
    assert page_of == [(f["mark"], str(f["page"])) for f in EXPECT["footnote_pages"]]


@pytest.mark.rule("R01-013")
def test_manuscript_drops_header_and_footer(data):
    text = " ".join(n.get("text", "") for n in data["body"])
    assert EXPECT["dropped"]["header"] not in text


def test_manuscript_without_pdf_uses_word_page_marks():
    """PDF가 없으면 Word 쪽 흔적(문단 단위): 쪽 수는 같지만 문단 중간 경계는 문단 앞으로 간다."""
    d = api.parse_file(DOCX)
    assert [n["n"] for n in d["body"] if n["type"] == "page"] == [p["n"] for p in EXPECT["pages"]]
    assert not any(n.get("cont") for n in d["body"])


@pytest.mark.rule("R01-095")
def test_manuscript_formats_to_brf(data):
    """4-4: 원고 한 권이 끝까지 BRF로 나오고 원본 쪽 번호가 들어간다. 알림은 정답과 같은 종류."""
    res = api.format_ir(data, LenTr())
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    assert sorted({a.code for a in res.findings}) == EXPECT["alerts"]["findings"]
    assert sorted({a.code for a in res.asks}) == EXPECT["alerts"]["asks"]
    cfg = config.load()
    assert all(len(ln) <= cfg.cells_per_line for p in res.pages for ln in p)
    assert all(len(p) <= cfg.lines_per_page for p in res.pages)
    # 원본 쪽마다 번호가 쪽 바뀜 표시 줄 끝(R01-095)이나, 점자 쪽 첫머리에서 시작하면 1줄 오른쪽 끝(R01-092)에
    shown = []
    for page in res.pages:
        for k, ln in enumerate(page):
            if ln.startswith("⠤" * 3) or k == 0:
                shown.append(ln.split("⠀")[-1].lstrip("⠤"))
    labels = [numbers.print_label(p["n"]) for p in EXPECT["pages"]]
    seen = [x for x in shown if x in labels]
    assert sorted(set(seen), key=labels.index) == labels
    assert res.brf.count("\f") == len(res.pages)

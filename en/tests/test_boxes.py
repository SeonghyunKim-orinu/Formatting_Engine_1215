"""상자 (7장, 12-29 2차 범위 — 기본 상자와 상자 안 상자).

IR `{"type": "box", "children": [...]}` → 위 상자선 ⠶ · 자식 노드 · 아래 상자선 ⠛. 상자를 품은 바깥 상자는 ⠿.
고치기 전에는 IR 상자가 「알 수 없는 type」으로 거부되었고, DOCX 글상자·테두리·음영 문단은 상자선 없이 블록 단락이
되었으며 상자 안 각주·글상자 글은 기록 없이 사라졌다(측정: 합성 DOCX 5개 상자선 0개, 각주·안쪽 글상자 글 2곳 사라짐).
"""
import random

import pytest

from en_braille_formats import config, document, ir, lint
from en_braille_formats import pipeline as api
from en_braille_formats.brf import BLANK, to_unicode as U
from en_braille_formats.review import unformat as uf

CFG = config.load()
N, C, MB = CFG.lines_per_page, CFG.cells_per_line, CFG.min_blank_before_number
TOP, BOT, OUT = U("7"), U("g"), U("=")


class Tr:
    """원문 낱말(BRF 글자) → 같은 글자의 점자. 낱말 사이 빈칸은 U+2800."""

    def version(self):
        return "fake"

    def translate(self, texts):
        return [BLANK.join(U(w) for w in t.lower().split()) for t in texts]


def P(text, style="indented", **kw):
    return {"type": "para", "style": style, "text": text, **kw}


def BOX(*children):
    return {"type": "box", "children": list(children)}


def run(body, cfg=CFG, title=None):
    res = api.run({"meta": {"language": "en", "title": title}, "body": [{"type": "page", "n": "1"}] + body}, Tr(), cfg)
    assert res.engine_errors == [] and res.preserve_problems == []
    return res


def body_of(line):
    """1·25줄의 쪽 번호를 뗀 줄 (앞 빈칸 MB칸 이상 + 번호)."""
    head, sep, _ = line.rpartition(BLANK * MB)
    return head.rstrip(BLANK) if sep and head.strip(BLANK) else line.rstrip(BLANK)


def box_kind(line):
    b = body_of(line)
    return b[0] if len(b) >= 10 and len(set(b)) == 1 and b[0] in (TOP, BOT, OUT) else None


def lines(res, page=0):
    return [body_of(ln) for ln in res.pages[page]]


# ---- 상자선 모양과 빈 줄 ------------------------------------------------------
@pytest.mark.rule("R07-003")
@pytest.mark.rule("R07-004")
@pytest.mark.rule("R07-007")
@pytest.mark.rule("R07-008")
@pytest.mark.rule("R07-014")
@pytest.mark.rule("R07-015")
def test_box_lines_full_width_with_blank_lines_outside_only():
    """좌우 상자선은 긋지 않는다(R07-018은 규칙 노트 [N] — 표시하지 않음)."""
    res = run([P("lead text"), BOX(P("inside words")), P("tail text")])
    got = lines(res)[:7]
    assert got == [U("  lead text"), "", TOP * C, U("  inside words"), BOT * C, "", U("  tail text")]
    assert res.lint == []


@pytest.mark.rule("R07-010")
@pytest.mark.rule("R07-040")
@pytest.mark.rule("R07-041")
@pytest.mark.rule("R07-042")
@pytest.mark.rule("R07-043")
@pytest.mark.rule("R07-044")
@pytest.mark.rule("R07-045")
@pytest.mark.rule("R07-046")
def test_nested_boxes():
    res = run([P("lead"), BOX(BOX(P("inner a")), P("middle"), BOX(P("inner b")), BOX(P("inner c"))), P("tail")])
    got = lines(res)[:18]
    assert got == [U("  lead"), "", OUT * C, TOP * C, U("  inner a"), BOT * C, "", U("  middle"), "",
                   TOP * C, U("  inner b"), BOT * C, "", TOP * C, U("  inner c"), BOT * C, OUT * C, ""]


def test_outer_lines_only_when_inner_box_remains():
    """안쪽 상자에 놓을 블록이 없으면(그림뿐) 상자선을 긋지 않고, 바깥 상자는 보통 상자선으로."""
    res = run([P("lead"), BOX(P("text"), BOX({"type": "image"})), P("tail")])
    kinds = [box_kind(ln) for ln in res.pages[0] if box_kind(ln)]
    assert kinds == [TOP, BOT]


@pytest.mark.rule("R07-025")
def test_adjacent_boxes_have_one_blank_line_between():
    got = lines(run([P("lead"), BOX(P("one")), BOX(P("two")), P("tail")]))[:10]
    assert got == [U("  lead"), "", TOP * C, U("  one"), BOT * C, "", TOP * C, U("  two"), BOT * C, ""]


@pytest.mark.rule("R07-005")
def test_top_line_on_line_1_or_line_3_after_running_head():
    res = run([BOX(P("first")), P("next")])
    assert box_kind(res.pages[0][0]) == TOP                   # 머리말 없으면 1줄
    rh = config.load(overrides={"page": {"running_head": True}})
    at_line_3 = 0
    for lead in range(20, 30):                                 # 상자가 둘째 쪽 첫머리에 오는 길이를 찾아 본다
        res = run([P(" ".join(["ab"] * 12), "blocked") for _ in range(lead)] + [BOX(P("boxed")), P("after")],
                  cfg=rh, title="head")
        for p in res.pages[1:]:
            assert not box_kind(p[1])                          # 머리말 바로 뒤(2줄)에는 오지 않음
            at_line_3 += box_kind(p[2]) == TOP
    assert at_line_3                                           # 머리말 뒤 빈 줄, 3줄


@pytest.mark.rule("R07-006")
def test_blank_line_between_page_indicator_and_box_lines():
    got = lines(run([P("lead"), {"type": "page", "n": "2"}, BOX(P("boxed")), {"type": "page", "n": "3"}, P("tail")]))
    assert got[1].startswith(U("--")) and got[2] == "" and got[3] == TOP * C
    assert got[5] == BOT * C and got[6] == "" and got[7].startswith(U("--"))


# ---- 쪽 나눔: 위 상자선 뒤·아래 상자선 앞 같은 쪽에 글 한 줄 ------------------------
def _violations(res):
    """R07-016·019·021 위반 (쪽에서 직접)."""
    bad = []
    for pi, p in enumerate(res.pages):
        for li, ln in enumerate(p):
            k = box_kind(ln)
            if not k:
                continue
            if li in (0, N - 1) and ln.strip(BLANK) != body_of(ln):
                if not ln[len(body_of(ln)):].startswith(BLANK * MB):
                    bad.append((pi, li, "R07-016"))
            text_after = any(x.strip(BLANK) and not box_kind(x) for x in p[li + 1:N - 1] + [body_of(p[N - 1])])
            text_before = any(x.strip(BLANK) and not box_kind(x) for x in [body_of(p[0])] + p[1:li])
            if k == TOP and not text_after:
                bad.append((pi, li, "R07-019"))
            if k == BOT and not text_before:
                bad.append((pi, li, "R07-021"))
    return bad


@pytest.mark.rule("R07-016")
@pytest.mark.rule("R07-019")
@pytest.mark.rule("R07-021")
@pytest.mark.parametrize("lead", range(0, 26))
def test_box_lines_keep_text_on_same_page_at_every_position(lead):
    """앞 글 줄 수를 바꿔 위·아래 상자선이 쪽의 모든 자리에 오게 한다."""
    body = [P(" ".join(["ab"] * 12), "blocked") for _ in range(lead)]   # 한 줄 단락들
    body += [BOX(P(" ".join(["cd"] * 30)), P("ef gh")), P("tail words")]
    res = run(body)
    assert _violations(res) == [] and res.lint == []


@pytest.mark.rule("R07-020")
@pytest.mark.parametrize("lead", range(18, 24))
def test_heading_after_top_line_keeps_text_too(lead):
    body = [P(" ".join(["ab"] * 12), "blocked") for _ in range(lead)]
    body += [BOX({"type": "heading", "level": 3, "text": "box head"}, P(" ".join(["cd"] * 20))), P("tail")]
    res = run(body)
    assert _violations(res) == [] and res.lint == []


@pytest.mark.rule("R07-021")
def test_bottom_line_takes_last_text_line_with_it_before_end_statement():
    """권 끝 문구가 25줄에 들어가지 않아 줄을 거둘 때도 아래 상자선만 새 쪽에 가지 않는다 (R01-048과 함께)."""
    for lead in range(14, 26):
        body = [P(" ".join(["ab"] * 12), "blocked") for _ in range(lead)] + [BOX(P(" ".join(["cd"] * 14)))]
        assert _violations(run(body)) == [], lead


def _random_doc(rnd):
    w = "ab cd ef gh ij kl mn op qr st uv wx yz".split()

    def para():
        return P(" ".join(rnd.choice(w) for _ in range(rnd.randint(2, 50))), rnd.choice(["indented", "blocked"]))

    def child(depth):
        r = rnd.random()
        if r < 0.12:
            return {"type": "heading", "level": rnd.randint(1, 3), "text": " ".join(rnd.choice(w) for _ in range(2))}
        if r < 0.2:
            return {"type": "list", "items": [{"text": " ".join(rnd.choice(w) for _ in range(rnd.randint(1, 12)))}
                                              for _ in range(rnd.randint(1, 4))]}
        if r < 0.28 and depth == 1:
            return BOX(*[child(2) for _ in range(rnd.randint(1, 3))])
        return para()

    body, pg = [], 1
    for _ in range(rnd.randint(1, 10)):
        r = rnd.random()
        if r < 0.35:
            body.append(BOX(*[child(1) for _ in range(rnd.randint(1, 5))]))
        elif r < 0.45:
            pg += 1
            body.append({"type": "page", "n": str(pg)})
        else:
            body.append(para())
    return body


@pytest.mark.rule("R07-019")
@pytest.mark.rule("R07-021")
@pytest.mark.parametrize("seed", range(4))
def test_random_documents_with_boxes(seed):
    """무작위 상자 문서 60개: 예외·보존 문제 없음, 상자선 규칙 위반 없음, lint의 상자 검사 통과."""
    rnd = random.Random(seed)
    for k in range(60):
        body = _random_doc(rnd)
        if not any(n["type"] != "page" for n in body):
            continue
        cfg = config.load(overrides={"page": {"running_head": True}}) if k % 4 == 0 else CFG
        res = run(body, cfg=cfg, title="box test" if k % 2 else None)
        assert _violations(res) == [], (seed, k)
        assert [v for v in res.lint if "R07" in v] == [], (seed, k)


# ---- IR 검증 ----------------------------------------------------------------------
def test_ir_box_is_flattened_between_box_lines():
    doc = ir.validate({"meta": {}, "body": [BOX({"type": "page", "n": "3"}, P("a"), {"type": "page", "n": "4"})]})
    assert [type(n).__name__ for n in doc.body] == ["Page", "BoxLine", "Para", "BoxLine", "Page"]
    assert [n.edge for n in doc.body if isinstance(n, ir.BoxLine)] == ["top", "bottom"]


@pytest.mark.parametrize("bad, msg", [
    (BOX(), "children"),
    ({"type": "box"}, "children"),
    (BOX({"type": "page", "n": "1"}), "page 말고"),
    (BOX(BOX(BOX(P("deep")))), "2단계"),
    (BOX({"type": "para"}), r"body\[0\]\.children\[0\]"),
])
def test_ir_box_errors(bad, msg):
    with pytest.raises(ir.IRError, match=msg):
        ir.validate({"meta": {}, "body": [bad]})


# ---- 원고 읽기 (extract 의 box) ------------------------------------------------------
def test_reader_makes_box_with_footnote_and_nested_textbox():
    """테두리 문단 상자 안의 각주와 글상자도 상자 안에 남는다 (전에는 기록 없이 사라짐)."""
    src = {"items": [
        ("text", ("lead text", 11), None),
        ("box", [("text", ("framed text", 11)), ("footnote", ("note words", False)),
                 ("box", [("text", ("inner text", 11))])], None),
        ("text", ("tail text", 11), None)]}
    data = document.build_ir(src)
    box = next(n for n in data["body"] if n["type"] == "box")
    kinds = [n["type"] for n in box["children"]]
    assert kinds == ["para", "footnote", "box"]
    assert box["children"][2]["children"][0]["text"] == "inner text"
    ir.validate(data)


def test_reader_box_deeper_than_limit_keeps_content():
    src = {"items": [("box", [("box", [("box", [("text", ("deep", 11))])])], None)]}
    data = document.build_ir(src)
    inner = data["body"][1]["children"][0]
    assert inner["type"] == "box" and inner["children"][0]["text"] == "deep"
    ir.validate(data)


def test_reader_box_with_only_page_items_leaves_pages():
    data = document.build_ir({"items": [("box", [("page", 5)], None), ("text", ("x", 11), None)]})
    assert [n["type"] for n in data["body"]] == ["page", "page", "para"]


# ---- 검사기: 되찾기·추적 --------------------------------------------------------------
def test_unformat_recovers_box_lines_and_nesting():
    res = run([P("lead"), BOX(BOX(P("inner")), P("outer text")), P("tail")])
    r, _ = uf.unformat_pages(res.pages, CFG)
    kinds = [b.kind for b in r.blocks if b.kind.startswith("box")]
    assert kinds == ["box_outer_top", "box_top", "box_bottom", "box_outer_bottom"]
    data, _ = uf.to_ir(r)
    box = next(n for n in data["body"] if n["type"] == "box")
    assert box["children"][0]["type"] == "box"
    ir.validate(data)


def test_trace_marks_box_lines_as_engine_elements():
    res = api.run({"meta": {}, "body": [P("lead"), BOX(P("inside"))]}, Tr(), CFG, trace=True)
    assert any(e.kind == "box_line" for e in res.trace.elements)


def test_lint_reports_lone_box_lines():
    tags = [["box_top", "blank"], ["para_indented", "box_bottom"], ["box_bottom", "para_indented"]]
    out = lint.check_boxes(tags)
    assert any("R07-019" in v for v in out) and any("R07-021" in v for v in out)


# ---- 인쇄 PDF 쪽 맞추기 (structure.pdfpages) -------------------------------------------
def _pdf_pages(*texts):
    """쪽마다 머리말·쪽 번호 줄이 있는 PDF 글 (test_pdfpages 와 같은 모양)."""
    return [f"Sample Book Running Head\n{k}\n{t}" for k, t in enumerate(texts, start=1)]


def test_print_page_change_inside_box_text_is_found():
    """상자 안 글도 인쇄 쪽 글과 대조한다 — 쪽이 상자 안 단락 중간에서 바뀌면 상자 안에서 나뉜다 (12-29 전에는 상자 글을
    대조하지 않았음). 상자 첫 글 앞에서 바뀌면 page 노드가 상자 안 맨 앞에 오고 ir.validate가 상자 밖으로 뺀다."""
    from en_braille_formats.structure import pdfpages
    data = {"meta": {}, "body": [{"type": "page", "n": "1"}, P("Lead words here."),
                                 BOX(P("Boxed one two three. Four"), P("Five six."))]}
    res, _ = pdfpages.place_pages(data, _pdf_pages("Lead words here. Boxed one two three.", "Four Five six."))
    box = next(n for n in res["body"] if n["type"] == "box")
    assert [n["type"] for n in box["children"]] == ["para", "page", "para", "para"]
    assert box["children"][2]["cont"] is True
    res, _ = pdfpages.place_pages(data, _pdf_pages("Lead words here.", "Boxed one two three. Four Five six."))
    box = next(n for n in res["body"] if n["type"] == "box")
    assert box["children"][0]["type"] == "page"
    doc = ir.validate(res)
    assert [type(n).__name__ for n in doc.body][:4] == ["Page", "Para", "Page", "BoxLine"]


# ---- 12-29 오후: 상자 남은 것 (나란한 상자 · 딸린 제목·캡션 · 색 · 한 쪽 넘는 상자 · 마주 보는 쪽 · 1차 노트 규칙) ----
TN_O, TN_C = U("@.<"), U("@.>")


@pytest.mark.rule("R07-024")
@pytest.mark.rule("R07-025")
def test_side_by_side_boxes_from_the_reader_become_separate_vertical_boxes():
    """한 문단의 글상자 둘(인쇄에서 나란히) → extract box 항목 둘 → 점자에서 세로로 따로, 사이 빈 줄 하나 (§7.3.7·7.3.8)."""
    data = document.build_ir({"items": [("text", ("lead text", 11), None),
                                        ("box", [("text", ("left box", 11))], None),
                                        ("box", [("text", ("right box", 11))], None),
                                        ("text", ("tail text", 11), None)]})
    res = api.run(data, Tr(), CFG)
    got = [ln.strip(BLANK) for ln in lines(res) if ln]
    k = got.index(TOP * C)
    assert got[k:k + 6] == [TOP * C, U("left box"), BOT * C, TOP * C, U("right box"), BOT * C]
    raw = lines(res)
    assert raw[raw.index(BOT * C) + 1] == ""                  # 두 상자 사이 빈 줄


@pytest.mark.rule("R07-009")
@pytest.mark.rule("R04-019")
@pytest.mark.rule("RC-067")
def test_related_heading_sits_on_top_line_without_blank():
    res = run([P("lead"), {"type": "box", "title": "box head", "children": [P("inside")]}, P("tail")])
    got = lines(res)[:6]
    assert got[1] == "" and got[2].strip(BLANK) == U("box head") and got[3] == TOP * C
    res = run([P("lead"), {"type": "box", "title": "small head", "title_level": 3, "children": [P("inside")]}])
    assert lines(res)[2] == U("      small head") and lines(res)[3] == TOP * C


def test_ko_style_title_is_not_lost():
    """ko IR 모양(title_pos)도 받는다 — 전에는 en이 title을 버려 글이 사라졌음."""
    res = run([{"type": "box", "title": "kept head", "title_pos": "inline", "children": [P("inside")]}])
    assert any(ln.strip(BLANK) == U("kept head") for ln in lines(res))


@pytest.mark.rule("R07-009")
def test_caption_follows_bottom_line_in_cell_5_without_blank():
    got = lines(run([BOX(P("inside")) | {"caption": "source here"}, P("tail")]))
    k = got.index(BOT * C)
    assert got[k + 1] == U("    source here") and got[k + 2] == "" and got[k + 3] == U("  tail")


@pytest.mark.rule("R07-032")
@pytest.mark.rule("R07-035")
@pytest.mark.rule("R07-039")
def test_note_before_box_is_a_transcriber_note_in_7_5():
    got = lines(run([P("lead"), BOX(P("inside")) | {"note": "the box is across pages ab cd"}]))
    assert got[1] == "" and got[2].startswith(BLANK * 6 + TN_O)
    k = next(i for i, ln in enumerate(got) if ln == TOP * C)
    assert got[k - 1].rstrip(BLANK).endswith(TN_C) and got[k - 1].startswith(BLANK * 4)   # 이월 5칸, 상자선과 빈 줄 없음


@pytest.mark.rule("R07-036")
@pytest.mark.rule("R07-037")
@pytest.mark.rule("R07-038")
def test_box_colors_are_named_only_when_they_differ():
    res = run([P("lead"), BOX(P("one")) | {"color": "yellow"}, BOX(P("two")) | {"color": "orange"}, BOX(P("three"))])
    opens = [ln for ln in lines(res) if box_kind(ln) or ln.startswith(TN_O)][::2]
    for o, color in zip(opens, ("yellow", "orange")):
        lead = TN_O + U(color) + TN_C
        assert o == lead + BLANK + TOP * (C - len(lead) - 1)
    assert opens[2] == TOP * C                                # 색 없는 상자
    res = run([BOX(P("one")) | {"color": "blue"}, BOX(P("two")) | {"color": "Blue"}])
    assert not any(ln.startswith(TN_O) for ln in lines(res))  # 모두 같은 색이면 밝히지 않음


def test_colored_top_line_is_recovered_by_unformat():
    res = run([BOX(P("one")) | {"color": "yellow"}, BOX(P("two"))])
    r, _ = uf.unformat_pages(res.pages, CFG)
    assert [b.kind for b in r.blocks if b.kind.startswith("box")] == ["box_top", "box_bottom", "box_top", "box_bottom"]


def _continuity(lead_words=4):
    return [{"type": "page", "n": "43"}, P(" ".join(["ab"] * lead_words)), {"type": "page", "n": "44"},
            BOX(P("boxed page")), {"type": "page", "n": "45"}, P("rest of it", cont=True, join="space")]


@pytest.mark.rule("R07-022")
@pytest.mark.rule("R07-023")
def test_text_interrupted_by_a_full_page_box_gets_continuation_notes():
    """§7.3.6·§3.3.3 (Example 3-4): 끊긴 본문 끝에 빈 줄 + 「Text continues on page 45.」, 쪽 바뀜 표시, 상자,
    쪽 바뀜 표시 바로 뒤 「Text continued from page 43.」, 이어지는 본문."""
    res = api.run({"meta": {}, "body": _continuity()}, Tr(), CFG)
    assert res.engine_errors == [] and res.preserve_problems == [] and res.lint == []
    got = lines(res)
    k = next(i for i, ln in enumerate(got) if ln.startswith(BLANK * 6 + TN_O))
    assert got[k - 1] == "" and got[k].startswith(BLANK * 6 + TN_O + U("text continues on page 45"))
    assert got[k + 1].startswith(U("---"))                    # 주 바로 뒤 쪽 바뀜 표시 (빈 줄 없음)
    m = max(i for i, ln in enumerate(got) if ln.startswith(U("---")))
    assert got[m + 1].startswith(BLANK * 6 + TN_O + U("text continued from page"))   # 표시 바로 뒤 (빈 줄 없음)
    flat = BLANK.join(ln.strip(BLANK) for ln in got[m + 1:m + 3])
    assert U("page") + BLANK + U("#dc") + U("4") + TN_C in flat              # 끊긴 쪽 43 + 마침표
    tail = next(ln for ln in got[m + 1:] if ln.startswith(U("rest")))
    assert tail.startswith(U("rest of it"))                   # 이어지는 본문은 이월 칸(1칸)에서


def test_continued_note_names_the_continuation_letter():
    """끊긴 본문이 원본 쪽의 둘째 점자 쪽에서 끝나면 「… page a43.」 (이어지는 쪽 글자, §7.3.6 b)."""
    res = api.run({"meta": {}, "body": _continuity(lead_words=600)}, Tr(), CFG)
    assert res.engine_errors == [] and res.preserve_problems == []
    flat = BLANK.join(ln.strip(BLANK) for p in res.pages for ln in p if ln.strip(BLANK))
    i = flat.index(U("from"))
    assert flat[i:].split(TN_C)[0].split(BLANK)[-1].startswith(U("a#dc"))   # a43 + 마침표


def test_continuation_still_needs_page_before_cont():
    body = [P("first part"), BOX(P("boxed")), P("rest", cont=True, join="space")]
    with pytest.raises(ir.IRError, match="cont"):
        ir.validate({"meta": {}, "body": body})


def test_cont_chain_skips_paragraphs_inside_the_box():
    doc = ir.validate({"meta": {}, "body": _continuity()})
    chains = ir.para_chains(doc.body)
    assert [len(c) for c in chains] == [2, 1]                 # 앞 단락 + cont, 상자 안 단락은 따로


@pytest.mark.rule("R07-027")
def test_box_across_facing_pages_uses_combined_number():
    res = api.run({"meta": {}, "body": [{"type": "page", "n": "22", "kind": "facing", "last": "23"}, BOX(P("wide box"))]},
                  Tr(), CFG)
    first = res.pages[0][0]
    assert box_kind(first) == TOP and first.endswith(U("#bb-#bc"))


@pytest.mark.rule("R07-031")
def test_separate_full_page_boxes_keep_their_own_numbers():
    res = run([BOX(P("box one")), {"type": "page", "n": "2"}, BOX(P("box two"))])
    got = lines(res)
    k = next(i for i, ln in enumerate(got) if ln.startswith(U("---")))
    assert got[k].endswith(U("#b")) and got[k - 2] == BOT * C and got[k + 2] == TOP * C


@pytest.mark.rule("R07-033")
@pytest.mark.rule("R07-034")
def test_box_continued_on_next_page_stays_intact_with_page_indicator_inside():
    got = lines(run([P("first page text"), BOX(P("box start"), {"type": "page", "n": "2"}, P("box end")), P("rest")]))
    k = got.index(TOP * C)
    assert got[k + 1] == U("  box start") and got[k + 2].startswith(U("---")) and got[k + 3] == U("  box end")
    assert got[k + 4] == BOT * C and got.count(TOP * C) == 1


@pytest.mark.rule("R04-011")
@pytest.mark.rule("RC-021")
@pytest.mark.rule("RC-026")
@pytest.mark.rule("RC-066")
@pytest.mark.parametrize("level", [1, 2, 3])
def test_heading_right_after_top_line_has_no_blank_before(level):
    got = lines(run([P("lead"), BOX({"type": "heading", "level": level, "text": "head"}, P("text"))]))
    k = got.index(TOP * C)
    assert got[k + 1].strip(BLANK) == U("head")


@pytest.mark.rule("RC-088")
def test_page_indicator_then_blank_then_top_line():
    got = lines(run([P("lead"), {"type": "page", "n": "2"}, BOX(P("boxed"))]))
    assert got[1].startswith(U("--")) and got[2] == "" and got[3] == TOP * C


@pytest.mark.rule("R07-009")
@pytest.mark.rule("R07-019")
@pytest.mark.rule("R07-021")
@pytest.mark.parametrize("seed", range(4))
def test_random_documents_with_box_extras(seed):
    """무작위 상자 원고(딸린 제목·캡션·색·앞 주·상자로 끊긴 단락) 60개: 예외·보존 문제·상자선 규칙 위반 없음."""
    rnd = random.Random(100 + seed)
    for k in range(60):
        body = _random_doc(rnd)
        for n in body:
            if n["type"] == "box":
                if rnd.random() < 0.3:
                    n["title"], n["title_level"] = "box head", rnd.randint(1, 3)
                if rnd.random() < 0.3:
                    n["caption"] = "source ab cd"
                if rnd.random() < 0.4:
                    n["color"] = rnd.choice(["yellow", "blue"])
                if rnd.random() < 0.2:
                    n["note"] = " ".join(["ab"] * rnd.randint(2, 30))
        if rnd.random() < 0.5:
            body += _continuity(rnd.randint(2, 200))[1:]
        if not any(n["type"] != "page" for n in body):
            continue
        cfg = config.load(overrides={"page": {"running_head": True}}) if k % 4 == 0 else CFG
        res = run(body, cfg=cfg, title="box test" if k % 2 else None)
        assert _violations(res) == [], (seed, k)
        assert [v for v in res.lint if "R07" in v] == [], (seed, k)


# ---- 상자는 가능하면 한 점자 쪽에 (R07-012, 12-29 마무리) ------------------------------------------------------

def _box_pages(res):
    """상자선이 놓인 (쪽, 종류) 목록."""
    return [(pi, box_kind(ln)) for pi, pg in enumerate(res.pages) for ln in pg if box_kind(ln)]


@pytest.mark.rule("R07-012")
def test_box_that_fits_a_fresh_page_starts_there():
    """이 쪽 남은 줄에 안 들어가고 새 쪽에는 들어가는 상자는 다음 쪽에서 시작 — 위·아래 상자선이 같은 쪽."""
    moved = 0
    for n in range(100, 200, 4):
        res = run([P("word " * n + "end"), BOX(P("alpha " * 30), P("beta " * 30))])
        (p0, k0), (p1, k1) = _box_pages(res)
        assert (k0, k1) == (TOP, BOT) and p0 == p1, n
        moved += p0 == 1
    assert moved                                                 # 쪽 끝에서는 실제로 다음 쪽으로 옮김


@pytest.mark.rule("R07-012")
def test_box_longer_than_a_page_is_not_moved():
    res = run([P("word " * 20 + "end"), BOX(*[P("alpha " * 30) for _ in range(12)])])
    assert _box_pages(res)[0][0] == 0                            # 그 자리에서 시작해 쪽을 넘김


@pytest.mark.rule("R07-012")
@pytest.mark.rule("R04-016")
def test_heading_before_a_moved_box_goes_with_it():
    for n in range(100, 200, 4):
        res = run([P("word " * n + "end"), {"type": "heading", "level": 2, "text": "about it"},
                   BOX(P("alpha " * 30), P("beta " * 30))])
        assert not [x for x in res.lint if "R04-016" in str(x)], (n, res.lint)


"""시험이 없던 「자동」·「반자동」 활용 규칙 채우기 (12-16, ROADMAP 「시험으로 확인된 규칙 수」).

규칙 하나에 시험 하나를 원칙으로, 규칙 문장(rule/NN_*.md)과 원문(통합본 §)을 그대로 옮긴다.
1차 범위 밖 블록(상자·단·차례·용어집·연습 문제)의 예외 규칙은 여기 없다 — docs/decisions.md 12-16 참고.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.check import preserve
from en_braille_formats.common import config
from en_braille_formats.layout import paginator
from en_braille_formats.model import ir
from en_braille_formats.reader import document, pdfpages
from en_braille_formats.translate import translators
from en_braille_formats.common.brf import to_unicode as U
from helpers import B, CFG, M, brf_pages, lines_of, run, x

C, N = CFG.cells_per_line, CFG.lines_per_page
FULL_PAGE = [C - 2] + [C] * (N - 2)        # 들여쓴 단락이 1~24줄을 꼭 채움 (번호 없는 원고)
RH = U(",book")

WORDS = {                                   # 사전 원문 → BRF 점자 (시험용 짧은 낱말)
    "One.": "\\e4",
    "Two.": "\\o4",
    "Three.": ",?ree4",
    "Item a": ",item a",
    "Item b": ",item b",
    "Head": ",head",
    "Sub": ",sub",
    "Part": ",part",
    "Mr. Smith: A Life": ",mr4 ,smi?3 ,a ,life",
    "THE END-GAME": ",,! ,,5d-,,game",
    "*Note.": "99,note4",
    "Curtain.": ",curta94",
    "Book Title": ",book ,title",
}
TR = translators.DictTranslator.from_brf(WORDS)


def para(text, style="indented"):
    return {"type": "para", "style": style, "text": text}


def head(level, text):
    return {"type": "heading", "level": level, "text": text}


def page(n):
    return {"type": "page", "n": n}


LIST = {"type": "list", "items": [{"text": "Item a"}, {"text": "Item b"}]}


def fmt(*body, end_statement=False):
    """IR → 사전 번역기 → 쪽. 첫 점자 쪽의 줄(BRF, 오른쪽 빈칸 제거)."""
    res = api.format_ir({"meta": {"language": "en"}, "body": list(body)}, TR, end_statement=end_statement)
    assert not res.engine_errors and not res.lint and res.preserve_ok
    return res, [ln.rstrip() for ln in brf_pages(res.pages)[0]]


# ---- 제목 앞뒤 빈 줄 (4장, 부록 C) --------------------------------------------
@pytest.mark.rule("R04-024")
@pytest.mark.rule("RC-019")
@pytest.mark.rule("RC-059")
def test_cell5_heading_blank_before_none_after():
    """§4.5.1: cell-5 제목 앞에 빈 줄 하나, 뒤에는 없음 (부록 C)."""
    _, p = fmt(para("One."), head(2, "Head"), para("Two."))
    assert p[:4] == ["  \\E4", "", "    ,HEAD", "  \\O4"]


@pytest.mark.rule("R04-033")
@pytest.mark.rule("RC-023")
@pytest.mark.rule("RC-060")
@pytest.mark.rule("R04-032")
def test_cell7_heading_blank_before_none_after_blocked_in_cell7():
    """§4.6.1~4.6.3: cell-7 제목은 cell-5와 같은 규칙, 앞 빈 줄, 7칸에 블록."""
    _, p = fmt(para("One."), head(3, "Sub"), para("Two."))
    assert p[:4] == ["  \\E4", "", "      ,SUB", "  \\O4"]


@pytest.mark.rule("R04-031")
@pytest.mark.rule("RC-022")
@pytest.mark.rule("RC-064")
@pytest.mark.rule("R04-036")
@pytest.mark.rule("RC-024")
def test_cell5_then_cell7_then_list_without_blank_lines():
    """§4.5.7·4.6.2 예외: cell-5 → cell-7 사이 빈 줄 없음. §4.6.4: cell-7 바로 다음 줄에 목록."""
    _, p = fmt(para("One."), head(2, "Head"), head(3, "Sub"), LIST, para("Two."))
    assert p[:7] == ["  \\E4", "", "    ,HEAD", "      ,SUB", ",ITEM A", ",ITEM B", ""]


@pytest.mark.rule("R04-030")
def test_equal_cell5_headings_without_blank_between():
    """§4.5.6 (통합본:2610): 같은 중요도의 cell-5 제목이 이어지면 둘 사이에 빈 줄을 두지 않는다."""
    _, p = fmt(para("One."), head(2, "Head"), head(2, "Sub"), para("Two."))
    assert p[:5] == ["  \\E4", "", "    ,HEAD", "    ,SUB", "  \\O4"]


@pytest.mark.rule("RC-028")
@pytest.mark.rule("RC-058")
@pytest.mark.rule("RC-029")
@pytest.mark.rule("RC-065")
def test_centered_headings_blank_around_none_between_related():
    """가운데 제목 앞뒤 빈 줄, 이어진(관련 있는) 가운데 제목 사이는 없음 (부록 C, Sample 1-3)."""
    _, p = fmt(para("One."), head(1, "Head"), head(1, "Part"), para("Two."))
    assert p[1] == "" and p[2].strip() == ",HEAD" and p[3].strip() == ",PART"
    assert p[4] == "" and p[5] == "  \\O4"


@pytest.mark.rule("R04-022")
def test_centered_heading_keeps_three_cells_each_side():
    """§4.4.2: 가운데 제목은 줄마다 앞뒤 빈칸이 3칸 이상 (줄을 넘기는 제목도)."""
    long = " ".join([x(8)] * 8)
    res, pages = run([B("para_indented", "one"), B("heading_center", long), B("para_indented", "two")])
    rows = [ln for ln, t in zip(brf_pages(pages)[0], res.pages[0].tags) if t == "heading_center"]
    assert len(rows) >= 2
    for ln in rows:
        body = ln.rstrip()
        assert len(body) - len(body.lstrip()) >= CFG.min_blank_before_number
        assert C - len(body) >= CFG.min_blank_before_number


# ---- 쪽 바뀜 표시와 빈 줄 (1·4장) ----------------------------------------------
@pytest.mark.rule("R04-010")
@pytest.mark.rule("RC-061")
@pytest.mark.rule("R01-103")
def test_heading_after_page_change_indicator_has_blank_before():
    """§4.3.4: 쪽 바뀜 표시 바로 뒤 제목 앞에 빈 줄. §1.11.4: 표시는 본문 한 줄 다음 2줄에 올 수 있다."""
    _, p = fmt(page("1"), para("One."), page("2"), head(2, "Head"), para("Two."))
    assert p[1] == "-" * (C - 2) + "#B"
    assert p[2:5] == ["", "    ,HEAD", "  \\O4"]


@pytest.mark.rule("R01-097")
def test_page_change_does_not_change_blank_line_rules():
    """§1.11.3 a: 표시가 있어도 빈 줄 규칙은 그대로 — 목록 뒤 빈 줄은 표시 앞, 블록 단락 앞 빈 줄은 표시 뒤."""
    _, p = fmt(page("1"), para("One."), LIST, page("2"), para("Two."))
    assert p[1:6] == ["", ",ITEM A", ",ITEM B", "", "-" * (C - 2) + "#B"]
    _, p = fmt(page("1"), para("One."), page("2"), para("Two.", "blocked"))
    assert p[1:4] == ["-" * (C - 2) + "#B", "", "\\O4"]


@pytest.mark.rule("R01-103")
def test_indicator_on_line_3_after_running_head_and_one_line():
    """§1.11.4: running head와 본문 한 줄 다음인 3줄에 표시가 올 수 있다."""
    res, pages = run([M("1"), B("para_indented", lines_of(FULL_PAGE)), M("2"), B("para_indented", "next")],
                     running_head=RH)
    assert res.pages[1].tags[:3] == ["running_head", "para_indented", "indicator"]


@pytest.mark.rule("R01-110")
def test_unnumbered_indicator_at_top_goes_on_line_2_under_running_head():
    """§1.11.6 e: 번호 없는 쪽 표시가 점자 쪽 맨 위에 오면 running head 다음 2줄, 사이 빈 줄 없음."""
    res, pages = run([B("para_indented", lines_of(FULL_PAGE[:-1] + [C])),       # 1~24줄
                      M(None, kind="unnumbered"), B("para_indented", "two")], running_head=RH)
    p = brf_pages(pages)[1]
    assert p[0].strip() == ",BOOK" and p[1] == "-" * C and p[2] == "  TWO"


# ---- running head 뒤 빈 줄 (부록 C) --------------------------------------------
@pytest.mark.rule("RC-104")
@pytest.mark.rule("RC-106")
def test_blank_between_running_head_and_heading():
    """running head와 (반복되는) 제목 사이에 빈 줄."""
    res, pages = run([B("para_indented", lines_of(FULL_PAGE)), B("heading_cell5", ",head"),
                      B("para_indented", "next")], running_head=RH)
    p = brf_pages(pages)[1]
    assert p[0].strip() == ",BOOK" and p[1] == "" and p[2] == "    ,HEAD" and p[3] == "  NEXT"


@pytest.mark.rule("RC-105")
@pytest.mark.rule("RC-075")
def test_blank_between_running_head_and_list():
    """running head 다음에 앞 빈 줄이 필요한 서식(목록)이 오면 빈 줄. 목록 뒤에도 빈 줄."""
    res, pages = run([B("para_indented", lines_of(FULL_PAGE)),
                      paginator.Block("list_item", U(",item a"), list_start=True),
                      paginator.Block("list_item", U(",item b")), B("para_indented", "next")], running_head=RH)
    p = brf_pages(pages)[1]
    assert p[:6] == [p[0], "", ",ITEM A", ",ITEM B", "", "  NEXT"]


# ---- 종결선·권 끝 문구 (1장) ------------------------------------------------------
@pytest.mark.rule("R01-028")
def test_new_item_after_termination_line_moves_when_no_room():
    """§1.5: 종결선 아래에 다음 제목과 본문 첫 줄이 들어갈 자리가 없으면 다음 쪽에서 시작."""
    res, pages = run([B("para_indented", lines_of(FULL_PAGE[:-2])),           # 1~22줄
                      paginator.Block("termination", paginator.TERMINATION),     # 23줄
                      B("heading_center", ",head"), B("para_indented", "next")])
    assert "heading_center" not in res.pages[0].tags
    p = brf_pages(pages)[1]
    assert p[0].strip() == ",HEAD" and p[1] == "" and p[2] == "  NEXT"


@pytest.mark.rule("R01-049")
def test_end_statement_on_last_page_after_special_format():
    """§1.6.5 g: 특수한 서식(목록)으로 끝나도 권 끝 문구는 마지막 쪽에."""
    res, p = fmt(para("One."), LIST, end_statement=True)
    assert len(res.pages) == 1
    rows = [ln.strip() for ln in brf_pages(res.pages)[-1]]
    end = rows.index(next(r for r in rows if "VOLUME" in r))
    assert rows[end - 1] == "" and rows[end - 2] == ",ITEM B"         # 목록 뒤 빈 줄 다음


# ---- 쪽 번호 (1장) -------------------------------------------------------------
@pytest.mark.rule("R01-122")
def test_letter_number_page_number_at_right_margin():
    """§1.13.1 a: 글자·숫자 조합 쪽 번호(S1)는 1줄 오른쪽 끝."""
    _, pages = run([M("S1"), B("para_indented", "one")])
    first = brf_pages(pages)[0][0]
    assert first.endswith(",S#A") and len(first) == C


@pytest.mark.rule("R01-123")
def test_page_numbers_follow_print_order_with_continuation_letters():
    """§1.13.1 b: 쪽 번호 순서는 인쇄를 따르고, 이어지는 점자 쪽에는 a·b."""
    res, pages = run([M("7"), B("para_indented", lines_of([C - 6] + [C] * 50)), M("8"), B("para_indented", "two")])
    labels = [brf_pages(pages)[k][0].split()[-1] for k in range(len(pages))]
    assert labels[:3] == ["#G", "A#G", "B#G"]
    assert any(ln.endswith("#H") for ln in brf_pages(pages)[-1])


# ---- 각주 (16장) --------------------------------------------------------------
@pytest.mark.rule("R16-054")
def test_long_footnote_ends_before_page_change_indicator():
    """§16.7.6: 점자 쪽을 넘는 각주도 시작한 원본 쪽 안(쪽 바뀜 표시 앞)에서 끝낸다."""
    res, pages = run([M("1"), B("para_indented", lines_of([C - 6] + [C] * 18)),
                      B("footnote", lines_of([C] * 12)), M("2"), B("para_indented", "two")])
    tags = [t for pg in res.pages for t in pg.tags]
    ind = tags.index("indicator")
    assert "footnote" in tags[:ind] and "footnote" not in tags[ind:]
    assert preserve.check(res.blocks, pages, res.placements) == []


# ---- 인쇄본 그대로 (1·4장): 엔진은 점자를 바꾸거나 순서를 바꾸지 않는다 -----------------
@pytest.mark.rule("R01-004")
@pytest.mark.rule("R01-008")
@pytest.mark.rule("R01-078")
def test_text_kept_word_for_word_and_in_order():
    """§1.1.4·1.1.8·1.9.1: 본문을 편집하지 않고 낱말·순서·대소문자를 그대로 — 번역기 점자를 그대로 이어 놓음."""
    res, p = fmt(para("Three."), para("One."), para("Two."))
    assert p[:3] == ["  ,?REE4", "  \\E4", "  \\O4"]


@pytest.mark.rule("R01-066")
@pytest.mark.rule("R04-013")
@pytest.mark.rule("R04-015")
def test_heading_capitals_and_punctuation_follow_print():
    """§1.8.1 b·4.3.7·4.3.8: 제목의 대소문자·쌍점·하이픈은 인쇄(번역기 점자) 그대로."""
    _, p = fmt(para("One."), head(1, "THE END-GAME"), head(2, "Mr. Smith: A Life"), para("Two."))
    assert "    ,MR4 ,SMI?3 ,A ,LIFE" in p
    assert any(ln.strip() == ",,! ,,5D-,,GAME" for ln in p)


@pytest.mark.rule("R01-075")
def test_running_head_capitals_follow_print():
    """§1.8.2 d: running head의 대소문자는 인쇄 그대로 (주어진 점자를 바꾸지 않음)."""
    rh = U(",,book ,one")
    res, pages = run([B("para_indented", lines_of(FULL_PAGE + [C]))], running_head=rh)
    assert brf_pages(pages)[1][0].strip() == ",,BOOK ,ONE"


# =============================================================================
# 「반자동」 규칙: 엔진이 처리하고 사람이 확인하는 곳 (12-16)
# =============================================================================
LONG = " ".join(["One."] * 400)
TR_LONG = translators.DictTranslator.from_brf({**WORDS, LONG: " ".join(["\\e4"] * 400)})


# ---- 기관이 정하는 항목 (부록 B): 설정으로 바꿀 수 있다 -------------------------------
@pytest.mark.rule("RB-003")
def test_page_size_and_line_length_come_from_config():
    """§1.7.1: 기관이 쪽 크기·줄 길이를 정할 수 있다 — 설정 값대로 채움 (줄 간격 2배는 1차에 없음, decisions 12-16)."""
    over = {"page": {"cells_per_line": 32, "lines_per_page": 20}}
    res = api.format_ir({"meta": {"language": "en"}, "body": [para(LONG)]}, TR_LONG, overrides=over,
                        end_statement=False)
    assert not res.engine_errors and not res.lint and res.preserve_ok
    assert len(res.pages) > 1 and all(len(p) == 20 for p in res.pages)
    assert max(len(ln) for p in res.pages for ln in p) <= 32


@pytest.mark.rule("RB-004")
@pytest.mark.rule("R01-074")
def test_running_head_is_an_option_made_from_the_title():
    """§1.8.2: running head는 기관이 정함(기본 끔). 켜면 표제지 제목으로 만든다(§1.8.2 c)."""
    data = {"meta": {"language": "en", "title": "Book Title"}, "body": [para(LONG)]}
    off = api.format_ir(data, TR_LONG, end_statement=False)
    on = api.format_ir(data, TR_LONG, overrides={"page": {"running_head": True}}, end_statement=False)
    assert brf_pages(off.pages)[1][0].strip() != ",BOOK ,TITLE"
    assert brf_pages(on.pages)[1][0].strip() == ",BOOK ,TITLE"


@pytest.mark.rule("RB-030")
def test_breaking_after_hyphen_is_an_option():
    """§1.10.1: 하이픈 복합어를 하이픈 뒤에서 나눌지는 기관이 정함 — 설정 hyphen_break(기본 끔)."""
    words = [B("para_blocked", x(C - 6) + " well-known")]
    _, off = run(words)
    _, on = run(words, cfg=config.load(overrides={"page": {"hyphen_break": True}}))
    assert brf_pages(off)[0][1] == "WELL-KNOWN"
    assert brf_pages(on)[0][0].endswith("WELL-") and brf_pages(on)[0][1] == "KNOWN"


# ---- 권 끝 문구 ------------------------------------------------------------------
@pytest.mark.rule("R01-050")
def test_end_statement_follows_closing_words_of_the_volume():
    """§1.6.5 h: "Curtain Falling" 같은 문구가 권의 마지막 글이면 권 끝 문구를 그 뒤에 둔다."""
    res, p = fmt(para("One."), para("Curtain."), end_statement=True)
    rows = [r for r in p if r]
    assert rows[1] == "  ,CURTA94" and "VOLUME" in rows[2]


# ---- 원고 읽기 (4-1) -------------------------------------------------------------
def _text(t, level=None, bold=False):
    return ("text", (t, 12, bold, False), level)


def _info(*paras):
    return document.DocxInfo(paras=[document.ParaInfo(document.norm_key(t), ind, lst) for t, ind, lst in paras])


@pytest.mark.rule("R01-083")
def test_numbered_paragraphs_that_are_not_lists_keep_print_indent():
    """§1.9.4: 목록이 아닌 번호 붙은 문단은 인쇄처럼 들여쓰거나 들여쓰지 않는다 — 번호 글은 그대로."""
    src = {"items": [_text("1. Mix the flour."), _text("2. Add the water.")]}
    res = document.build_ir(src, _info(("1. Mix the flour.", False, False), ("2. Add the water.", True, False)))
    assert [(n["type"], n.get("style"), n.get("text")) for n in res["body"][1:]] == [
        ("para", "blocked", "1. Mix the flour."), ("para", "indented", "2. Add the water.")]


@pytest.mark.rule("R04-002")
@pytest.mark.rule("R04-014")
def test_same_print_heading_level_same_braille_heading_and_bold_ignored():
    """§4.1.1: 비슷한 인쇄 제목은 같은 수준으로. §4.3.7: 제목의 글꼴(굵게)은 무시."""
    src = {"items": [_text("Head", 2, bold=True), _text("One."), _text("Sub", 2), _text("Two.")]}
    data = document.build_ir(src)
    heads = [n for n in data["body"] if n["type"] == "heading"]
    assert heads == [{"type": "heading", "level": 2, "text": "Head"}, {"type": "heading", "level": 2, "text": "Sub"}]
    res = api.format_ir(data, TR, end_statement=False)
    rows = [ln.rstrip() for ln in brf_pages(res.pages)[0]]
    assert rows[0].split()[0] == ",HEAD" and rows[0].startswith("    ") and "    ,SUB" in rows   # 1줄은 쪽 번호와 함께


# ---- 원본 쪽 번호 (4-2) ----------------------------------------------------------
def _doc(*texts, first="1"):
    return {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": first}] + [{"type": "para", "text": t} for t in texts]}


@pytest.mark.rule("R01-104")
def test_page_number_hidden_by_picture_is_still_given():
    """§1.11.5 a: 그림이 번호를 가려 보이지 않는 쪽도 암시된 번호를 넣는다 (앞뒤 인쇄 번호로 셈)."""
    pdf = ["Head line\n12\nText on twelve.", "Head line\n\nText on thirteen.", "Head line\n14\nText on fourteen."]
    res, _ = pdfpages.place_pages(_doc("Text on twelve.", "Text on thirteen.", "Text on fourteen."), pdf)
    assert [n["n"] for n in res["body"] if n["type"] == "page"] == ["12", "13", "14"]
    ir.validate(res)


@pytest.mark.rule("R01-105")
def test_unprinted_numbers_before_first_printed_number_are_implied():
    """§1.11.5 b: 번호가 1이 아닌 수로 시작하면 앞쪽 번호는 암시된 것 — 인쇄에 없어도 넣는다."""
    pdf = ["Head line\n\nFront words here.", "Head line\n3\nBody text on three."]
    res, _ = pdfpages.place_pages(_doc("Front words here.", "Body text on three."), pdf)
    assert [n["n"] for n in res["body"] if n["type"] == "page"] == ["2", "3"]


# ---- 제목의 각주 (4·16장) --------------------------------------------------------
@pytest.mark.rule("R04-053")
def test_note_on_a_heading_follows_footnote_format():
    """§4.11: 제목에 붙은 주도 16장대로 — 원본 쪽 끝, 구분선 뒤 1-3, FOOTNOTE_PLACED."""
    res, p = fmt(page("1"), para("One."), head(2, "Head"), {"type": "footnote", "mark": "*", "text": "Note."},
                 para("Two."), page("2"), para("Three."))
    ind = next(i for i, r in enumerate(p) if r.startswith("-" * 10))
    sep = p.index('"333333')
    assert sep < ind and p[sep + 1] == "99,NOTE4"                       # 표시 앞 빈 줄은 RC-087
    assert "FOOTNOTE_PLACED" in [a.code for a in res.findings]


# ---- 쪽 바뀜 표시 (부록 C) ---------------------------------------------------------
@pytest.mark.rule("RC-084")
def test_blank_between_displayed_material_and_page_change_indicator():
    """표시 자료(목록) 뒤에 쪽 바뀜 표시가 오면 그 사이에 빈 줄."""
    _, p = fmt(page("1"), para("One."), LIST, page("2"), para("Two."))
    ind = next(i for i, r in enumerate(p) if r.startswith("-" * 10))
    assert p[ind - 1] == "" and p[ind - 2] == ",ITEM B"

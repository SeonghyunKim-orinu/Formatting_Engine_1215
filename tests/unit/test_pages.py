"""쪽 채우기·쪽 틀 단위 시험 (할 일 3-1~3-6).

3-1 쪽 채우기 · 3-2 쪽 틀(서명 줄, running head) · 3-3 쪽 바뀜 표시 · 3-4 번호 없는 쪽·결합 번호 ·
3-5 각주 · 3-6 권 끝 문구. 칸 수·줄 수는 설정 값(CFG)으로 계산한다.
"""
import pytest

from en_braille_formats.check import lint, preserve
from en_braille_formats.common import config
from en_braille_formats.layout import frame, paginator
from en_braille_formats.common.alerts import Alerts
from en_braille_formats.common.brf import to_unicode as U
from helpers import B, CFG, M, brf_pages, lines_of, run, x

N, C, MB = CFG.lines_per_page, CFG.cells_per_line, CFG.min_blank_before_number
FULL_PAGE = [C - 2] + [C] * (N - 2)       # 들여쓴 단락이 1~24줄을 꼭 채움 (번호 없는 원고)


def tail(line, label):
    """줄 끝 번호 앞 빈칸이 MB칸 이상이고 번호로 끝나는지."""
    return line.endswith(" " * MB + label)


# ---- 3-1 쪽 채우기 ---------------------------------------------------------
@pytest.mark.rule("R01-136")
@pytest.mark.rule("R01-140")
def test_empty_document_still_makes_page_1():
    res, pages = run([])
    assert len(pages) == 1
    assert pages[0][-1].strip("⠀") == U("#a")


@pytest.mark.rule("R01-051")
@pytest.mark.rule("R01-137")
@pytest.mark.rule("R01-141")
@pytest.mark.rule("R01-143")
def test_long_paragraph_fills_pages_in_order():
    res, pages = run([B("para_indented", lines_of([C - 2] + [C] * 60))])
    assert len(pages) == 3
    for k, p in enumerate(brf_pages(pages), start=1):
        assert len(p) <= N
        assert all(len(ln) <= C for ln in p)
        assert tail(p[N - 1], "#" + "abc"[k - 1].upper())       # 25줄 오른쪽 끝, 앞 빈칸 3칸 이상


@pytest.mark.rule("R01-094")
@pytest.mark.rule("R01-111")
@pytest.mark.rule("R01-112")
def test_print_page_number_on_line_1_and_continuation_letter():
    res, pages = run([M("5"), B("para_indented", lines_of([C - 2 - 5] + [C] * 30))])
    p = brf_pages(pages)
    assert tail(p[0][0], "#E")
    assert tail(p[1][0], "A#E")


# ---- 3-2 쪽 틀: 서명 줄과 running head ------------------------------------
@pytest.mark.rule("R01-064")
@pytest.mark.rule("R01-065")
@pytest.mark.rule("R01-067")
@pytest.mark.rule("R01-068")
@pytest.mark.rule("R01-069")
def test_title_line_centered_with_print_number_then_blank():
    res, pages = run([M("1"), B("para_indented", "text")], title=U(",my ,book"))
    p = brf_pages(pages)[0]
    t = ",MY ,BOOK"
    pad = (C - len(t)) // 2
    assert p[0].startswith(" " * pad + t) and pad >= MB
    assert tail(p[0], "#A")
    assert p[1] == "" and p[2] == "  TEXT"


@pytest.mark.rule("R01-070")
@pytest.mark.rule("R01-071")
@pytest.mark.rule("R01-072")
def test_running_head_on_every_page_but_first_body_page():
    rh = U(",book")
    res, pages = run([B("para_indented", lines_of([C - 2] + [C] * 30))], running_head=rh)
    p = brf_pages(pages)
    assert p[0][0].startswith("  X")                                  # 본문 1쪽은 running head 없음
    pad = (C - len(",BOOK")) // 2
    assert p[1][0] == " " * pad + ",BOOK"                             # 1줄 가운데
    assert p[1][1].startswith("X")                                    # 바로 본문, 빈 줄 없음


@pytest.mark.rule("R01-073")
def test_running_head_too_long_asks():
    cfg = CFG
    res = paginator.fill([B("para_indented", lines_of([C - 2] + [C] * 30))], cfg, running_head=U(x(C)))
    alerts = Alerts()
    frame.apply(res.pages[1], cfg, U(x(C)), alerts)
    assert alerts.codes() == ["RUNNING_HEAD_TOO_LONG"]


# ---- 3-3 쪽 바뀜 표시 ------------------------------------------------------
@pytest.mark.rule("R01-095")
@pytest.mark.rule("R01-096")
def test_indicator_line_fills_from_left_margin_to_number():
    res, pages = run([M("1"), B("para_indented", "one"), M("2"), B("para_indented", "two")])
    p = brf_pages(pages)[0]
    assert p[1] == "-" * (C - 2) + "#B"
    assert p[2] == "  TWO"


@pytest.mark.rule("R01-098")
@pytest.mark.rule("R08-013")
@pytest.mark.rule("RC-083")
def test_blank_before_indicator_after_list():
    res, pages = run([M("1"), B("list_item", "item"), M("2"), B("para_indented", "two")])
    p = brf_pages(pages)[0]
    assert p[0].startswith("ITEM") and p[1] == "" and p[2].startswith("---")
    assert p[3] == "  TWO"


@pytest.mark.rule("R01-099")
@pytest.mark.rule("R08-012")
@pytest.mark.rule("RC-086")
def test_blank_after_indicator_before_list_or_heading():
    for nxt, text in ((B("list_item", "item"), "ITEM"), (B("heading_center", "head"), "HEAD")):
        res, pages = run([M("1"), B("para_indented", "one"), M("2"), nxt, B("para_indented", "two")])
        p = brf_pages(pages)[0]
        assert p[1].startswith("---") and p[2] == "" and p[3].strip() == text


@pytest.mark.rule("R01-100")
@pytest.mark.rule("R08-014")
@pytest.mark.rule("RC-082")
def test_blank_only_after_indicator_when_both_need_it():
    res, pages = run([M("1"), B("list_item", "a"), M("2"), B("heading_center", "head"),
                      B("para_indented", "two")])          # RC-082: 목록 끝 뒤 가운데 제목
    p = brf_pages(pages)[0]
    assert p[0].startswith("A")
    assert p[1] == "-" * (C - 2) + "#B" and p[2] == "" and p[3].strip() == "HEAD"


@pytest.mark.rule("R01-102")
@pytest.mark.rule("R01-094")
def test_no_room_for_indicator_and_one_line_starts_new_print_page_on_next_braille_page():
    res, pages = run([M("1"), B("para_indented", lines_of([C - 2 - 5] + [C] * (N - 2))),   # 1~24줄
                      M("2"), B("para_indented", "two")])
    p = brf_pages(pages)
    assert not any(ln.startswith("---") for ln in p[0])
    assert tail(p[1][0], "#B") and p[1][0].startswith("  TWO")


# ---- 3-4 번호 없는 쪽, 결합 번호 ------------------------------------------
@pytest.mark.rule("R01-106")
@pytest.mark.rule("R01-107")
def test_unnumbered_page_is_full_line_of_dots_3_6():
    res, pages = run([B("para_indented", "one"), M(None, kind="unnumbered"), B("para_indented", "two")])
    p = brf_pages(pages)[0]
    assert p[1] == "-" * C and p[2] == "  TWO"
    assert tail(p[N - 1], "#A")


@pytest.mark.rule("R01-108")
@pytest.mark.rule("R01-109")
def test_unnumbered_indicator_on_line_25_moves_to_next_page_line_1():
    res, pages = run([B("para_indented", lines_of(FULL_PAGE)),                # 1~24줄
                      M(None, kind="unnumbered"), B("para_indented", "two")])
    p = brf_pages(pages)
    assert p[0][N - 1].strip() == "#A"
    assert p[1][0] == "-" * C and p[1][1] == "  TWO"


@pytest.mark.rule("R01-116")
@pytest.mark.rule("R01-118")
def test_combined_number_then_continuation_uses_actual_page():
    res, pages = run([M("25", "29", "combined"), B("para_indented", lines_of([C - 2 - 10] + [C] * 30))])
    p = brf_pages(pages)
    assert tail(p[0][0], "#BE-#BI")
    assert tail(p[1][0], "A#BI")


@pytest.mark.rule("R01-120")
@pytest.mark.rule("R01-121")
def test_facing_pages_keep_combined_number_on_continuation():
    res, pages = run([M("44", "45", "facing"), B("para_indented", lines_of([C - 2 - 10] + [C] * 30))])
    p = brf_pages(pages)
    assert tail(p[0][0], "#DD-#DE")
    assert tail(p[1][0], "A#DD-#DE")


# ---- 3-5 각주 --------------------------------------------------------------
@pytest.mark.rule("R16-012")
@pytest.mark.rule("R16-013")
@pytest.mark.rule("R16-015")
@pytest.mark.rule("R16-021")
def test_footnote_at_end_of_print_page_with_separator():
    alerts = Alerts()
    res, pages = run([M("1"), B("para_indented", "one"),
                      B("footnote", "9note", footnote_paras=(U("more"),)),
                      B("para_indented", "two"), M("2"), B("para_indented", "three")], alerts=alerts)
    p = brf_pages(pages)[0]
    # 표시 뒤 단락(3칸)이 주의 이월 칸(3칸)과 같은 칸에서 시작하므로 표시 앞 빈 줄 (RC-087, 12-15 검토 G4)
    assert p[:7] == [p[0], "  TWO", '"333333', "9NOTE", "    MORE", "", "-" * (C - 2) + "#B"]
    assert p[0].startswith("  ONE")
    assert alerts.codes() == ["FOOTNOTE_PLACED"]


@pytest.mark.rule("R16-021")
def test_footnote_runover_cell_3():
    res, pages = run([B("para_indented", "one"), B("footnote", lines_of([C, C - 2]))])
    p = brf_pages(pages)[0]
    assert p[2] == x(C).upper() and p[3] == "  " + x(C - 2).upper()


@pytest.mark.rule("R16-014")
def test_footnote_separator_never_on_last_line():
    res, pages = run([B("para_indented", lines_of(FULL_PAGE)), B("footnote", "9note")])
    p = brf_pages(pages)
    assert p[0][N - 1].strip() == "#A"
    assert p[1][:2] == ['"333333', "9NOTE"]


# ---- 3-6 권 끝 문구 --------------------------------------------------------
END = "@.<,5D ( ,VOLUME #A@.>"


def ended(caps):
    res, pages = run([B("para_indented", lines_of(caps))], end_statement_braille=paginator.end_statement(CFG))
    return brf_pages(pages)


@pytest.mark.rule("R01-042")
@pytest.mark.rule("R01-043")
@pytest.mark.rule("R01-045")
def test_end_statement_after_one_blank_centered():
    p = ended([C - 2])[0]
    pad = (C - len(END)) // 2
    assert p[1] == "" and p[2] == " " * pad + END


@pytest.mark.rule("R01-044")
def test_the_end_by_setting():
    cfg = config.load(overrides={"volume": {"end_statement": "the_end"}})
    res, pages = run([B("para_indented", "one")], cfg=cfg, end_statement_braille=paginator.end_statement(cfg))
    assert brf_pages(pages)[0][2].strip() == "@.<,! ,5D@.>"


@pytest.mark.rule("R01-046")
@pytest.mark.rule("RC-049")
def test_text_ending_on_line_24_puts_statement_on_line_25_without_blank():
    p = ended(FULL_PAGE)
    assert len(p) == 1
    assert p[0][N - 1].strip().startswith(END) and tail(p[0][N - 1], "#A")


@pytest.mark.rule("R01-047")
def test_text_ending_on_line_25_shares_line_with_3_blanks():
    p = ended(FULL_PAGE + [5])
    assert len(p) == 1
    assert p[0][N - 1].startswith("XXXXX" + " " * MB + END)


@pytest.mark.rule("R01-048")
def test_no_room_on_line_25_carries_one_text_line_to_next_page():
    p = ended(FULL_PAGE + [20])
    assert len(p) == 2
    assert p[0][N - 1].strip() == "#A"
    assert p[1][0] == x(20).upper() and p[1][1] == ""
    assert p[1][2].strip() == END


# ---- 5-2 running head 뒤 제목 (R04-007, R01-072) ---------------------------
@pytest.mark.rule("R04-007")
@pytest.mark.rule("R01-072")
def test_heading_after_running_head_goes_on_line_3():
    rh = U(",book")
    items = [B("para_indented", lines_of(FULL_PAGE[:-1] + [C - 5])),          # 1쪽 1~24줄
             B("heading_center", ",head"), B("para_indented", "text")]
    res, pages = run(items, running_head=rh)
    p = brf_pages(pages)
    assert p[1][0].strip() == ",BOOK" and p[1][1] == "" and p[1][2].strip() == ",HEAD"


@pytest.mark.rule("R01-072")
def test_no_blank_after_running_head_before_plain_paragraph():
    rh = U(",book")
    items = [B("para_indented", lines_of(FULL_PAGE + [C])), B("para_indented", "next")]
    res, pages = run(items, running_head=rh)
    p = brf_pages(pages)
    assert p[1][0].strip() == ",BOOK" and p[1][1] == "X" * C and p[1][2] == "  NEXT"


@pytest.mark.rule("R01-048")
@pytest.mark.rule("R04-016")
def test_heading_above_carried_line_moves_with_it():
    """권 끝 문구 때문에 25줄을 다음 쪽으로 넘길 때, 바로 위 제목도 함께 넘긴다 — 제목만 쪽 끝에 남지 않게
    (무작위 원고 seed 1027: 제목 뒤 종결선으로 끝나는 원고, 12-15 검토 「남은 것」①)."""
    items = [B("para_indented", lines_of(FULL_PAGE[:-3])),             # 1~22줄
             B("heading_center", "head"),                              # 23줄 빈 줄, 24줄 제목
             paginator.Block("termination", paginator.TERMINATION)]    # 25줄 종결선
    res, pages = run(items, end_statement_braille=paginator.end_statement(CFG))
    assert "heading_center" not in res.pages[0].tags
    assert lint.check_headings([], [p.tags for p in res.pages]) == []
    p = brf_pages(pages)
    assert p[1][0].strip() == "HEAD" and p[1][-1].strip() == "#B"
    assert any(ln.strip() == END for ln in p[1])


@pytest.mark.rule("R01-048")
@pytest.mark.rule("R04-016")
def test_two_line_heading_carried_keeps_braille():
    """두 줄 제목을 함께 넘겨도 줄 사이 빈칸을 잃지 않음 (점자 보존, 계획서 6.3)."""
    words = " ".join(["ABCDEFGH"] * 6)                                # 가운데 한 줄에 안 들어가는 제목
    items = [B("para_indented", lines_of(FULL_PAGE[:-4])),             # 1~21줄
             B("heading_center", words),                               # 22줄 빈 줄, 23~24줄 제목
             paginator.Block("termination", paginator.TERMINATION)]    # 25줄 종결선
    res, pages = run(items, end_statement_braille=paginator.end_statement(CFG))
    assert not any(t.startswith("heading") for t in res.pages[0].tags)
    assert res.pages[1].tags.count("heading_center") == 2
    assert preserve.check(res.blocks, pages, res.placements) == []
    assert lint.check_headings([], [p.tags for p in res.pages]) == []

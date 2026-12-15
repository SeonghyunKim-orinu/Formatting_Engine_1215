"""쪽 채우기 단위 시험 (할 일 1-7, 3-1, 3-3~3-6)."""
import pytest

from helpers import B, CFG, M, brf_pages, lines_of, run, x


# ---- 1-7 쪽 첫머리 빈 줄 (R01-158, Sample 1-1·1-3) -------------------------
@pytest.mark.rule("R01-158")
def test_r01_158_list_ending_on_line_24_carries_blank_to_next_page():
    items = [B("para_indented", lines_of([38] + [40] * 20)),          # 1~21줄, 22줄은 목록 앞 빈 줄
             B("list_item", "item one"), B("list_item", "item two"),   # 23·24줄
             B("para_indented", "after")]
    _, pages = run(items)
    p = brf_pages(pages)
    assert p[0][22:24] == ["ITEM ONE", "ITEM TWO"]
    assert p[0][24].strip(" ") == "#A"                                  # 25줄은 비움(번호만)
    assert p[1][0] == "" and p[1][1] == "  AFTER"                       # 다음 쪽 1줄이 빈 줄


@pytest.mark.rule("R01-158")
def test_list_ending_on_line_23_keeps_blank_on_line_24():
    items = [B("para_indented", lines_of([38] + [40] * 19)),          # 1~20줄, 21줄은 목록 앞 빈 줄
             B("list_item", "item one"), B("list_item", "item two"),   # 22·23줄
             B("para_indented", "after")]
    _, pages = run(items)
    p = brf_pages(pages)
    assert p[0][23] == ""                                               # 24줄 빈 줄
    assert p[0][24].startswith("  AFTER")                               # 25줄에 본문


@pytest.mark.rule("R01-081")
def test_no_blank_before_block_at_top_of_page():
    items = [B("para_indented", lines_of([38] + [40] * 23 + [35])),   # 1쪽을 꼭 채움
             B("para_blocked", "blocked")]
    _, pages = run(items)
    assert brf_pages(pages)[1][0] == "BLOCKED"                          # 2쪽 1줄, 앞 빈 줄 없음


@pytest.mark.rule("R04-006")
def test_heading_may_start_on_line_1_without_running_head():
    items = [B("heading_center", ",title"), B("para_indented", "text")]
    _, pages = run(items)
    p = brf_pages(pages)
    assert p[0][0].strip() == ",TITLE" and p[0][1] == "" and p[0][2] == "  TEXT"

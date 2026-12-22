"""12-15 전체 검토에서 찾은 문제(ROADMAP 「검토에서 나온 고칠 점」 G1~G6·G8)의 재현 시험.

고치기 전에 먼저 실패하는 것을 확인하고 고친다(시험 먼저).
"""
import pytest

from en_braille_formats import api
from en_braille_formats.check import lint
from en_braille_formats.common import config
from en_braille_formats.layout import numbers
from en_braille_formats.model import ir
from en_braille_formats.common.brf import BLANK, to_unicode as U
from helpers import B, CFG, M, lines_of, run

N, C = CFG.lines_per_page, CFG.cells_per_line
IND = "⠤"


class Tr:
    """원문 낱말(a~z) → 같은 글자의 점자. 낱말 사이 빈칸은 U+2800."""

    def translate(self, texts):
        return [BLANK.join(U(w) for w in t.lower().split()) for t in texts]


def _ir(body, **meta):
    return {"meta": {"language": "en", "title": None, "running_head": None, **meta}, "body": body}


def _indicator_lines(page):
    return [i for i, ln in enumerate(page) if ln.startswith(IND * 3)]


# ---- G1: 무작위 원고의 R04-016 17건 ------------------------------------------------------------
# 다시 보니 엔진 문제가 아니라 「제목 뒤에 본문이 없고 각주·다른 제목만 있는 원고」였다(seed 155·200).
# lint가 다음 쪽의 각주 줄을 「뒤에 본문이 있음」으로 세어 잘못 잡았다 → lint를 고친다.
def test_g1_lint_does_not_count_footnote_lines_as_later_body():
    page1 = ["para_indented"] * 23 + ["blank", "heading_cell5"]
    page2 = ["separator", "footnote"] + [""] * 23
    assert lint.check_headings([], [page1, page2]) == []


@pytest.mark.rule("R04-016")
@pytest.mark.rule("R16-012")
def test_g1_heading_counts_footnotes_flushed_at_page_change():
    """(확인용) 각주가 쪽 바뀜 전에 놓여도 제목은 본문과 같은 쪽에 남는다 — 지금도 통과."""
    items = [B("para_indented", lines_of([C - 2] + [C] * 21)),          # 1~22줄
             B("heading_cell5", ",head"),                                # 23줄 빈 줄 + 24줄 제목
             B("footnote", lines_of([C, C])),                            # 원본 쪽 끝에 놓일 각주 2줄
             M("2"), B("para_indented", "text")]
    res, _ = run(items)
    assert lint.check_headings([], [p.tags for p in res.pages]) == []
    assert "heading_cell5" not in res.pages[0].tags                     # 제목은 다음 쪽으로


# ---- G2: 본문 없는 원본 쪽은 다음 쪽과 결합 번호로 (R01-119) ----------------------------------
@pytest.mark.rule("R01-119")
def test_g2_empty_print_pages_at_top_become_combined_number():
    res, pages = run([M("1"), M("2"), M("3"), B("para_indented", "text")])
    assert res.pages[0].print_label == numbers.print_label("1", "3")


@pytest.mark.rule("R01-119")
def test_g2_empty_print_page_mid_page_gives_one_indicator():
    res, pages = run([M("1"), B("para_indented", "one"), M("2"), M("3"), B("para_indented", "two")])
    ind = _indicator_lines(pages[0])
    assert len(ind) == 1
    assert pages[0][ind[0]].endswith(numbers.print_label("2", "3"))


@pytest.mark.rule("R01-115")
def test_g2_different_numbering_systems_are_not_combined():
    res, pages = run([M("1"), B("para_indented", "one"), M("ix"), M("1"), B("para_indented", "two")])
    assert not any(ln.endswith(numbers.print_label("ix", "1")) for ln in pages[0])


# ---- G3: 목록 뒤 각주 구분선 앞 빈 줄 (RC-081, R16-015) --------------------------------------
@pytest.mark.rule("RC-081")
@pytest.mark.rule("R16-015")
def test_g3_blank_line_before_separator_after_list():
    res, pages = run([M("1"), B("footnote", "note"), B("list_item", "aa"), B("list_item", "bb"),
                      M("2"), B("para_indented", "text")])
    sep = res.pages[0].tags.index("separator")
    assert res.pages[0].tags[sep - 1] == "blank"


@pytest.mark.rule("R16-015")
def test_g3_no_blank_before_separator_after_paragraph():
    res, pages = run([M("1"), B("para_indented", "one"), B("footnote", "note"),
                      M("2"), B("para_indented", "two")])
    sep = res.pages[0].tags.index("separator")
    assert res.pages[0].tags[sep - 1] != "blank"


# ---- G4: 각주 이월 칸과 같은 칸에서 시작하는 본문이 표시 뒤에 오면 표시 앞 빈 줄 (RC-087) --------
@pytest.mark.rule("RC-087")
def test_g4_blank_before_indicator_after_note_when_text_starts_in_note_runover_cell():
    res, pages = run([M("1"), B("para_indented", "one"), B("footnote", lines_of([C, 6])),
                      M("2"), B("para_indented", "two")])
    ind = _indicator_lines(pages[0])[0]
    assert res.pages[0].tags[ind - 1] == "blank"


@pytest.mark.rule("RC-087")
def test_g4_no_blank_when_text_after_indicator_starts_in_other_cell():
    res, pages = run([M("1"), B("para_indented", "one"), B("footnote", lines_of([C, 6])),
                      M("2"), B("para_blocked", "two")])
    ind = _indicator_lines(pages[0])[0]
    assert res.pages[0].tags[ind - 1] != "blank"


# ---- G5: 서로 다른 목록 사이 빈 줄 (R08-011) ----------------------------------------------------
@pytest.mark.rule("R08-011")
def test_g5_two_lists_in_a_row_are_separated_by_blank_line():
    body = [{"type": "page", "n": "1"},
            {"type": "list", "items": [{"text": "aa"}, {"text": "bb"}]},
            {"type": "list", "items": [{"text": "cc"}]},
            {"type": "para", "text": "dd"}]
    res = api.format_ir(_ir(body), Tr(), end_statement=False)
    lines = [ln for ln in res.pages[0]]
    i_bb = next(i for i, ln in enumerate(lines) if ln.startswith(U("bb")))
    i_cc = next(i for i, ln in enumerate(lines) if ln.startswith(U("cc")))
    assert i_cc == i_bb + 2 and lines[i_bb + 1] == ""


@pytest.mark.rule("R08-009")
def test_g5_items_of_one_list_stay_together():
    body = [{"type": "page", "n": "1"}, {"type": "list", "items": [{"text": "aa"}, {"text": "bb"}]}]
    res = api.format_ir(_ir(body), Tr(), end_statement=False)
    lines = res.pages[0]
    i_aa = next(i for i, ln in enumerate(lines) if ln.startswith(U("aa")))
    assert lines[i_aa + 1].startswith(U("bb"))


# ---- G6: 로마 숫자와 아라비아 숫자는 결합하지 않음 (R01-115) --------------------------------------
@pytest.mark.rule("R01-115")
def test_g6_ir_rejects_roman_arabic_combined_page():
    with pytest.raises(ir.IRError, match="R01-115"):
        ir.validate(_ir([{"type": "page", "n": "xii", "last": "1", "kind": "combined"}]))


@pytest.mark.rule("R01-115")
def test_g6_ir_accepts_same_system_combined_page():
    ir.validate(_ir([{"type": "page", "n": "xii", "last": "xiv", "kind": "combined"}]))
    ir.validate(_ir([{"type": "page", "n": "25", "last": "29", "kind": "combined"}]))


# ---- G8: 엔진 안의 오류는 engine_errors로, 빈 본문과 잘못된 설정은 알림 --------------------------
def test_g8_internal_error_goes_to_engine_errors():
    # 아주 좁은 지면(12칸×4줄)에서 이어지는 쪽 1줄에 각주 구분선과 원본 쪽 번호가 함께 들어가지 않음
    w = " ".join(["abcde"] * 30)
    body = [{"type": "page", "n": "1"}, {"type": "heading", "level": 1, "text": " ".join(["abcde"] * 8)},
            {"type": "para", "text": w}, {"type": "footnote", "mark": "a", "text": " ".join(["abcde"] * 20)},
            {"type": "page", "n": "2"}, {"type": "list", "items": [{"text": "abcd " * 5}]}]
    res = api.format_ir(_ir(body, title="ttl"), Tr(),
                        overrides={"page": {"cells_per_line": 12, "lines_per_page": 4}})
    # 12-22 /fix-page-loss P2: 1줄 원본 쪽 번호 옆에 들어가지 않는 구분선·제목 줄은 다음 줄로 옮기게 되어 이 원고는
    # 이제 BRF가 나온다(설정이 유효하면 ValueError로 BRF가 사라지지 않음). 엔진 안 ValueError → engine_errors 경로는
    # test_page_labels.py의 너무 긴 원본 쪽 번호 시험이 계속 확인한다.
    assert not res.engine_errors and res.brf
    assert all(len(ln) <= 12 for p in res.pages for ln in p) and res.preserve_ok


def test_g8_empty_body_is_reported():
    res = api.format_ir(_ir([]), Tr())
    assert res.engine_errors and res.brf == ""
    res = api.format_ir(_ir([{"type": "page", "n": "1"}]), Tr())
    assert res.engine_errors


def test_g8_config_rejects_block_cells_outside_line():
    with pytest.raises(config.ConfigError):
        config.load(overrides={"blocks": {"heading_cell7": {"first": 41}}})
    with pytest.raises(config.ConfigError):
        config.load(overrides={"page": {"lines_per_page": 0}})


# ---- 병합 전 검토: G5와 같은 원인 — 쪽 바뀜 표시를 사이에 둔 두 목록 (R08-012·014) -------------
@pytest.mark.rule("R08-012")
@pytest.mark.rule("R08-014")
@pytest.mark.rule("R08-011")
def test_g5_new_list_after_indicator_gets_blank_only_after_indicator():
    """목록 → 쪽 바뀜 → 다른 목록: 앞뒤 모두 빈 줄이 필요하므로 표시 뒤에만 하나 (R08-014)."""
    res, pages = run([M("1"), B("list_item", "aa"), B("list_item", "bb"), M("2"),
                      B("list_item", "cc", list_start=True), B("para_indented", "dd")])
    tags = res.pages[0].tags
    ind = tags.index("indicator")
    assert tags[ind - 1] == "list_item"          # 표시 앞에는 빈 줄 없음
    assert tags[ind + 1] == "blank"              # 표시 뒤에 빈 줄
    assert tags[ind + 2] == "list_item"


# ---- 병합 전 검토: G8 빈 본문 — 글 없이 그림·표만 있는 원고 ------------------------------------
def test_g8_body_with_only_skipped_nodes_is_reported():
    body = [{"type": "page", "n": "1"}, {"type": "image", "alt": ""}]
    res = api.format_ir(_ir(body), Tr())
    assert res.engine_errors and res.brf == ""
    assert "IMAGE_SKIPPED" in [a.code for a in res.findings]     # 건너뛴 알림은 그대로 남김


# ---- 12-21 전수 검사 B: 점자 쪽 첫머리의 본문 없는 원본 쪽 + 번호 없는 쪽 (무작위 seed 60·129, 전문가 질문 Q9) ----
# 쪽 중간에서는 빈 원본 쪽 번호가 쪽 바뀜 표시로 나오지만(위 G2), 점자 쪽 첫머리에서 바로 뒤가 번호 없는 쪽이면
# 결합할 번호가 없어(§1.11.8 d, R01-119) 번호가 알림 없이 사라진다. 번호가 나오거나, 최소한 알림이 있어야 한다.
@pytest.mark.rule("R01-119")
@pytest.mark.xfail(strict=True, reason="전수 검사 B — 점역 전문가 질문 Q9 답 대기(12-22 사용자 결정: 엔진·알림 그대로). 답이 오면 고치고 xfail을 뺌")
def test_audit_b_empty_print_page_before_unnumbered_page_at_top_is_not_lost():
    page = lambda n=None, kind="normal": {"type": "page", "kind": kind, **({"n": n} if n else {})}
    para = lambda t: {"type": "para", "style": "indented", "text": t}
    res = api.format_ir(_ir([page("6"), page(kind="unnumbered"), para("cc dd"), page("7"), para("ee")]), Tr())
    assert not res.engine_errors
    shown = any(ln.rstrip(BLANK).endswith(numbers.print_label("6", None)) for p in res.pages for ln in p)
    alerted = any(a.code == "PAGE_COUNT_MISMATCH" for a in res.asks)
    assert shown or alerted
    assert res.preserve_ok and not res.lint

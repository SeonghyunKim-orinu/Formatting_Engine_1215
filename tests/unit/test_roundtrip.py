"""왕복 검증(RT, 12-21) 시험 — 쪽 단위 걷어내기(check.unformat.unformat_pages)와 블록 비교(check.roundtrip.compare).

걷어내기·비교는 BANA 규칙을 새로 구현하지 않고 쪽 틀·시작 칸-이월 칸을 읽기만 하므로 규칙 표시를 달지 않는다.
쪽은 BRF 글로 쓰고 유니코드로 바꾼다. 쪽마다 줄 수는 설정의 lines_per_page.
"""
import runpy
from pathlib import Path

import pytest

from en_braille_formats.check import roundtrip as rt
from en_braille_formats.check import unformat as uf
from en_braille_formats.common import config
from en_braille_formats.common.brf import BLANK, to_unicode

CFG = config.load()
N, C = CFG.lines_per_page, CFG.cells_per_line


def _page(lines: dict[int, str], braille: str = "", print_no: str = "") -> list[str]:
    """{줄 번호(1부터): BRF 글}로 한 쪽. print_no·braille은 1줄·마지막 줄 오른쪽 끝 번호(BRF)."""
    out = [to_unicode(lines.get(k, "")) for k in range(1, N + 1)]
    for k, num in ((0, print_no), (N - 1, braille)):
        if num:
            num = to_unicode(num)
            out[k] = out[k] + BLANK * (C - len(out[k]) - len(num)) + num
    return out


def _kinds(r: uf.Unformatted) -> list[str]:
    return [b.kind for b in r.blocks]


# ---- unformat_pages ----

def test_frame_numbers_are_stripped_and_shorten_the_line():
    """1줄 원본 쪽 번호·마지막 줄 점자 쪽 번호를 떼고, 그 줄은 번호만큼 짧은 줄로 꽉 참을 잰다."""
    words = " ".join(["ABCD"] * 7)                         # 34칸: 번호 #AB 있는 1줄(40 − 3 − 3 = 34)에 꽉 참
    pages = [_page({1: words, 2: "ABCD ABCD4"}, braille="#A", print_no="#AB")]
    r, frames = uf.unformat_pages(pages, CFG)
    assert frames[0] == {"print": to_unicode("#AB"), "braille": to_unicode("#A")}
    assert _kinds(r) == ["para_blocked"]                    # 2줄이 1줄에 들어갈 수 없었으므로 이어짐
    assert r.blocks[0].braille == to_unicode(words + " ABCD ABCD4")


def test_new_print_page_at_braille_page_top_becomes_page_block():
    """이어지는 쪽 글자 없는 1줄 번호는 쪽 바뀜 표시 없이 점자 쪽 첫머리에서 시작한 원본 쪽 (R01-095·111)."""
    pages = [_page({1: "  ,A P>A4"}, braille="#A", print_no="#A"),
             _page({1: "  ,B P>A4"}, braille="#B", print_no="#B")]
    r, _ = uf.unformat_pages(pages, CFG)
    assert _kinds(r) == ["para_indented", "page", "para_indented"]
    assert r.blocks[1].page["n"] == "2"


def test_running_head_detected_by_repetition_not_setting():
    """running head는 둘째 쪽부터 1줄에 되풀이되는 가운데 글. 설정이 켜져도 1줄에 본문이 있으면 본문 (표제가 없을 때)."""
    cfg = config.load(overrides={"page": {"running_head": True}})
    rh = "          ,H1D"
    pages = [_page({1: "  ,A P>A4"}), _page({1: rh, 2: "  ,B4"}), _page({1: rh, 2: "  ,C4"})]
    r, _ = uf.unformat_pages(pages, cfg)
    assert [b.braille for b in r.blocks] == [to_unicode(x) for x in (",A P>A4", ",B4", ",C4")]
    body = [_page({1: "  ,A4"}), _page({1: "  ,B4"}), _page({1: "  ,C4"})]
    r, _ = uf.unformat_pages(body, cfg)
    assert len(r.blocks) == 3                               # 1줄 본문이 사라지지 않음


def test_empty_number_line_before_long_word_is_not_a_blank():
    """번호 때문에 짧은 1줄이 비었고 다음 낱말이 그 줄에 들어가지 않으면 블록 사이 빈 줄이 아니다 (decisions 12-15)."""
    first = "  " + " ".join(["ABCDEFGH"] * 4) + " ABC"        # 40칸 꽉 참
    long_word = "X" * 36                                    # 1줄(40 − 4 − 3 = 33)에는 못 들어가고 온 줄에는 들어감
    pages = [_page({25: first}, braille="#A"), _page({2: long_word}, braille="#B", print_no="A#AB")]
    r, _ = uf.unformat_pages(pages, CFG)
    assert _kinds(r) == ["para_indented"]


def test_footnote_second_paragraph_keeps_its_cell_for_fullness():
    """같은 각주 둘째 단락(5-3)의 첫 줄은 5칸 앞 빈칸까지 세어 꽉 참을 잰다 (R16-021 모양)."""
    pages = [_page({1: "  ,TEXT4", 2: '"333333', 3: "AB AB4",
                    4: "    " + " ".join(["ABCDEF"] * 5), 5: "  ABCDEF ABCDEF4"})]
    r, _ = uf.unformat_pages(pages, CFG)
    note = r.blocks[-1]
    assert note.kind == "footnote" and len(note.paras) == 2


def test_termination_line_never_joins_heading():
    """종결선(§1.5)은 앞에 빈 줄이 없어도 가운데 제목과 이어 읽지 않는다."""
    pages = [_page({1: "    " + " ".join(["ABCDEFG"] * 4), 2: "             " + '"' + "3" * 12})]
    r, _ = uf.unformat_pages(pages, CFG)
    assert _kinds(r)[-1] == "termination"


def test_footnote_zone_ends_at_new_print_page():
    """각주는 원본 쪽 끝에만 놓이므로 점자 쪽 첫머리에서 새 원본 쪽이 시작하면 각주 구역이 끝난다."""
    pages = [_page({1: "  ,A4", 23: '"333333', 24: "AB AB4"}, braille="#A", print_no="#A"),
             _page({1: "  ,B P>A4"}, braille="#B", print_no="#B")]
    r, _ = uf.unformat_pages(pages, CFG)
    assert _kinds(r)[-1] == "para_indented"


# ---- compare ----

def P(kind, brf, hyphens=(), cont=False, blank=False):
    return rt.Piece(kind, to_unicode(brf), list(hyphens), cont, blank)


def test_compare_same_and_hyphen():
    rep = rt.compare([P("para_indented", "ABC DEF")], [P("para_indented", "ABC DEF")], [], [])
    assert rep.rows[0].status == "same" and rep.braille_ok and rep.structure_ok
    rep = rt.compare([P("para_indented", "ABCDEF")], [P("para_indented", "ABC-DEF", [3])], [], [])
    assert rep.rows[0].status == "hyphen"


def test_resolve_keeps_or_drops_each_line_end_hyphen():
    """줄 끝 ⠤마다 남기거나 빼는 두 갈래를 모두 본다: 원래 하이픈 뒤에서 나눈 자리와 나눈 꼴이 섞여도 맞춘다."""
    assert rt._resolve(to_unicode("A-B-C"), to_unicode("A-B-C"), [1])           # 원래 하이픈을 남김
    assert rt._resolve(to_unicode("AB-C"), to_unicode("A-B-C"), [1])            # 앞 것은 나눈 꼴
    assert rt._resolve(to_unicode("A-B"), to_unicode("A--B"), [1, 2])           # 둘 중 하나만 뺌
    assert not rt._resolve(to_unicode("AB"), to_unicode("A-C"), [1])


def test_compare_joined_centered_and_regrouped_blocks():
    """빈 줄 없이 이어진 가운데 제목들(R04-009)은 joined, 단락·목록 경계만 다른 것은 regrouped(종이로 가를 수 없음)."""
    rep = rt.compare([P("heading_center", "ONE"), P("heading_center", "TWO")],
                     [P("heading_center", "ONE TWO")], [], [])
    assert [r.status for r in rep.rows] == ["joined"] and rep.braille_ok
    rep = rt.compare([P("list_item", "AA"), P("list_item", "BB CC")],
                     [P("para_blocked", "AA BB"), P("para_indented", "CC")], [], [])
    assert {r.status for r in rep.rows} == {"regrouped"} and rep.braille_ok and rep.structure_ok


def test_compare_reports_missing_extra_and_page_mismatch():
    rep = rt.compare([P("para_indented", "A"), P("para_indented", "B"), P("para_indented", "C")],
                     [P("para_indented", "A"), P("para_indented", "C"), P("para_indented", "D")], ["2"], ["3"])
    assert [r.status for r in rep.rows] == ["same", "missing", "same", "extra"]
    assert not rep.braille_ok and not rep.pages_ok


# ---- 끝까지: 엔진 → 쪽 → 걷어내기 (scripts/roundtrip.py의 문서 목록) ----

RT = runpy.run_path(str(Path(__file__).parents[2] / "scripts" / "roundtrip.py"), run_name="rt_test")


@pytest.mark.parametrize("name,data,tr,cfg", [d[:4] for d in RT["docs"](60, None)], ids=lambda x: x if isinstance(x, str) else "")
def test_golden_and_random_documents_round_trip(name, data, tr, cfg):
    """골든 IR 전부와 무작위 원고 60개: 걷어낸 블록 점자가 엔진 블록 점자와 같고(줄 끝 ⠤ 모호·경계 모호 빼고),
    종류는 같거나 종이로 가를 수 없는 짝뿐이며, 원본 쪽 경계가 같다. 「본문이 비어 있습니다」 원고는 비교 대상이 아님."""
    out = RT["run"](name, data, tr, cfg)
    if "error" in out:
        assert "본문이 비어 있습니다" in out["error"]
        return
    rep = out["rep"]
    bad = [(r.status, r.kind, r.expected and r.expected.kind, [g.kind for g in r.got]) for r in rep.rows
           if r.status not in ("same", "hyphen", "joined", "regrouped") or r.kind == "diff"]
    assert not bad and rep.pages_ok, (bad[:3], rep.pages_expected, rep.pages_got)


def test_text_metric_words_count_non_ascii_letters():
    """③ 글 지표: 원문 낱말은 유니코드 글자째로 셈(Đuro → 「uro」, Đorđević → 「or」·「evi」로 쪼개지 않음, 12-21)."""
    assert RT["words"]("Đuro Đorđević, Barič’s 15 Øre") == ["đuro", "đorđević", "barič's", "15", "øre"]


def test_text_metric_lists_each_different_word():
    """③ 합격선(12-21 사용자 결정): 번역기 몫은 수치가 아니라 다른 낱말마다 원인을 볼 수 있게 낱말·문맥을 모두 냄."""
    diffs = RT["classify_diffs"](["a", "bit", "strange", "his", "voice"], ["a", "bit", "strange", "voice"], None)
    assert diffs == [("delete", ["his"], [], "bit strange his voice", "사람이 가름")]


def test_text_causes_split_by_second_back_translator():
    """③ 원인 가르기(12-21 사용자 결정, liblouis): ueb 역번역만 다르고 liblouis가 원문과 같으면 「ueb 역번역기」,
    둘 다 다르면 「사람이 가름」(번역기 또는 점자만으로 모호)."""
    t0 = ["a", "bit", "strange", "his", "voice", "đuro"]
    ueb = ["a", "bit", "strange", "voice", "duro"]
    louis = ["a", "bit", "strange", "his", "voice", "d", "456", "uro"]
    got = [(op, a, cause) for op, a, _b, _ctx, cause in RT["classify_diffs"](t0, ueb, louis)]
    assert got == [("delete", ["his"], "ueb 역번역기"), ("replace", ["đuro"], "사람이 가름")]
    assert [c for *_, c in RT["classify_diffs"](t0, ueb, None)] == ["사람이 가름", "사람이 가름"]


LOUIS = runpy.run_path(str(Path(__file__).parents[2] / "scripts" / "louis_back.py"), run_name="louis_test")


def _louis():
    try:
        return LOUIS["LouisBack"]()
    except LOUIS["LouisMissing"] as e:
        pytest.skip(f"liblouis 없음: {e}")


def test_liblouis_back_translates_ueb_grade2():
    """liblouis(en-ueb-g2) 역번역: ⠦ 홀로 = his(ueb 역번역기는 여는 따옴표로 읽음), 가로획 ⠈⠒ + d = đ(UEB §4.2, 통합본:14448)."""
    back = _louis()
    assert back("⠠⠦⠀⠧⠕⠊⠉⠑") == "His voice"
    assert back("⠈⠒⠙⠥⠗⠕") == "đuro"


def test_hyphen_ambiguity_does_not_cover_cut_inside_multicell_sign():
    """12-21 점검 S2: 줄 끝 ⠤를 빼서 같아지더라도 ⠤ 앞이 기호 앞 칸(⠨ 등)이면 여러 칸 기호 가운데를 자른 것 —
    「⠤ 모호」로 통과시키지 않음. 낱말 글자 사이의 ⠤는 그대로 모호."""
    assert rt._match(rt.Piece("para_blocked", "⠁⠁⠁⠨⠞⠁⠁"), rt.Piece("para_blocked", "⠁⠁⠁⠨⠤⠞⠁⠁", [4])) is None
    assert rt._match(rt.Piece("para_blocked", "⠁⠁⠁⠞⠁⠁"), rt.Piece("para_blocked", "⠁⠁⠁⠤⠞⠁⠁", [3])) == "hyphen"

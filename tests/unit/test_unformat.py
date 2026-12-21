"""서식 걷어내기(check.unformat) 시험 — 다시 놓아 보기·왕복 검증 RT-1 (12-21).

걷어내기는 BANA 규칙을 새로 구현하지 않고 설정의 시작 칸-이월 칸·표시 모양만 읽으므로 규칙 표시(@pytest.mark.rule)를 달지 않는다.
입력은 BRF 글로 써서 읽기 쉽게 하고 유니코드로 바꿔 넣는다.
"""
from en_braille_formats import api
from en_braille_formats.check import unformat as uf
from en_braille_formats.common import config
from en_braille_formats.common.brf import to_unicode
from en_braille_formats.translate import translators


def _run(*brf_lines: str) -> uf.Unformatted:
    return uf.unformat([to_unicode(x) for x in brf_lines], config.load())


def _kinds(r: uf.Unformatted) -> list[str]:
    return [b.kind for b in r.blocks]


def test_indented_paragraphs_split_by_start_cell():
    r = _run("  ,! F/ P>AGRAPH IS LONG ENOU< TO RUN",
             "OV] ONTO A SECOND L9E4",
             "  ,! SECOND P>AGRAPH4")
    assert _kinds(r) == ["para_indented", "para_indented"]
    assert r.blocks[0].braille == to_unicode(",! F/ P>AGRAPH IS LONG ENOU< TO RUN OV] ONTO A SECOND L9E4")


def test_short_line_ends_block_even_at_same_cell():
    """같은 칸에서 시작해도 앞 줄에 다음 낱말이 들어갈 자리가 남았으면 새 블록 (목록 항목 1-3, 이월 없음)."""
    r = _run("CAT", "DOG", "M\\SE")
    assert len(r.blocks) == 3
    assert {b.kind for b in r.blocks} <= {"list_item", "para_blocked"}


def test_list_item_runover_at_cell_3():
    r = _run("#A ,OLD] ADULTS 9CR1S+LY USE ^WS T 3VEY",
             "  POSITIVE EMO;NS4",
             "#B ,BRA9-WAVE REAC;NS4")
    assert _kinds(r) == ["list_item", "list_item"]


def test_headings_by_cell():
    r = _run("            ,FROGS & ,TOADS", "", "    ,VOCABUL>Y ,^WS", "      ,SUB,H1D+")
    assert _kinds(r) == ["heading_center", "heading_cell5", "heading_cell7"]
    assert r.blocks[1].blank_before


def test_page_change_indicator_becomes_page():
    r = _run("  ,TEXT HERE4", "-------------------------------------#BB", "  ,MORE4")
    assert _kinds(r) == ["para_indented", "page", "para_indented"]
    assert r.blocks[1].page == {"n": "22"}


def test_combined_page_number():
    r = _run("------------------------------------#D-#E")
    assert r.blocks[0].page == {"n": "4", "last": "5", "kind": "combined"}


def test_note_zone_after_separator():
    r = _run("  ,TEXT4", "\"333333", "@,?,A NOTE TEXT GOES ON AND ON UNTIL IT",
             "  RUNS OV]4", "    ,SECOND P>AGRAPH ( ! NOTE4", "@,]AN?] NOTE4")
    assert _kinds(r) == ["para_indented", "footnote", "footnote"]
    assert len(r.blocks[1].paras) == 2


def test_transcriber_note_lines_are_skipped():
    r = _run("  ,TEXT4", "      @.<,9 PR9T ! NOTE IS LONG AND",
             "    GOES ON4@.>", "  ,MORE4")
    assert _kinds(r) == ["para_indented", "para_indented"]
    assert [i for i, _ in r.skipped] == [1, 2]


def test_line_end_hyphen_is_ambiguous():
    """줄 끝 ⠤: 나눈 꼴 표시인지 원래 하이픈인지 점자만으로 모름 → 하이픈째 이어 붙이고 모호한 곳으로 남김."""
    r = _run("  ,! WORD IS AN EXAMPLE ( A WELL-KNOWN SELF-",
             "EVID5T TR\\?4")
    assert r.blocks[0].braille.endswith(to_unicode("SELF-EVID5T TR\\?4"))
    assert r.ambiguous and r.ambiguous[0][0] == 0


def test_unknown_start_cell_is_kept_and_reported():
    r = _run("   .1,B[DRIE")
    assert _kinds(r) == ["unknown"]
    assert r.ambiguous


def test_relayout_round_trip_of_simple_page():
    """걷어낸 블록을 다시 엔진에 넣으면 같은 줄이 나온다 (다시 놓아 보기의 최소 예)."""
    lines = ["  ,! F/ P>AGRAPH IS LONG ENOU< TO RUN", "OV] ONTO A SECOND L9E4", "",
             "    ,VOCABUL>Y ,^WS", "SPID]", "SU7E/"]
    r = _run(*lines)
    data, entries = uf.to_ir(r)
    res = api.format_ir(data, translators.DictTranslator(entries), end_statement=False)
    got = [ln.rstrip("⠀") for ln in res.pages[0]]
    assert got[: len(lines)] == [to_unicode(x) for x in lines]


def test_full_cell1_line_in_list_is_ambiguous():
    """목록 안에서 꽉 찬 1칸 줄 다음 1칸 줄: 블록 단락 이월인지 새 항목인지 종이만으로 모름 → 모호 (Sample 8-12, 12-21)."""
    r = _run("_4 ,PRIM>Y ,C>E ,PHYSICIAN ,(FICE ,VISIT",
             "_4 ,SPECIALI/ ,(FICE ,VISIT",
             "_4 ,EM]G5CY ,ROOM")
    assert _kinds(r) == ["list_item", "list_item"]
    assert any("목록의 새 항목" in why for _, why in r.ambiguous)


def test_cell1_block_after_page_without_paragraph_before_is_ambiguous():
    """쪽 바뀜 표시 뒤 1칸 블록인데 앞 단락이 구간에 없으면 이어짐인지 모름 → 모호 (견본 조각 첫머리, 12-21)."""
    r = _run("------------------------------------#EDE", "444")
    assert any("앞 단락이 구간 밖" in why for _, why in r.ambiguous)

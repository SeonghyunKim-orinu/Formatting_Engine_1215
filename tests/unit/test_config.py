"""설정 읽기 (할 일 1-1). 규칙 값은 config/standard.toml에서만 온다."""
import re

import pytest

from en_braille_formats.common import config


@pytest.fixture(scope="module")
def cfg():
    return config.load()


@pytest.mark.rule("R01-051")
@pytest.mark.rule("R01-052")
def test_r01_051_page_size(cfg):
    assert cfg.cells_per_line == 40
    assert cfg.lines_per_page == 25
    assert cfg.running_head is False   # RB-004 기본 끔
    assert cfg.hyphen_break is False


@pytest.mark.rule("R01-079")
@pytest.mark.rule("R01-080")
@pytest.mark.rule("R08-009")
@pytest.mark.rule("R04-025")
@pytest.mark.rule("R04-035")
@pytest.mark.parametrize("kind, first, runover", [
    ("para_indented", 3, 1), ("para_blocked", 1, 1), ("list_item", 1, 3),
    ("footnote", 1, 3), ("heading_cell5", 5, 5), ("heading_cell7", 7, 7),
])
def test_block_margins(cfg, kind, first, runover):
    b = cfg.block(kind)
    assert (b.first, b.runover) == (first, runover)


@pytest.mark.rule("R16-021")
def test_r16_021_footnote_next_paragraph(cfg):
    b = cfg.block("footnote")
    assert (b.next_para_first, b.next_para_runover) == (5, 3)


@pytest.mark.rule("R04-018")
def test_centered_blocks(cfg):
    assert cfg.block("heading_center").align == "center"
    assert cfg.block("para_indented").align == "left"


def test_unknown_block_is_error(cfg):
    with pytest.raises(config.ConfigError, match="no_such"):
        cfg.block("no_such")


@pytest.mark.rule("R01-081")
@pytest.mark.rule("R04-026")
@pytest.mark.rule("R04-027")
@pytest.mark.rule("R04-034")
@pytest.mark.rule("R04-009")
@pytest.mark.rule("RC-076")
@pytest.mark.rule("RC-089")
@pytest.mark.rule("RC-027")
@pytest.mark.parametrize("prev, nxt, blank", [
    ("para_indented", "para_indented", False),     # R01-079
    ("para_indented", "para_blocked", True),       # R01-081
    ("heading_cell5", "para_blocked", False),      # R01-081, RC-089
    ("heading_cell7", "para_blocked", False),
    ("heading_cell5", "list_item", False),         # R04-026·027, RC-076
    ("heading_cell7", "list_item", False),         # RC-024
    ("heading_cell5", "heading_cell7", False),     # R04-034, RC-027
    ("list_item", "para_indented", True),          # R08-011 목록 뒤
    ("heading_center", "para_indented", True),     # R04-018
    ("heading_cell5", "para_indented", False),     # R04-026
])
def test_blank_between(cfg, prev, nxt, blank):
    assert cfg.blank_between(prev, nxt) is blank


def test_overrides():
    cfg = config.load(overrides={"page": {"cells_per_line": 32}})
    assert cfg.cells_per_line == 32
    assert cfg.lines_per_page == 25


# ---- 덮어쓰기의 모르는 키 (12-16): 오타가 조용히 무시되어 기본값으로 조판되지 않게 -----------------

@pytest.mark.parametrize("overrides, path", [
    ({"pagee": {"cells_per_line": 32}}, "pagee"),                          # 모르는 절
    ({"page": {"cells_per_lin": 32}}, "page.cells_per_lin"),               # 모르는 키
    ({"page": {"cells_per_line": 32, "line_per_page": 20}}, "page.line_per_page"),
    ({"volume": {"numbr": 2}}, "volume.numbr"),
    ({"headings": {"level": ["heading_center"]}}, "headings.level"),
    ({"blank_lines": {"some": []}}, "blank_lines.some"),
    ({"blocks": {"para_indnted": {"first": 5}}}, "blocks.para_indnted"),   # 모르는 블록 종류
    ({"blocks": {"para_indented": {"frist": 5}}}, "blocks.para_indented.frist"),
], ids=["section", "page-key", "one-of-two", "volume", "headings", "blank_lines", "block-kind", "block-key"])
def test_unknown_override_key_is_error(overrides, path):
    with pytest.raises(config.ConfigError, match="모르는 키: " + re.escape(path)):
        config.load(overrides=overrides)


def test_unknown_override_key_suggests_close_name():
    with pytest.raises(config.ConfigError, match="cells_per_line"):
        config.load(overrides={"page": {"cells_per_lin": 32}})


@pytest.mark.parametrize("overrides, path", [
    ({"page": 40}, "page"),                                                # 절 자리에 값
    ({"page": {"cells_per_line": {"x": 1}}}, "page.cells_per_line"),       # 값 자리에 절
    ({"blocks": {"para_indented": 3}}, "blocks.para_indented"),
], ids=["value-for-section", "section-for-value", "value-for-block"])
def test_override_shape_mismatch_is_error(overrides, path):
    with pytest.raises(config.ConfigError, match="모양이 다릅니다: " + re.escape(path)):
        config.load(overrides=overrides)


def test_optional_block_keys_can_be_overridden():
    """파일에 적지 않았어도 블록 서식이 아는 키는 덮어쓸 수 있다 (context_break에는 first가 없음)."""
    cfg = config.load(overrides={"blocks": {"context_break": {"align": "left", "first": 3},
                                            "para_indented": {"next_para_first": 3}}})
    assert cfg.block("context_break").first == 3
    assert cfg.block("para_indented").next_para_first == 3


def test_known_overrides_still_work():
    cfg = config.load(overrides={"page": {"running_head": True, "hyphen_break": True},
                                 "volume": {"end_statement": "the_end", "number": 2},
                                 "headings": {"levels": ["heading_cell5"]},
                                 "blank_lines": {"none": []}})
    assert cfg.running_head and cfg.hyphen_break and cfg.volume_number == 2
    assert cfg.heading_levels == ("heading_cell5",) and cfg.no_blank_pairs == frozenset()


def test_unknown_key_in_override_reaches_format_ir_as_error():
    """format_ir(overrides=…)도 같은 검사를 지난다 — 오타 설정으로 조용히 조판하지 않음."""
    from en_braille_formats import api
    from en_braille_formats.translate import translators
    with pytest.raises(config.ConfigError, match="모르는 키"):
        api.format_ir({"meta": {}, "body": [{"type": "para", "text": "x"}]},
                      translators.DictTranslator({"x": "⠭"}), overrides={"page": {"cells": 20}})

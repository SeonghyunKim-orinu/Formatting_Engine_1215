"""설정 읽기 (할 일 1-1). 규칙 값은 config/standard.toml에서만 온다."""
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

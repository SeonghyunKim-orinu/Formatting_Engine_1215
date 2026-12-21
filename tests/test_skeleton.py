"""끝까지 흐름 (할 일 1-8): IR → 사전 번역기 → 줄 만들기 → 쪽 채우기 → 쪽 틀 → BRF.

손으로 쓴 IR(단락 2개 + 원본 쪽 경계 1개)이 끝까지 나오는지 본다. 블록 서식은 들여쓴 단락(3-1)만.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.translate import translators
from en_braille_formats.common.brf import to_unicode as U

WORD = "abcdef"                      # 사전 낱말 하나 = 점자 6칸
P1 = " ".join([WORD] * 130)          # 25줄을 넘겨 이어지는 쪽(a)이 생기게 함
P2 = " ".join([WORD] * 30)

IR = {
    "meta": {"language": "en", "title": None, "running_head": None},
    "body": [
        {"type": "page", "n": "21"},
        {"type": "para", "style": "indented", "text": P1},
        {"type": "page", "n": "22"},
        {"type": "para", "style": "indented", "text": P2},
    ],
}


@pytest.fixture(scope="module")
def result():
    tr = translators.DictTranslator({P1: " ".join([U(WORD)] * 130), P2: " ".join([U(WORD)] * 30)})
    return api.format_ir(IR, tr)


@pytest.fixture(scope="module")
def cfg():
    return config.load()


def test_every_line_fits_and_every_page_has_at_most_25_lines(result, cfg):
    assert result.pages
    for page in result.pages:
        assert len(page) <= cfg.lines_per_page
        for line in page:
            assert len(line) <= cfg.cells_per_line


@pytest.mark.rule("R01-079")
def test_paragraph_starts_in_cell_3(result):
    assert result.pages[0][0].startswith("⠀⠀" + U(WORD))   # 본문은 1줄부터 (번호는 오른쪽 끝)


@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-111")
@pytest.mark.rule("R01-112")
@pytest.mark.rule("R01-137")
def test_page_numbers(result):
    first = result.pages[0]
    assert first[0].endswith(U("#ba"))                 # 1줄 오른쪽 끝 원본 쪽 21
    assert first[24].endswith(U("#a"))                 # 25줄 오른쪽 끝 점자 쪽 1
    assert result.pages[1][0].endswith(U("a#ba"))      # 이어지는 쪽 a21
    assert result.pages[1][24].endswith(U("#b"))


@pytest.mark.rule("R01-095")
@pytest.mark.rule("R01-096")
def test_page_change_indicator(result, cfg):
    ind = [ln for p in result.pages for ln in p if ln.startswith("⠤⠤⠤") and ln.endswith(U("#bb"))]
    assert len(ind) == 1
    assert len(ind[0]) == cfg.cells_per_line
    assert ind[0] == "⠤" * (cfg.cells_per_line - 3) + U("#bb")


def test_braille_is_preserved(result):
    assert result.preserve_ok, result.preserve_problems


def test_brf_output(result):
    brf = result.brf
    assert brf.count("\f") == len(result.pages)
    assert "\r\n" in brf
    first_line = brf.split("\r\n", 1)[0]
    assert first_line.endswith("#BA")
    assert all(ord(c) < 128 for c in brf)


def test_no_alerts(result):
    assert result.findings == [] and result.asks == [] and result.engine_errors == []

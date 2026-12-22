"""하이픈 자리에서 나눈 긴 낱말의 점자 꼴을 이 컴퓨터의 ueb 엔진으로 (12-22 전수 검사 F1).

UEB §10.13.2: 이미 있는 하이픈에서 나누면 나누기 전 점자 꼴을 그대로 쓴다.
실행: `uv run --group ueb-local pytest -m ueb_local`.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import BLANK
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_local

TEXT = "A state-of-the-art-machine-learning-based-braille-translation-system works."
WORD = "state-of-the-art-machine-learning-based-braille-translation-system"


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:
        pytest.skip(str(e))


@pytest.mark.rule("R01-089")
@pytest.mark.parametrize("width", [20, 28, 40])
def test_f1_long_hyphen_compound_keeps_ueb_form(tr, width):
    """나뉜 줄들을 이은 점자 = 낱말을 통째로 점역한 점자 (⠃⠗⠇ 등 그대로), FORCED_SPLIT 없음."""
    whole = tr.translate([WORD])[0].replace(" ", BLANK)
    data = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": TEXT}]}
    res = api.format_ir(data, tr, overrides={"page": {"cells_per_line": width}}, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    joined = "".join(ln.strip(BLANK) for pg in res.pages for ln in pg)
    assert whole in joined
    assert not [a for a in res.findings if a.code == "FORCED_SPLIT"]


# UEB §10.13.2 예시 (UEB 규정 Section 10, 14_section10_contractions.md:4070-4135): 인쇄 → 나눈 꼴(윗조각 빈칸 아랫조각)
UEB_10_13_2 = [
    ("about-face", "⠁⠃⠤ ⠋⠁⠉⠑"), ("air-conditioned", "⠁⠊⠗⠤ ⠒⠙⠊⠰⠝⠫"),
    ("Aix-en-Provence", "⠠⠁⠊⠭⠤⠑⠝⠤ ⠠⠏⠗⠕⠧⠰⠑"), ("Al-Azar", "⠰⠠⠁⠇⠤ ⠠⠁⠵⠜"),
    ("channel-less", "⠡⠁⠝⠝⠑⠇⠤ ⠇⠑⠎⠎"), ("CHILD-LIKE", "⠠⠠⠡⠤ ⠠⠠⠇"), ("ebb-tide", "⠑⠃⠃⠤ ⠞⠊⠙⠑"),
    ("father-in-law", "⠐⠋⠤ ⠔⠤⠇⠁⠺"), ("first-begotten", "⠋⠌⠤ ⠆⠛⠕⠞⠞⠢"), ("go-between", "⠛⠤ ⠆⠞"),
    ("his-and-hers", "⠓⠊⠎⠤ ⠯⠤⠓⠻⠎"), ("in-depth", "⠔⠤ ⠙⠑⠏⠹"), ("man-eater", "⠍⠁⠝⠤ ⠑⠁⠞⠻"),
    ("mother-in-law", "⠐⠍⠤⠔⠤ ⠇⠁⠺"), ("out-of-the-way", "⠳⠤⠷⠤ ⠮⠤⠺⠁⠽"), ("part-time", "⠐⠏⠤ ⠐⠞"),
]


@pytest.mark.rule("R01-089")
@pytest.mark.parametrize("word, divided", UEB_10_13_2)
def test_ueb_10_13_2_examples_divided_at_existing_hyphen(tr, word, divided):
    """윗조각 칸 수의 줄에서 하이픈 자리로 나누면 UEB 예시의 나눈 꼴과 같다(Al-Azar는 홀로 선 조각의 ⠰)."""
    from en_braille_formats.layout import lines
    up, low = divided.split(" ")
    whole = tr.translate([word])[0].replace(" ", BLANK)
    ln = lines.make_line(whole, 1, len(up), divide=lines.make_divider(tr, {}, sources=[(word, whole)]))
    assert (ln.text, ln.rest) == (up, low)
    assert not ln.split.forced


@pytest.mark.rule("R01-089")
def test_ueb_10_13_2_grade1_piece_through_format_ir(tr):
    """⠰가 더해진 윗조각도 점자 보존 검사·lint를 통과한다."""
    data = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": "Al-Azar"}]}
    res = api.format_ir(data, tr, overrides={"page": {"cells_per_line": 8}}, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok, (res.lint, res.preserve_problems)
    assert "⠰⠠⠁⠇⠤" in [ln.strip(BLANK) for pg in res.pages for ln in pg]

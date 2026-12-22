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
@pytest.mark.xfail(strict=True, reason="F1 재현 — 하이픈 자리 조각을 다시 점역해 점자 꼴이 바뀜")
@pytest.mark.parametrize("width", [20, 40])
def test_f1_long_hyphen_compound_keeps_ueb_form(tr, width):
    """나뉜 줄들을 이은 점자 = 낱말을 통째로 점역한 점자 (⠃⠗⠇ 등 그대로), FORCED_SPLIT 없음."""
    whole = tr.translate([WORD])[0].replace(" ", BLANK)
    data = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": TEXT}]}
    res = api.format_ir(data, tr, overrides={"page": {"cells_per_line": width}}, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    joined = "".join(ln.strip(BLANK) for pg in res.pages for ln in pg)
    assert whole in joined
    assert not [a for a in res.findings if a.code == "FORCED_SPLIT"]

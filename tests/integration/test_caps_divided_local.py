"""대문자 낱말·구간 안에서 나눈 긴 낱말을 이 컴퓨터의 ueb 엔진으로 (12-22 전수 검사 F2).

UEB §8.4.4: 줄 끝 나눔을 위해 넣은 하이픈은 대문자 낱말 모드를 끝내지 않는다(INTERNATIONAL → ⠠⠠⠔⠞⠻⠤ / ⠝⠁⠰⠝⠁⠇).
UEB §8.5.3: 대문자 구간은 대문자 끝 표시(⠠⠄)에서만 끝난다.
(ueb_nameth_rbmt `12_section08_capitalisation.md:237-246`, `:263-268`)
실행: `uv run --group ueb-local pytest -m ueb_local`.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import BLANK
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_local

XF2 = pytest.mark.xfail(strict=True, reason="F2 재현 — 아랫조각을 따로 점역해 ⠠⠠가 새로 붙고 구간 끝 표시가 빠짐")
PASSAGE_END = "⠠⠄"


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:
        pytest.skip(str(e))


def body_lines(tr, text: str, width: int, hyphenation=None) -> tuple[list[str], api.Result]:
    data = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": text}]}
    res = api.format_ir(data, tr, overrides={"page": {"cells_per_line": width}},
                        hyphenation=hyphenation, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok, (res.lint, res.preserve_problems)
    return [ln.strip(BLANK) for ln in res.pages[0][:-1] if ln.strip(BLANK)], res


@pytest.mark.rule("R01-088")
@XF2
def test_f2_ueb_8_4_4_international(tr):
    """UEB §8.4.4 예시 그대로: 아랫조각은 대문자 낱말 표시 없이."""
    got, _ = body_lines(tr, "INTERNATIONAL", 8, {"international": ["in", "ter", "na", "tion", "al"]})
    assert got == ["⠠⠠⠔⠞⠻⠤", "⠝⠁⠰⠝⠁⠇"]


@pytest.mark.rule("R01-088")
@XF2
@pytest.mark.parametrize("text", [
    "WARNING: COUNTERREVOLUTIONARIES INTERNATIONALIZATION REQUIREMENTS APPLY.",
    "WARNING: DO NOT TOUCH COUNTERREVOLUTIONARIES.",
])
def test_f2_caps_passage_pieces_keep_passage(tr, text):
    """대문자 구간 안에서 나눈 조각에 ⠠⠠를 새로 붙이지 않고, 구간 끝 표시 ⠠⠄는 한 번 그대로 남는다."""
    got, _ = body_lines(tr, text, 12)
    whole = tr.translate([text])[0].replace(" ", BLANK)
    assert got[0].startswith("⠠⠠⠠")
    assert not [ln for ln in got[1:] if "⠠⠠" in ln], got
    assert "".join(got).count(PASSAGE_END) == whole.count(PASSAGE_END) == 1
    assert "".join(got).endswith(PASSAGE_END)

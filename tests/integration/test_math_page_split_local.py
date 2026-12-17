"""인쇄 쪽 경계가 수식 안일 때를 이 컴퓨터의 ueb 엔진으로 (12-17 N1). `uv run --group ueb-local pytest -m ueb_local`."""
import pytest

from en_braille_formats import api
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_local
OPEN, CLOSE, HYPHEN = "⠸⠩", "⠸⠱", "⠤"
META = {"language": "en", "title": None, "running_head": None}


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:
        pytest.skip(str(e))


@pytest.mark.rule("R01-101")
@pytest.mark.parametrize("join", ["space", "none"])
@pytest.mark.xfail(strict=True, reason="N1 전")
def test_n1_page_change_inside_math_keeps_switch_open(tr, join):
    """쪽 바뀜 표시 앞 줄은 수식을 닫지 않고(2024 #3), 뒤 줄이 이어 간다. 수식 안에는 ⠤(빼기와 같은 꼴)를 넣지 않는다."""
    back = r"y = 2\) ends."
    data = {"meta": META, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": r"Start \(x +"},
                                   {"type": "page", "n": "2"},
                                   {"type": "para", "text": back, "cont": True, "join": join}]}
    res = api.format_ir(data, tr, end_statement=False)
    assert not res.engine_errors and not res.lint and res.preserve_ok
    lines = [ln.strip("⠀") for ln in res.pages[0] if ln.strip("⠀")]
    k = next(i for i, ln in enumerate(lines) if set(ln[:20]) == {HYPHEN})       # 쪽 바뀜 표시 줄
    before, after = "".join(lines[:k]), "".join(lines[k + 1:])
    assert OPEN in before and CLOSE not in before and not before.endswith(HYPHEN)
    assert CLOSE in after and OPEN not in after
    assert {a.code for a in res.findings} & {"CUT_UNSURE", "PAGE_SPLIT_WORD"} == set()

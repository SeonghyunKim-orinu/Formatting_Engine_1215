"""입력 정리를 이 컴퓨터의 ueb 엔진으로 (12-17 I1). 실행: `uv run --group ueb-local pytest -m ueb_local`."""
import pytest

from en_braille_formats import api
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_local


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:
        pytest.skip(str(e))


@pytest.mark.xfail(strict=True, reason="I1 전")
def test_i1_invisible_characters_make_no_transcriber_note(tr):
    """폭 없는 빈칸·소프트 하이픈·붙는 빈칸이 전사자 주로 들어가지 않는다."""
    ir_ = {"meta": {"language": "en", "title": None, "running_head": None},
           "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "New\u00a0York zero\u200bwidth soft\u00adly."}]}
    res = api.format_ir(ir_, tr, end_statement=False)
    body = "".join(ln for pg in res.pages for ln in pg)
    assert tr.translate(["New York zerowidth softly."])[0] in body

"""원고의 글자 `\\(`를 이 컴퓨터의 ueb 엔진으로 (12-17 N2). `uv run --group ueb-local pytest -m ueb_local`."""
import pytest

from en_braille_formats import api
from en_braille_formats.reader import document as d
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_local


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:
        pytest.skip(str(e))


@pytest.mark.xfail(strict=True, reason="N2 전")
def test_n2_lone_literal_paren_from_docx_is_print_text(tr):
    """원고 글자 \\( 하나는 역빗금 ⠸⠡ + 여는 괄호 ⠐⠣로, 수식 지시자 없이."""
    data = d.build_ir({"items": [("text", (r"Type a lone \( here.", 12, False, False), None)]})
    res = api.format_ir(data, tr, end_statement=False)
    body = "".join(ln for pg in res.pages for ln in pg)
    assert "⠸⠡⠐⠣" in body and "⠸⠩" not in body and not res.asks

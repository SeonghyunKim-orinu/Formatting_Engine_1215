"""실제 ueb-api 연결 시험 (할 일 0-6·4-3). 기본 실행에서 빠짐: `uv run pytest -m ueb_api`.

.env의 UEB_API_URL·UEB_API_KEY가 있어야 한다. 키는 출력하지 않는다.
시험 목록 4단계: 나눈 꼴 meningitis(⠍⠢⠤/⠔⠛⠊⠞⠊⠎), unbecoming(⠥⠝⠤/⠃⠑⠉⠕⠍⠬)을 실제 점역으로 만든다.
"""
import os

import pytest

from en_braille_formats.layout import lines
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_api


@pytest.fixture(scope="module")
def tr():
    translators.load_env()
    if not os.environ.get("UEB_API_URL"):
        pytest.skip("UEB_API_URL 없음 (.env)")
    return translators.UebApiTranslator()


def test_version(tr):
    assert tr.version()


@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("word,cands,upper,lower", [
    ("meningitis", ["men", "in", "gi", "tis"], "⠍⠢⠤", "⠔⠛⠊⠞⠊⠎"),
    ("unbecoming", ["un", "be", "com", "ing"], "⠥⠝⠤", "⠃⠑⠉⠕⠍⠬"),
])
def test_divided_forms_from_real_api(tr, word, cands, upper, lower):
    divide = lines.make_divider(tr, {word: cands})
    whole = tr.translate([word])[0]
    got = divide(whole, len(upper))
    assert got == (upper, lower)

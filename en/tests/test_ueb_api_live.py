"""실제 ueb-api 연결 시험 (할 일 0-6·4-3). 기본 실행에서 빠짐: `python -m pytest -m ueb_api`.

.env의 UEB_API_URL·UEB_API_KEY가 있어야 한다. 키는 출력하지 않는다.
시험 목록 4단계: 나눈 꼴 meningitis(⠍⠢⠤/⠔⠛⠊⠞⠊⠎), unbecoming(⠥⠝⠤/⠃⠑⠉⠕⠍⠬)을 실제 점역으로 만든다.
"""
import os

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.layout import lines
from en_braille_formats import document
from en_braille_formats import translate as translators

import workspace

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
    pytest.param("unbecoming", ["un", "be", "com", "ing"], "⠥⠝⠤", "⠃⠑⠉⠕⠍⠬", marks=pytest.mark.xfail(
        strict=True, reason="조각 becoming이 ⠆⠉⠕⠍⠬로 옴(12-24 dev 3d80e5d) — ueb-api 요청 1. 로컬 시험과 같은 xfail")),
])
def test_divided_forms_from_real_api(tr, word, cands, upper, lower):
    divide = lines.make_divider(tr, {word: cands})
    whole = tr.translate([word])[0]
    got = divide(whole, len(upper))
    assert got == (upper, lower)


@pytest.mark.xfail(strict=True, reason="batch 결과에 unsupported_latex 없음(12-24 dev 3d80e5d) — ueb-api 요청 2")
def test_batch_reports_unsupported_latex(tr):
    """batch가 읽지 못한 LaTeX 명령을 알려 주어야 실제 서버로 점역해도 MATH_UNREAD가 나온다."""
    res = tr._request(tr.batch_path, {"texts": [r"Let \(\foo x\) be."], "grade": 2})
    assert res["results"][0].get("unsupported_latex") == ["\\foo"]


def test_math_unread_from_real_api(tr):
    """수식 글은 /api/convert 로 보내므로 실제 서버로도 읽지 못한 LaTeX 명령을 받는다 (12-24, 위 batch 시험의 우회)."""
    tr.translate([r"Let \(\foo x\) be."])
    assert tr.last_unsupported == [["\\foo"]]


def test_manuscript_end_to_end_from_real_api(tr):
    """4-3·4-4: 시험 원고(DOCX + 인쇄 PDF) 한 권을 실제 ueb-api로 점역해 끝까지 BRF. lint 0·보존 통과·/version 기록."""
    d = workspace.manuscript_dir()
    docx, pdf = d / "serbia_test_manuscript.docx", d / "serbia_test_manuscript.pdf"
    if not docx.exists():
        pytest.skip("시험 원고 없음")
    try:
        data = api.read(docx, pdf)
    except document.ExtractUnavailable as e:
        pytest.skip(str(e))
    res = api.run(data, tr)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok, (res.engine_errors, res.lint)
    assert res.brf and res.translator_version["commit_hash"]

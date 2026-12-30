"""이 컴퓨터의 ueb_braille(ueb-api 서버와 같은 엔진)로 점역하는 시험. 키·네트워크 불필요.

실행: `python -m pytest -m ueb_local`. ueb_braille이 없으면 건너뛴다.
"""
import csv
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.layout import lines
from en_braille_formats import translate as translators
from en_braille_formats.brf import to_brf

import workspace

pytestmark = pytest.mark.ueb_local

ROOT = Path(__file__).parent
CSV = workspace.book_csv()
GOLDEN = sorted((ROOT / "golden").glob("*.toml"))


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:          # ueb_braille 설치도 UEB_BRAILLE_PATH도 없음
        pytest.skip(str(e))


def test_version(tr):
    v = tr.version()
    assert v["version"]


def _dictionary_cases():
    for f in GOLDEN:
        for e in tomllib.loads(f.read_text(encoding="utf-8")).get("dictionary", []):
            if "[" not in e["text"] and e["text"] != "text":        # 앞 채움·자리 글은 원문이 아님
                yield pytest.param(e["text"], e["expected"], id=f"{f.stem}:{e['text'][:20]}")


@pytest.mark.parametrize("text,expected", list(_dictionary_cases()))
def test_golden_dictionary_matches_engine(tr, text, expected):
    """골든 사전(PDF에서 옮긴 점자)과 엔진 점역이 같은지 — 원문 열쇠를 잘못 적으면 여기서 드러남."""
    assert tr.translate([text])[0] == expected


# 책이 만들어진 뒤 ueb가 바뀐 점자: 문장 번호 → (책·CSV의 점자, 지금 ueb 5.10.2-beta의 점자).
# CSV는 완성된 책(최종 영문번역본 BRF)의 점자라 고치지 않는다 (12-24).
BOOK_CHANGED = {9: ("⠗⠑⠁⠙⠻⠎", "⠗⠂⠙⠻⠎")}        # readers: ea 약자 ⠂ (UEB 10.6.5)


@pytest.mark.skipif(not CSV.exists(), reason="동화책 정렬 CSV 없음")
def test_book_csv_matches_engine(tr):
    """책의 점자와 지금 엔진 점역이 BOOK_CHANGED의 낱말만 빼고 같다. 5.10.1-beta 이전 로컬 사본이면 실패한다."""
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    got = tr.translate([r["text"] for r in rows])
    want = [translators.normalize(r["uni_brl"]) for r in rows]
    for i, (old, new) in BOOK_CHANGED.items():
        assert want[i].count(old) == 1
        want[i] = want[i].replace(old, new)
    assert [(i, g) for i, (g, w) in enumerate(zip(got, want)) if g != w] == []


@pytest.mark.skipif(not CSV.exists(), reason="동화책 정렬 CSV 없음")
def test_book_end_to_end_with_engine(tr):
    """1차 완료 기준 3의 대체: 사전 없이 엔진으로 한 권을 점역해 BRF까지."""
    m = tomllib.loads((ROOT / "data" / "book_pages.toml").read_text(encoding="utf-8"))
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    body = []
    for pg in m["pages"]:
        text = " ".join(r["text"] for r in rows[pg["first"]: pg["last"] + 1])
        body += [{"type": "page", "n": pg["n"]}, {"type": "para", "style": "indented", "text": text}]
    res = api.run({"meta": {"language": "en", "title": rows[m["title"]]["text"]}, "body": body}, tr)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    assert res.translator_version["version"]
    indicators = [to_brf(ln).lstrip("-") for p in res.pages for ln in p if to_brf(ln).startswith("---")]
    assert len(indicators) >= len(m["pages"]) - len(res.pages)        # 쪽 중간에서 바뀐 원본 쪽마다 표시


@pytest.mark.rule("R01-088")
def test_meningitis_divided_form_matches_ueb(tr):
    divide = lines.make_divider(tr, {"meningitis": ["men", "in", "gi", "tis"]})
    assert divide(tr.translate(["meningitis"])[0], 3) == ("⠍⠢⠤", "⠔⠛⠊⠞⠊⠎")


@pytest.mark.rule("R01-088")
@pytest.mark.xfail(strict=True, reason="엔진이 조각 becoming을 ⠆⠉⠕⠍⠬(be 축약)로 냄. UEB 예시는 ⠃⠑⠉⠕⠍⠬ — "
                                       "계획서 4-5대로 ueb-api 쪽에 요청할 사항 (history.md). 12-17 L3부터 "
                                       "그 자리는 버리고 다른 자리에서 나눔(아래 시험)")
def test_unbecoming_divided_form_matches_ueb(tr):
    divide = lines.make_divider(tr, {"unbecoming": ["un", "be", "com", "ing"]})
    assert divide(tr.translate(["unbecoming"])[0], 3) == ("⠥⠝⠤", "⠃⠑⠉⠕⠍⠬")


@pytest.mark.rule("R01-088")
def test_unbecoming_never_gets_new_be_contraction(tr):
    """12-17 L3: 엔진이 becoming을 ⠆로 내도 그 나눈 자리는 쓰지 않는다 — 아랫조각에 새 약자가 생기지 않음."""
    word = tr.translate(["unbecoming"])[0]
    divide = lines.make_divider(tr, {"unbecoming": ["un", "be", "com", "ing"]}, sources=[("unbecoming", word)])
    for cap in range(3, len(word)):
        got = divide(word, cap)
        assert got is not None and not got[1].startswith("⠆"), (cap, got)


def test_test_manuscript_end_to_end(tr):
    """4-4: 시험 원고(DOCX + 인쇄 PDF) 한 권을 실제 엔진으로 점역해 끝까지 BRF. lint 0·보존 검사 통과."""
    import json
    from en_braille_formats import document
    root = Path(__file__).resolve().parents[1]
    exp = json.loads((root / "tests" / "data" / "manuscript_expect.json").read_text(encoding="utf-8"))
    d = workspace.manuscript_dir()
    if not (d / exp["docx"]).exists():
        pytest.skip("시험 원고 없음")
    try:
        data = api.read(d / exp["docx"], d / exp["pdf"])
    except document.ExtractUnavailable as e:
        pytest.skip(str(e))
    res = api.run(data, tr)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok, (res.engine_errors, res.lint)
    assert {a.code for a in res.asks} == set(exp["alerts"]["asks"])
    assert {a.code for a in res.findings} >= set(exp["alerts"]["findings"])


def test_long_words_end_to_end(tr):
    """12-17 L5: 줄보다 긴 낱말(문장부호·전체 대문자·하이픈 복합어·URL·이메일)이 든 원고를 실제 엔진으로 끝까지."""
    import sys
    sys.path.insert(0, str(ROOT))   # helpers.py (12-24 시험 폴더를 평평하게)
    from test_long_word_split import LONG_CANDS, LONG_DOC, assert_long_doc_ok

    for cands in (None, LONG_CANDS):
        for width in (40, 21):
            assert_long_doc_ok(api.run(LONG_DOC, tr, hyphenation=cands,
                                             overrides={"page": {"cells_per_line": width}}))

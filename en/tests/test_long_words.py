"""긴 낱말 — 나눌 자리 후보 → 조각 재점역 → ⠤ → 실패 시 FORCED_SPLIT (할 일 2-2, 2차 기획서 4.2).

하이픈 사전(C-7)이 정해지기 전이라 후보(음절)를 시험 데이터로 직접 준다.
UEB 예시: 14_section10_contractions.md:4200-4201(meningitis), 4320-4321(unbecoming).
"""
import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.layout import lines
from en_braille_formats import translate as translators

DICT = translators.DictTranslator({
    "meningitis": "⠍⠢⠔⠛⠊⠞⠊⠎", "men": "⠍⠢", "ingitis": "⠔⠛⠊⠞⠊⠎",
    "unbecoming": "⠥⠝⠃⠑⠉⠕⠍⠬", "un": "⠥⠝", "becoming": "⠃⠑⠉⠕⠍⠬",
    "but": "⠃", "ter": "⠞⠻", "butter": "⠃⠥⠞⠞⠻", "butt": "⠃⠥⠞⠞", "er": "⠻",
})
CANDIDATES = {"meningitis": ["men", "in", "gi", "tis"], "unbecoming": ["un", "be", "com", "ing"],
              "butter": ["but", "ter"]}


@pytest.fixture
def divide():
    return lines.make_divider(DICT, CANDIDATES)


@pytest.mark.parametrize("word, upper, lower", [
    ("meningitis", "⠍⠢⠤", "⠔⠛⠊⠞⠊⠎"),
    ("unbecoming", "⠥⠝⠤", "⠃⠑⠉⠕⠍⠬"),
])
def test_ueb_examples(divide, word, upper, lower):
    braille = DICT.translate([word])[0]
    ln = lines.make_line(braille, 1, 5, divide=divide)
    assert ln.text == upper and ln.rest == lower
    assert ln.split.original == braille and not ln.split.forced


def test_piece_that_becomes_a_wordsign_is_rejected(divide):
    """조각이 단독 낱말 축약과 같아지면(but → ⠃) 다른 자리에서 나눈다. 다른 자리가 없으면 강제 분할."""
    ln = lines.make_line("⠃⠥⠞⠞⠻", 1, 4, divide=divide)
    assert ln.split.forced


def test_unknown_word_is_forced_split(divide):
    """원문 대응이 없는 낱말: 칸 경계에서 나누되 끝에 ⠤ (12-17 L1 — 전에는 ⠤ 없이 5칸에서 잘랐음)."""
    ln = lines.make_line("⠭" * 12, 1, 5, divide=divide)
    assert ln.text == "⠭" * 4 + "⠤" and ln.rest == "⠭" * 8 and ln.split.forced


def test_through_api_records_findings_and_preserves_braille():
    ir = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": "meningitis"},
                               {"type": "para", "text": "xxxxxxxxxxxx"}]}
    tr = DICT.merged(translators.DictTranslator({"xxxxxxxxxxxx": "⠭" * 12}))
    res = api.run(ir, tr, overrides={"page": {"cells_per_line": 9}},
                        hyphenation=CANDIDATES, end_statement=False)
    assert res.pages[0][0] == "⠍⠢⠔⠛⠊⠞⠊⠎"                 # 9칸이면 나누지 않음
    res = api.run(ir, tr, overrides={"page": {"cells_per_line": 7}},
                        hyphenation=CANDIDATES, end_statement=False)
    assert res.pages[0][0] == "⠍⠢⠤" and res.pages[0][1] == "⠔⠛⠊⠞⠊⠎"
    # x 12칸 낱말: 3칸에서 시작해 4칸+⠤, 이월 줄에 6칸+⠤, 나머지 2칸 (12-17 L1부터 조각마다 ⠤)
    assert [a.code for a in res.findings] == ["FORCED_SPLIT", "FORCED_SPLIT"]
    assert all(ln.rstrip("⠀").endswith("⠤") for ln in res.pages[0][2:4])
    assert res.preserve_ok, res.preserve_problems

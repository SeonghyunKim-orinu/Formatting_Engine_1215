"""사전 번역기 (할 일 1-4). ueb-api와 같은 약속(Translator)을 따른다."""
from pathlib import Path

import pytest

from en_braille_formats.translate import translators
from en_braille_formats.common.brf import to_unicode as U

CSV = Path(__file__).resolve().parents[3] / "data" / "보이지 않아도 괜찮아_점자정렬.csv"


def test_exact_entries_and_batch_order():
    t = translators.DictTranslator({"cells.": U("cells4"), "The End": U(",! ,5d")})
    assert t.translate(["The End", "cells."]) == [U(",! ,5d"), U("cells4")]


def test_missing_text_is_error():
    t = translators.DictTranslator({"a": U("a")})
    with pytest.raises(translators.TranslationMissing, match="nothing here"):
        t.translate(["nothing here"])


def test_paragraph_from_sentences_joined_by_blank_cell():
    t = translators.DictTranslator({"It is.": U(",x is4"), "So it goes.": U(",s x g\\s4")})
    assert t.translate(["It is. So it goes."]) == [U(",x is4") + "⠀" + U(",s x g\\s4")]


def test_brf_spaces_become_blank_cells():
    t = translators.DictTranslator.from_brf({"a b": "a b"})
    assert t.translate(["a b"]) == ["⠁⠀⠃"]


def test_satisfies_protocol():
    assert isinstance(translators.DictTranslator({}), translators.Translator)


@pytest.mark.skipif(not CSV.exists(), reason="샘플 동화책 정렬 CSV가 저장소 밖(../data)에 없음")
def test_sample_book_csv():
    t = translators.DictTranslator.from_csv(CSV)
    assert len(t) == 119
    first = "It’s Okay Even If You Can’t See is a special story created by the mole friends who live in mole mole Village, an underground village with a braille library."
    out = t.translate([first])[0]
    assert out.startswith("⠠⠭⠄⠎⠀⠠⠕⠅⠁⠽") and " " not in out

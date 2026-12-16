"""쪽 번호 문자열 (할 일 1-3). 지침 예시는 tests/test_golden.py에서 정답 파일로 시험한다."""
import pytest

from en_braille_formats.layout import numbers
from en_braille_formats.common.brf import to_unicode as U


@pytest.mark.rule("R01-092")
def test_plain_print_page():
    assert numbers.print_label("21") == U("#ba")


@pytest.mark.rule("R01-112")
@pytest.mark.rule("R01-113")
@pytest.mark.parametrize("cont, prefix", [(1, "a"), (2, "b"), (26, "z"), (27, "aa"), (28, "bb"), (52, "zz"), (53, "aaa")])
def test_r01_112_113_continuation_letters(cont, prefix):
    assert numbers.cont_letters(cont) == U(prefix)
    assert numbers.print_label("21", cont=cont) == U(prefix + "#ba")


@pytest.mark.rule("R01-118")
@pytest.mark.rule("R01-120")
@pytest.mark.rule("R01-121")
def test_combined_and_facing():
    assert numbers.print_label("25", "29") == U("#be-#bi")
    assert numbers.print_label("44", "45", cont=1) == U("a#dd-#de")


@pytest.mark.rule("R01-137")
@pytest.mark.rule("R01-138")
@pytest.mark.rule("R01-139")
def test_braille_page_numbers():
    assert numbers.braille_label(1) == U("#a")
    assert numbers.braille_label(12) == U("#ab")
    assert numbers.braille_label(3, "t") == U("t#c")
    assert numbers.braille_label(3, "p") == U("p#c")
    with pytest.raises(ValueError):
        numbers.braille_label(0)
    with pytest.raises(ValueError):
        numbers.braille_label(1, "x")


def test_letter_after_digits_needs_grade1_indicator():
    assert numbers.print_label("12a") == U("#ab;a")
    assert numbers.print_label("12k") == U("#abk")


def test_lowercase_roman():
    assert numbers.print_label("iv") == U("iv")


@pytest.mark.rule("R01-124")
def test_r01_124_hyphen_reported():
    assert numbers.omitted_hyphen("6-12") is True
    assert numbers.omitted_hyphen("I–65") is True
    assert numbers.omitted_hyphen("IV49") is False


def test_bad_label():
    with pytest.raises(ValueError):
        numbers.print_label("")
    with pytest.raises(ValueError):
        numbers.print_label("1?")
    with pytest.raises(ValueError):
        numbers.print_label("1", cont=-1)

"""긴 낱말을 나눌 때 번역기를 부르는 횟수 (12-24 실제 ueb-api 확인 후속).

ueb-api에서는 translate 한 번이 요청 하나(시간당 1,000번 한도)다. 나눌 자리 후보를 하나씩 보내지 않고 묶어 보낸다.
묶어도 고르는 자리와 점자는 하나씩 보낼 때와 같아야 한다.
"""
import pytest

from en_braille_formats.layout import lines
from en_braille_formats.translate.translators import TranslatorError

CELL = {c: chr(0x2800 + v) for c, v in zip("abcdefgh", (1, 3, 9, 25, 17, 11, 27, 19))}
WORD = "abcdefgh" * 8


class Counting:
    """글자마다 한 칸. 부른 횟수와 보낸 글을 센다. bad가 든 글은 점역하지 못한다."""

    def __init__(self, bad=None, error=TranslatorError):
        self.calls, self.sent, self.bad, self.error = 0, [], bad, error

    def translate(self, texts):
        self.calls += 1
        self.sent += texts
        if self.bad and any(self.bad(t) for t in texts):
            raise self.error("점역 못 함")
        return ["".join(CELL[c] for c in t) for t in texts]


def _divide(tr, word=WORD, **kw):
    brl = "".join(CELL[c] for c in word)
    return lines.make_divider(tr, sources=[(word, brl)], **kw), brl


def test_candidates_are_sent_together():
    """64자 낱말을 10칸으로 나눌 때 후보 50여 개를 하나씩 보내지 않는다."""
    tr = Counting()
    divide, brl = _divide(tr)
    up, low = divide(brl, 10)
    assert (up, low) == (brl[:9] + "⠤", brl[9:])          # 가장 뒤 자리 그대로
    assert tr.calls <= 3                                   # 원문 확인 1 + 후보 묶음


def test_same_piece_is_not_sent_twice():
    """아랫조각을 다시 나눌 때 이미 받은 조각은 다시 보내지 않는다."""
    tr = Counting()
    divide, brl = _divide(tr)
    while len(brl) > 10:
        _, brl = divide(brl, 10)
    assert len(tr.sent) == len(set(tr.sent))


def test_dictionary_words_are_sent_together():
    tr = Counting()
    lines.make_divider(tr, {w: [w[:2], w[2:]] for w in ("abcd", "bcde", "cdef", "defg")})
    assert tr.calls == 1


@pytest.mark.parametrize("error", [TranslatorError, KeyError])
def test_unused_piece_that_fails_does_not_spoil_the_word(error):
    """쓰지 않을 후보 하나가 점역되지 않아도 결과는 하나씩 보낼 때와 같다 (묶음이 실패하면 하나씩)."""
    tr = Counting(bad=lambda t: t == WORD[:3], error=error)  # 10칸에서는 그 앞 자리(9자)에서 끝남
    divide, brl = _divide(tr)
    assert divide(brl, 10) == (brl[:9] + "⠤", brl[9:])


def test_needed_piece_that_fails_is_still_an_error():
    """실제로 써 볼 조각이 점역되지 않으면 전처럼 오류를 숨기지 않는다."""
    divide, brl = _divide(Counting(bad=lambda t: t == WORD[:20]))
    with pytest.raises(TranslatorError):
        divide(brl, 10)

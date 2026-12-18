"""추적(check/trace) 시험 — 결과 쪽의 칸 → 블록 점자 위치 → 원문 낱말·문장 (12-18 확인 대시보드 2-1).

format_ir(trace=True)가 돌려주는 Result.trace를 본다. 기존 결과(BRF)는 trace와 상관없이 같아야 한다.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import BLANK, to_unicode
from en_braille_formats.translate import translators

BIRD_IR = {"meta": {"title": "Bird Count"}, "body": [
    {"type": "page", "n": "12"},
    {"type": "heading", "level": 2, "text": "Winter Birds"},
    {"type": "para", "text": "Every winter, people count the birds in the park."},
    {"type": "footnote", "mark": "*", "text": "Data from 2025."},
    {"type": "para", "text": "Volunteers walk slowly"},
    {"type": "page", "n": "13"},
    {"type": "para", "text": "and write down every bird they see.", "cont": True, "join": "space"},
    {"type": "list", "items": [{"text": "robin"}, {"text": "crow"}]},
    {"type": "table"}]}

# README의 Bird Count를 LocalUebTranslator로 점역한 결과 (12-18 확인)
BIRD_DICT = {
    "Bird Count": "⠠⠃⠊⠗⠙⠀⠠⠉⠨⠞",
    "Winter Birds": "⠠⠺⠔⠞⠻⠀⠠⠃⠊⠗⠙⠎",
    "Every winter, people count the birds in the park.": "⠠⠑⠀⠺⠔⠞⠻⠂⠀⠏⠀⠉⠨⠞⠀⠮⠀⠃⠊⠗⠙⠎⠀⠔⠀⠮⠀⠏⠜⠅⠲",
    "*Data from 2025.": "⠐⠔⠠⠙⠁⠞⠁⠀⠋⠀⠼⠃⠚⠃⠑⠲",
    "Volunteers walk slowly": "⠠⠧⠕⠇⠥⠝⠞⠑⠻⠎⠀⠺⠁⠇⠅⠀⠎⠇⠪⠇⠽",
    "and write down every bird they see.": "⠯⠀⠺⠗⠊⠞⠑⠀⠙⠪⠝⠀⠑⠀⠃⠊⠗⠙⠀⠮⠽⠀⠎⠑⠑⠲",
    "Volunteers walk slowly and write down every bird they see.":
        "⠠⠧⠕⠇⠥⠝⠞⠑⠻⠎⠀⠺⠁⠇⠅⠀⠎⠇⠪⠇⠽⠀⠯⠀⠺⠗⠊⠞⠑⠀⠙⠪⠝⠀⠑⠀⠃⠊⠗⠙⠀⠮⠽⠀⠎⠑⠑⠲",
    "robin": "⠗⠕⠃⠔",
    "crow": "⠉⠗⠪",
}


class LetterTr:
    """글자 하나 → 점자 한 칸 (BRF 문자표). 어떤 조각이든 점역하므로 긴 낱말 나누기도 된다."""

    def translate(self, texts, math_mode=None):
        return [to_unicode(t.lower()) for t in texts]


def _run(data, tr, **over):
    return api.format_ir(data, tr, overrides=over or None, trace=True)


def _word_at(t, page, line, col):
    """결과 칸(1부터 쪽·줄·칸) → (단위, 낱말) 또는 None."""
    ref = t.cells[page - 1][line - 1][col - 1]
    if ref is None or ref[0] != "w":
        return None
    u = t.units[ref[1]]
    return u, u.words[ref[2]]


def test_trace_bird_count_words():
    """작은 IR에서 낱말 대응: 쪽의 칸 → 원문 낱말·문장, 낱말 → 점자 묶음."""
    res = _run(BIRD_IR, translators.DictTranslator(BIRD_DICT), page={"cells_per_line": 24, "lines_per_page": 12})
    t = res.trace
    assert t is not None
    # 1쪽 4줄: 들여쓴 단락 3칸 시작 → ⠠⠑(Every) 3~4칸, ⠺⠔⠞⠻⠂(winter,) 6~10칸
    u, w = _word_at(t, 1, 4, 6)
    assert (u.node, u.kind, w.text, w.braille, w.sentence) == (2, "para_indented", "winter,", "⠺⠔⠞⠻⠂", 0)
    assert [c for c in w.cells] == [(1, 4, c) for c in range(6, 11)]
    assert _word_at(t, 1, 4, 3)[1].text == "Every"
    # 낱말 수가 같은 블록은 모두 낱말 단위
    assert all(u.mode == "word" for u in t.units if u.kind != "termination")
    fn = next(u for u in t.units if u.kind == "footnote")
    assert [w.text for w in fn.words] == ["*Data", "from", "2025."]
    assert t.coverage == pytest.approx(1.0)


def test_trace_does_not_change_result():
    """trace=True여도 BRF·쪽·알림은 그대로."""
    tr = translators.DictTranslator(BIRD_DICT)
    a = api.format_ir(BIRD_IR, tr)
    b = api.format_ir(BIRD_IR, tr, trace=True)
    assert a.trace is None
    assert (a.brf, a.pages, a.lint, a.preserve_problems) == (b.brf, b.pages, b.lint, b.preserve_problems)
    assert [x.code for x in a.findings + a.asks] == [x.code for x in b.findings + b.asks]


def test_trace_paragraph_across_pages():
    """점자 쪽을 넘는 단락: 낱말 번호가 쪽을 건너 이어지고, 모든 낱말이 결과 칸을 갖는다."""
    text = " ".join(f"w{k:02d}" for k in range(60))           # 4칸 낱말 60개
    data = {"body": [{"type": "para", "text": text}]}
    res = _run(data, LetterTr(), page={"cells_per_line": 20, "lines_per_page": 6})
    t = res.trace
    assert len(res.pages) > 2
    u = t.units[0]
    assert u.mode == "word" and len(u.words) == 60
    pages = [w.cells[0][0] for w in u.words]
    assert pages == sorted(pages) and pages[-1] > 2
    # 각 낱말의 칸은 그 쪽·줄의 점자와 같다
    for w in u.words:
        got = "".join(res.pages[p - 1][ln - 1][c - 1] for p, ln, c in w.cells)
        assert got == w.braille
    assert t.coverage == pytest.approx(1.0)


def test_trace_split_word_both_pieces_same_word():
    """줄 끝에서 나뉜 낱말(강제 분할 포함): 두 줄의 조각이 같은 낱말, 줄 끝 ⠤는 엔진 요소."""
    data = {"body": [{"type": "para", "style": "blocked", "text": "ab abcdefghijklmnopqrstuvw cd"}]}
    res = _run(data, LetterTr(), page={"cells_per_line": 12, "lines_per_page": 25})
    t = res.trace
    u = t.units[0]
    assert u.mode == "word"
    long = u.words[1]
    lines_of_word = sorted({(p, ln) for p, ln, _ in long.cells})
    assert len(lines_of_word) >= 2                              # 두 줄 이상에 걸침
    hyphens = [e for e in t.elements if e.kind == "line_hyphen"]
    assert hyphens and all(e.word == (0, 1) for e in hyphens)
    for e in hyphens:                                           # ⠤ 칸은 낱말이 아니라 엔진 요소
        for p, ln, c in e.cells:
            assert t.cells[p - 1][ln - 1][c - 1] == ("e", e.id)
    assert t.coverage == pytest.approx(1.0)


def test_trace_engine_elements_are_not_words():
    """쪽 번호·원본 쪽 번호·쪽 바뀜 표시·각주 구분선·권 끝 문구·서명 줄은 낱말로 잡히지 않는다."""
    res = api.format_ir(BIRD_IR, translators.DictTranslator(BIRD_DICT),
                        overrides={"page": {"cells_per_line": 24, "lines_per_page": 12}}, trace=True)
    t = res.trace
    kinds = {e.kind for e in t.elements}
    assert {"braille_page", "print_page", "page_indicator", "footnote_separator", "end_statement",
            "title"} <= kinds
    for e in t.elements:
        for p, ln, c in e.cells:
            assert t.cells[p - 1][ln - 1][c - 1] == ("e", e.id)
            assert res.pages[p - 1][ln - 1][c - 1] != BLANK
    # 1쪽 1줄 끝 ⠼⠁⠃ = 원본 12쪽 번호
    pp = next(e for e in t.elements if e.kind == "print_page" and e.cells[0][0] == 1)
    assert "".join(res.pages[0][0][c - 1] for _, _, c in pp.cells) == "⠼⠁⠃"
    # 결과의 점자 칸은 모두 낱말·블록·엔진 요소 중 하나로 설명된다
    for p, page in enumerate(res.pages, 1):
        for ln, line in enumerate(page, 1):
            for c, ch in enumerate(line, 1):
                if ch != BLANK:
                    assert t.cells[p - 1][ln - 1][c - 1] is not None, (p, ln, c)


def test_trace_falls_back_to_block_when_counts_differ():
    """원문 낱말 수와 점자 묶음 수가 다르면 억지로 맞추지 않고 블록 단위로 낮춘다(사유를 남김)."""
    data = {"body": [{"type": "para", "text": "one two three"}]}
    tr = translators.DictTranslator({"one two three": "⠕⠝⠑⠀⠞⠺⠕"})
    t = _run(data, tr).trace
    u = t.units[0]
    assert u.mode == "block" and "낱말 수" in u.reason
    assert t.cells[0][0][2] == ("u", 0)
    assert t.coverage == 0.0


def test_trace_sentences():
    """문장 번호: . ! ? 뒤에서 새 문장 (약어 오차는 허용)."""
    data = {"body": [{"type": "para", "text": "Go now. Who? Yes! ok"}]}
    t = _run(data, LetterTr()).trace
    assert [w.sentence for w in t.units[0].words] == [0, 0, 1, 2, 3]

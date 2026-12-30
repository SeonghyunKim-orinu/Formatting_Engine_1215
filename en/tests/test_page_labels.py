"""원본 쪽 번호와 인쇄 PDF의 이상한 입력 — 12-17 검증 P1~P3.

알림 코드는 새로 만들지 않는다(12-17 사용자 결정): 스캔 PDF·번호가 거꾸로·되풀이는 PAGE_COUNT_MISMATCH(asks).
- P1 글 층 없는 PDF(스캔본): 쪽 글이 거의 비어 있으면 쪽 경계를 정할 수 없음 → 알림 없이 틀렸음
- P2 원본 쪽 번호가 거꾸로(5 → 3)·되풀이(5 → 5) → 알림 없었음
- P3 번호가 지나치게 길면 오류 문구가 원인을 말하지 않았음(「시작 칸 3이 … -3」)
"""
import pytest

from en_braille_formats import pipeline as api
from en_braille_formats.structure import pdfpages



class Plain:
    def translate(self, texts):
        from en_braille_formats.brf import to_unicode
        return [to_unicode("".join(c for c in t.upper() if c.isalnum() or c == " ")) for t in texts]


def page(n, **k):
    return {"type": "page", "n": n, **k}


def para(t="text here"):
    return {"type": "para", "text": t}


def run(*body):
    return api.run({"meta": {}, "body": list(body)}, Plain(), end_statement=False)


def mismatch(res):
    return [a for a in res.asks if a.code == "PAGE_COUNT_MISMATCH"]


# ---- P1 스캔 PDF ---------------------------------------------------------------------------------

DATA = {"meta": {}, "body": [page("1"), para("Alpha beta gamma delta."), para("Epsilon zeta eta theta.")]}


@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("pages", [["", "", ""], ["", "  ", "\n"], ["Alpha beta gamma delta.", "", "", ""]],
                         ids=["all-empty", "whitespace", "mostly-empty"])
def test_p1_pdf_without_text_layer_asks(pages):
    _, alerts = pdfpages.place_pages(DATA, pages, expected=len(pages))
    got = [a for a in alerts if a[0] == "PAGE_COUNT_MISMATCH"]
    assert got and any("글" in a[3] and "스캔" in a[3] for a in got), alerts


@pytest.mark.rule("R01-092")
def test_p1_one_blank_page_among_text_pages_is_not_a_scan():
    pages = ["Alpha beta gamma delta.", "", "Epsilon zeta eta theta."]
    _, alerts = pdfpages.place_pages(DATA, pages, expected=3)
    assert not any("스캔" in a[3] for a in alerts), alerts


# ---- P2 거꾸로·되풀이 ------------------------------------------------------------------------------

@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("seq, word", [
    (["5", "3"], "거꾸로"), (["5", "5"], "되풀이"), (["iii", "ii"], "거꾸로"), (["x", "x"], "되풀이"),
    (["1", "2", "10", "4"], "거꾸로"),
])
def test_p2_backward_or_repeated_print_numbers_ask(seq, word):
    body = []
    for n in seq:
        body += [page(n), para()]
    got = mismatch(run(*body))
    assert len(got) == 1 and word in got[0].message, got


@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("seq", [["1", "2", "3"], ["i", "ii", "1", "2"], ["3", "5"], ["9", "10", "11"]],
                         ids=["plain", "roman-then-arabic", "skipped", "digits-grow"])
def test_p2_normal_sequences_do_not_ask(seq):
    body = []
    for n in seq:
        body += [page(n), para()]
    assert mismatch(run(*body)) == []


@pytest.mark.rule("R01-092")
def test_p2_combined_pages_use_last_number():
    assert mismatch(run(page("5", kind="combined", last="6"), para(), page("7"), para())) == []
    got = mismatch(run(page("5", kind="combined", last="8"), para(), page("7"), para()))
    assert got and "거꾸로" in got[0].message


# ---- P3 지나치게 긴 번호 ---------------------------------------------------------------------------

@pytest.mark.rule("R01-094")
@pytest.mark.parametrize("n", ["x" * 40, "1" * 40, "a" * 40])   # 12-29 W52: 한 줄보다 긴 번호만 멈춤
def test_p3_too_long_label_says_why(n):
    res = run(page("1"), para(), page(n), para())
    assert res.engine_errors and any("원본 쪽 번호" in e and "너무 깁니다" in e for e in res.engine_errors), \
        res.engine_errors


@pytest.mark.rule("R01-094")
def test_p3_long_but_usable_label_is_fine():
    res = run(page("1"), para(), page("x" * 20), para("some words here " * 10))
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok


# ---- 좁은 지면 (12-29 W52) ------------------------------------------------------------------------------
# 1줄에 원본 쪽 번호와 블록 시작 칸이 함께 들어가지 않으면 1줄은 번호만, 본문은 2줄부터. 예전에는 BRF가 없었다.
# 예전에도 BRF가 나오던 지면·번호는 결과가 그대로다(번호만의 줄은 놓을 블록이 실제로 걸릴 때만).

def _narrow(cells, lines, *body, title=None):
    from en_braille_formats import config
    cfg = config.load(overrides={"page": {"cells_per_line": cells, "lines_per_page": lines}})
    return api.run({"meta": {"title": title}, "body": list(body)}, Plain(), cfg, end_statement=False)


@pytest.mark.rule("R01-094")
@pytest.mark.parametrize("cells, lines", [(12, 4), (14, 6), (16, 5)])
@pytest.mark.parametrize("first", [page("1885"), page("1885", kind="combined", last="1886"), page("xviii")])
def test_w52_narrow_page_puts_label_alone_on_line_one(cells, lines, first):
    res = _narrow(cells, lines, first, {"type": "heading", "level": 1, "text": "act"},
                  para("ab cd ef gh ij kl mn op " * 4), page("1887"), para("more words here " * 5))
    assert res.engine_errors == [] and res.preserve_ok, res.engine_errors
    from en_braille_formats.brf import to_brf
    for p in res.pages:
        line = to_brf(p[0]).rstrip()
        words = line.split()
        if len(words) > 1 and line.endswith(words[-1]):          # 1줄에 글과 번호가 함께면 번호 앞 빈칸 3칸 이상
            assert line[: -len(words[-1])].endswith("   ")
        assert len(line) <= cells


@pytest.mark.rule("R01-094")
def test_w52_label_only_line_and_body_from_line_two():
    """결합 번호가 1줄을 다 차지하면(12칸에 11칸) 1줄은 번호만, 본문은 2줄부터."""
    from en_braille_formats.brf import to_brf
    res = _narrow(12, 6, page("1885", kind="combined", last="1886"), para("ab cd ef gh " * 3))
    p = [to_brf(ln) for ln in res.pages[0]]
    assert res.engine_errors == [] and len(p[0].split()) == 1 and p[0].strip().startswith("#AHHE"), p
    assert p[1].strip().startswith("AB")


@pytest.mark.rule("R01-094")
def test_w52_block_start_beyond_label_room_moves_to_line_two():
    """1줄에 칸은 남지만 놓을 블록의 시작 칸(cell-5 제목)이 번호 자리에 걸리면 그 블록부터 2줄에."""
    from en_braille_formats.brf import to_brf
    res = _narrow(12, 6, page("1885"), {"type": "heading", "level": 2, "text": "sub"}, para("ab cd ef gh " * 3))
    p = [to_brf(ln) for ln in res.pages[0]]
    assert res.engine_errors == [] and p[0].split() == ["#AHHE"] and p[1] == "    SUB", p
    res = _narrow(12, 6, page("1885"), para("ab cd ef gh " * 3))      # 들여 쓴 단락 첫 낱말은 1줄에 들어감
    assert to_brf(res.pages[0][0]).split() == ["AB", "#AHHE"]


@pytest.mark.rule("R01-094")
def test_w52_wide_page_unchanged():
    """40칸에서는 같은 번호가 1줄에 본문과 함께 (바뀌지 않음)."""
    from en_braille_formats.brf import to_brf
    res = run(page("1885"), para("ab cd ef gh " * 3))
    first = to_brf(res.pages[0][0])
    assert first.strip().startswith("AB") and first.endswith("#AHHE")


@pytest.mark.rule("R01-094")
def test_w52_short_label_on_narrow_page_stays_on_line_one():
    from en_braille_formats.brf import to_brf
    res = _narrow(16, 5, page("5"), para("ab cd ef gh " * 3))
    first = to_brf(res.pages[0][0])
    assert first.strip().startswith("AB") and first.endswith("#E")


@pytest.mark.rule("R01-094")
def test_w52_relabel_on_empty_page_follows_new_label():
    """본문 없는 쪽 뒤 새 원본 쪽(R01-092)으로 1줄 번호가 결합 번호로 길어져 1줄을 다 차지하면 1줄은 번호만."""
    from en_braille_formats.brf import to_brf
    res = _narrow(12, 6, page("1885"), page("1886"), para("ab cd ef gh " * 3))
    p = [to_brf(x) for x in res.pages[0]]
    assert res.engine_errors == [] and len(p[0].split()) == 1 and p[1].strip().startswith("AB"), p
    res = _narrow(16, 6, page("5"), page("7"), para("ab cd ef gh " * 3))
    p = [to_brf(x) for x in res.pages[0]]
    assert p[0].strip().startswith("AB") and p[0].endswith("#E-#G"), p      # 짧은 결합 번호는 1줄에 본문과 함께


@pytest.mark.rule("R01-094")
def test_w52_title_page_with_long_label():
    from en_braille_formats.brf import to_brf
    res = _narrow(12, 6, page("1885", kind="combined", last="1886"), para("ab cd ef gh " * 3), title="act")
    p = [to_brf(ln) for ln in res.pages[0]]
    assert res.engine_errors == [] and len(p[0].split()) == 1 and p[1].strip() == "ACT"


@pytest.mark.rule("R01-094")
def test_w52_last_line_too_short_for_start_column_is_left_blank():
    """12칸에서 마지막 줄(점자 쪽 번호 자리)에 cell-7이 시작할 칸이 없으면 그 줄은 비우고 다음 쪽으로."""
    from en_braille_formats.brf import to_brf
    body = [page("1")]
    for k in range(4):
        body += [{"type": "heading", "level": 3, "text": f"h{k}"}, para("ab cd")]
    res = _narrow(12, 4, *body)
    assert res.engine_errors == [] and res.preserve_ok, res.engine_errors
    for pg in res.pages:
        last = to_brf(pg[-1]).split()
        assert len(last) <= 1 or not last[0].startswith(",H")


@pytest.mark.rule("R01-026")
def test_w52_termination_line_fits_a_narrow_page():
    """종결선은 가운데 한 덩이 — 12칸 지면에서는 가운데 양옆 빈칸을 뺀 길이로 줄여 하이픈으로 나누지 않는다 (12-29 마무리)."""
    from en_braille_formats.brf import to_brf
    res = _narrow(12, 6, page("1"), para("ab cd"), {"type": "break", "kind": "termination"}, para("ef gh"))
    term = [to_brf(ln).strip() for p in res.pages for ln in p if '"3' in to_brf(ln)]
    assert term == ['"33333'] and not res.lint and res.preserve_ok


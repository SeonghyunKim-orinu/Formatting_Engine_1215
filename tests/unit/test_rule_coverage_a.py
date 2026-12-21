"""시험 없던 활용 규칙 중 A(지금 시험할 수 있는 것)의 시험 (12-21 /cover-rules, docs/rule_coverage.md). 12-16 채우기는 test_rule_coverage.py.

규칙 문장은 rule/NN_*.md, 근거는 통합본 §. 엔진이 틀리던 것은 xfail strict로 먼저 커밋한 뒤 고쳤다.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.layout import numbers
from en_braille_formats.common.brf import BLANK, to_unicode as U
from helpers import B, M, run

IND = "⠤"


class Tr:
    """원문 낱말(a~z) → 같은 글자의 점자. 낱말 사이 빈칸은 U+2800. 수식 모드를 기록한다."""

    def __init__(self):
        self.modes = []

    def translate(self, texts, math_mode=None):
        self.modes += [(t, math_mode) for t in texts]
        return [BLANK.join(U(w) for w in t.lower().replace("\\(", " ").replace("\\)", " ").split()) for t in texts]


def _doc(body, **meta):
    return {"meta": {"language": "en", "title": None, "running_head": None, **meta}, "body": body}


def _indicators(page):
    return [i for i, ln in enumerate(page) if ln.startswith(IND * 3)]


# ---- R01-114 · R01-117: 결합 쪽 번호 (§1.11.8) ------------------------------------------------------
@pytest.mark.rule("R01-114")
def test_r01_114_first_page_combined_number_at_right_margin():
    """§1.11.8 a: 본문 첫 쪽이 i·1로 시작하지 않으면 앞선 쪽을 포함한 결합 번호(i-v, 1-5)를 1줄 오른쪽 끝에.
    어느 쪽부터 결합할지는 원고를 보고 정함(IR page kind=combined) — 엔진은 그 번호를 첫 점자 쪽 1줄 끝에 놓는다."""
    res, pages = run([M("i", "v", kind="combined"), B("para_indented", "text here")])
    assert pages[0][0].endswith(numbers.print_label("i", "v"))
    assert not _indicators(pages[0])


@pytest.mark.rule("R01-117")
def test_r01_117_heading_only_page_combines_with_following_text():
    """§1.11.8 b: 제목(책 제목·부·단원·장)만 있는 쪽은 뒤따르는 본문과 한 점자 쪽에 합치고 결합 번호로 (Sample 1-3: 4-5)."""
    res, pages = run([M("4"), B("heading_center", "unit one"), M("5"), B("para_indented", "text here")])
    assert res.pages[0].print_label == numbers.print_label("4", "5")
    assert not _indicators(pages[0])


@pytest.mark.rule("R01-117")
def test_r01_117_several_heading_only_pages():
    """§1.11.8 b: 제목만 있는 쪽이 여럿이면(부 → 단원) 모두 다음 본문 쪽과 결합."""
    res, pages = run([M("3"), B("heading_center", "part one"), M("4"), B("heading_cell5", "unit one"),
                      M("5"), B("para_indented", "text here")])
    assert res.pages[0].print_label == numbers.print_label("3", "5")
    assert not _indicators(pages[0])


@pytest.mark.rule("R01-117")
@pytest.mark.rule("R01-115")
def test_r01_117_not_combined_across_numbering_systems():
    """§1.11.8: 로마 숫자와 아라비아 숫자는 결합하지 않음 — 제목만 있는 ix쪽 뒤 1쪽은 쪽 바뀜 표시로."""
    res, pages = run([M("ix"), B("heading_center", "part one"), M("1"), B("para_indented", "text here")])
    assert res.pages[0].print_label == numbers.print_label("ix")
    assert len(_indicators(pages[0])) == 1


def test_heading_page_with_text_is_not_combined():
    """제목 뒤에 본문이 있는 쪽은 그대로(쪽 바뀜 표시)."""
    res, pages = run([M("4"), B("heading_center", "unit one"), B("para_indented", "intro"),
                      M("5"), B("para_indented", "text here")])
    assert res.pages[0].print_label == numbers.print_label("4")
    assert len(_indicators(pages[0])) == 1


# ---- R01-125: 쪽 번호 앞 낱말 → 대문자 한 글자 (§1.13.1 d, Example 1-13) ------------------------------
@pytest.mark.rule("R01-125")
@pytest.mark.parametrize("print_, last, want", [
    ("Reference 1", None, "R1"),
    ("Reference 1", "Reference 6", "R1-6"),       # Example 1-13 「Reference 1-6 → R1-6」
    ("Lab 12", None, "L12"),
])
def test_r01_125_word_before_number_becomes_capital_letter(print_, last, want):
    first, _, rest = want.partition("-")
    assert numbers.print_label(print_, last) == numbers.print_label(first, rest or None)


@pytest.mark.rule("R01-125")
def test_r01_125_change_is_reported_for_transcribers_notes_page():
    """§1.13.1 d: 「이 변경을 전사자 주 쪽에 적는다」 — 전사자 주 쪽은 1차 범위 밖이라 알림(PAGE_LABEL_CHANGED)으로 넘긴다."""
    res = api.format_ir(_doc([{"type": "page", "n": "Reference 1"}, {"type": "para", "text": "text here"}]), Tr())
    assert res.pages[0][0].endswith(numbers.print_label("R1"))
    codes = [a.code for a in res.findings]
    assert "PAGE_LABEL_CHANGED" in codes


# ---- R01-018 · R01-020: 한 전사물 안 수식 부호 일관 (§1.2.6, §1.3.1) ----------------------------------
@pytest.mark.rule("R01-018")
@pytest.mark.rule("R01-020")
@pytest.mark.parametrize("mode", config.MATH_MODES)
def test_r01_018_one_math_code_for_the_whole_transcription(mode):
    """수학·과학 내용은 지정된 부호(UEB 또는 Nemeth)로, 한 전사물 안에서는 일관되게 — 설정 math_mode 하나가 문서의 모든
    수식 블록에 같이 쓰인다(12-17 M2). nemeth는 번역기 기본 모드라 인자 없이 보낸다."""
    tr = Tr()
    cfg = config.load(overrides={"translate": {"math_mode": mode}})
    api.format_ir(_doc([{"type": "page", "n": "1"},
                        {"type": "para", "text": "First \\(x + 1\\) here."},
                        {"type": "para", "text": "No math here."},
                        {"type": "para", "text": "Second \\(y = 2\\) there."}]), tr, cfg=cfg)
    used = {m or "nemeth" for t, m in tr.modes if "\\(" in t}
    assert used == {mode}
    assert all(m is None for t, m in tr.modes if "\\(" not in t)       # 수식 없는 블록은 기본 점역


# ---- R01-005 · R01-012: 옮길 수 없는 자료는 사람에게 넘김 (§1.1.5, §1.1.10) ----------------------------
@pytest.mark.rule("R01-005")
def test_r01_005_untranscribable_print_material_is_reported():
    """§1.1.5: 점자로 나타낼 수 없는 인쇄 자료는 독자에게 알린다 — 엔진은 배치하지 않은 표·그림을 알림으로 넘겨
    전사자가 전사자 주를 쓰게 한다(TABLE_SKIPPED·IMAGE_SKIPPED)."""
    res = api.format_ir(_doc([{"type": "page", "n": "1"}, {"type": "para", "text": "text here"},
                              {"type": "table"}, {"type": "image"}]), Tr())
    codes = {a.code for a in list(res.findings) + list(res.asks)}
    assert {"TABLE_SKIPPED", "IMAGE_SKIPPED"} <= codes


@pytest.mark.rule("R01-012")
def test_r01_012_nothing_to_transcribe_is_an_engine_error():
    """§1.1.10: 옮길 수 없는 인쇄물(거의 그림뿐인 책)은 의뢰 기관에 알린다 — 놓을 글이 없으면 쪽을 만들지 않고 engine_errors."""
    res = api.format_ir(_doc([{"type": "page", "n": "1"}, {"type": "image"}, {"type": "page", "n": "2"}, {"type": "image"}]), Tr())
    assert res.engine_errors and not res.brf


# ---- R01-076: 러닝 헤드로 쓰기에 너무 긴 제목 (§1.8.2 e) ---------------------------------------------
@pytest.mark.rule("R01-076")
def test_r01_076_too_long_running_head_is_asked():
    """§1.8.2 e: 제목이 러닝 헤드로 쓰기에 너무 길면 전사자가 줄여 쓴다 — 엔진은 줄이지 않고 RUNNING_HEAD_TOO_LONG으로 묻는다."""
    cfg = config.load(overrides={"page": {"running_head": True}})
    res = api.format_ir(_doc([{"type": "page", "n": "1"}, {"type": "para", "text": "text here " * 200}],
                             running_head="a very long running head " * 4), Tr(), cfg=cfg)
    assert "RUNNING_HEAD_TOO_LONG" in {a.code for a in res.asks}


# ---- R01-124: 쪽 번호의 인쇄 하이픈을 빼면 전사자 주 (§1.13.1 c, Example 1-12) --------------------------
@pytest.mark.rule("R01-124")
@pytest.mark.xfail(strict=True, reason="R01-124 아직: 하이픈을 뺀 사실을 알리지 않음")
@pytest.mark.parametrize("label", ["6-12", "I–65"])
def test_r01_124_omitted_print_hyphen_is_reported(label):
    """§1.13.1 c: 「인쇄 하이픈은 빼고, 이 변경을 전사자 주로 알린다」 — 전사자 주는 1차 범위 밖이라 PAGE_LABEL_CHANGED로 넘긴다
    (R01-125와 같은 코드, 12-21 사용자 결정)."""
    res = api.format_ir(_doc([{"type": "page", "n": label}, {"type": "para", "text": "text here"}]), Tr())
    assert res.pages[0][0].endswith(numbers.print_label(label))
    found = [a for a in res.findings if a.code == "PAGE_LABEL_CHANGED"]
    assert found and "R01-124" in found[0].rules


def test_plain_page_number_is_not_reported():
    """하이픈도 앞 낱말도 없는 쪽 번호는 알리지 않음."""
    res = api.format_ir(_doc([{"type": "page", "n": "12"}, {"type": "para", "text": "text here"}]), Tr())
    assert not [a for a in res.findings if a.code == "PAGE_LABEL_CHANGED"]

"""줄보다 긴 낱말 나누기 — 12-17 검증 L1~L4·L+ (`.claude/commands/fix-long-words.md`).

축약 기호 중간에서 줄을 끊을 수 없다(2차 과제 설계 주의점). 그래서 긴 낱말은 점자를 칸 수로 자르지 않고
**원문 글자 경계**에서 나눠 조각마다 다시 점역한다. 나눌 자리의 순서:
① 하이픈 사전 음절 자리 → ② 원문의 하이픈 자리(L4) → ③ 원문 글자 경계(FORCED_SPLIT).
원문 대응을 찾지 못한 낱말만 점자 칸 경계에서 나누고(FORCED_SPLIT, 「원문 대응」 설명), 그때도 끝에 ⠤를 둔다.

여러 칸 기호가 있는 작은 번역기(Mini)로 시험한다: ount ⠨⠞, tion ⠰⠝, 대문자 ⠠·⠠⠠, 낱말 첫머리 be ⠆·con ⠒·dis ⠲·com ⠤.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.check import lint
from en_braille_formats.common.brf import BLANK, to_unicode
from en_braille_formats.layout import lines
from en_braille_formats.layout.paginator import Placement
from en_braille_formats.translate import translators as T

HYPHEN = lines.HYPHEN
START = [("com", "⠤"), ("con", "⠒"), ("dis", "⠲"), ("be", "⠆")]     # 낱말 첫머리에서만 (UEB §10.6)
ANY = [("ount", "⠨⠞"), ("tion", "⠰⠝"), ("ing", "⠬"), ("er", "⠻"), ("in", "⠔")]
PUNCT = {",": "⠂", ".": "⠲", "-": "⠤", "/": "⠸⠌", "@": "⠈⠁", ":": "⠒", "!": "⠖", ";": "⠆", '"': "⠦", "*": "⠐⠔"}
PREFIX_CELLS = "⠠⠨⠸⠐⠘⠰⠈⠼"       # 여러 칸 기호의 첫 칸 — 줄 끝(⠤ 앞)에 홀로 남으면 기호가 갈린 것


def mini_word(w: str) -> str:
    letters = [c for c in w if c.isalpha()]
    caps = len(letters) >= 2 and all(c.isupper() for c in letters)
    out, i = ("⠠⠠" if caps else ""), 0
    while i < len(w):
        c = w[i]
        if c.isalpha():
            low = w[i:].lower()
            cap = "⠠" if c.isupper() and not caps else ""
            hit = None
            if i == 0:
                hit = next(((k, b) for k, b in START if low.startswith(k) and len(low) > len(k)
                            and low[len(k)].isalpha()), None)
            hit = hit or next(((k, b) for k, b in ANY if low.startswith(k)), None)
            if hit:
                out += cap + hit[1]
                i += len(hit[0])
            else:
                out += cap + to_unicode(c.upper())
                i += 1
        elif c in PUNCT:
            out += PUNCT[c]
            i += 1
        else:
            raise T.TranslationMissing(w)
    return out


class Mini:
    """작은 2급 번역기. 빈칸은 ueb-api처럼 U+0020으로 돌려준다."""

    def __init__(self):
        self.calls = 0

    def translate(self, texts):
        self.calls += 1
        return [" ".join(mini_word(w) for w in t.split(" ")) for t in texts]


TR = T.guarded(Mini())


def tb(s: str) -> str:
    return TR.translate([s])[0]


def divider(*sources: str, candidates=None):
    return lines.make_divider(TR, candidates or {}, sources=[(s, tb(s)) for s in sources])


def piece_cut(src: str, split: lines.Split) -> int | None:
    """나눈 꼴이 원문 src를 어느 글자에서 나눈 것인지. 윗조각 = T(위)+⠤(하이픈 자리면 T(위)), 아랫조각 = T(아래).

    대문자 낱말이면 아랫조각 첫머리 ⠠⠠는 붙지 않고, 이미 나눈 뒤의 조각(대문자 모드가 이어지는 자리)이면 윗조각에도
    붙지 않는다(UEB §8.4.4, F2) — 조각은 그 표시를 뗀 꼴과도 견준다."""
    caps = lines._all_caps(src)
    for i in range(1, len(src)):
        up, low = tb(src[:i]), tb(src[i:])
        ups = {up}
        if caps:
            low = low.removeprefix("⠠⠠").removeprefix("⠠")
            ups.add(up.removeprefix("⠠⠠").removeprefix("⠠"))
        if low == split.lower and any(u + HYPHEN == split.upper or (src[i - 1] == "-" and u == split.upper)
                                      for u in ups):
            return i
    return None


def walk(src: str, width: int, divide, **kw) -> list[lines.Line]:
    """낱말 하나를 줄마다 놓아 본다. 나눌 때마다 조각이 원문 조각의 점역인지 확인한다."""
    text, rest_src, out = tb(src), src, []
    while text:
        ln = lines.make_line(text, 1, width, divide=divide, **kw)
        assert len(ln.text) <= width
        out.append(ln)
        if ln.split is not None:
            i = piece_cut(rest_src, ln.split)
            assert i is not None, f"원문 {rest_src!r}의 조각 점역이 아님: {ln.split}"
            rest_src = rest_src[i:]
        text = ln.rest
    return out


def assert_line_ends(out: list[lines.Line]):
    for ln in out[:-1]:
        assert ln.text.endswith(HYPHEN), f"⠤ 없이 끊김: {ln.text}"
        assert ln.text[-2:-1] not in PREFIX_CELLS or ln.text[-2:-1] == "", f"여러 칸 기호가 갈림: {ln.text}"


# ---- L1 점자가 아니라 원문을 나눔 -------------------------------------------------------------------

@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("width", range(5, 21))
@pytest.mark.parametrize("word", ["counterrevolutionaries", "Internationalization", "accountingaccountant"])
def test_l1_forced_split_cuts_source_not_braille(word, width):
    """사전·하이픈 자리가 없으면 원문 글자 경계에서 나누고 조각마다 다시 점역 — 여러 칸 기호가 줄을 걸치지 않는다."""
    out = walk(word, width, divider(word))
    assert_line_ends(out)
    assert all(ln.split.forced for ln in out if ln.split is not None)


@pytest.mark.rule("R01-088")
def test_l1_repro_ount_does_not_span_lines():
    word = "Internationalization-and-counterrevolutionaries"
    out = walk(word, 20, divider(word))
    assert_line_ends(out)
    for a, b in zip(out, out[1:]):
        assert not (a.text.rstrip(HYPHEN).endswith("⠨") and b.text.startswith("⠞"))


@pytest.mark.rule("R01-088")
def test_l1_unmapped_word_keeps_signs_and_marks_hyphen():
    """원문 대응을 못 찾은 낱말(사용자 결정 12-17): 칸 경계에서 나누되 여러 칸 기호의 첫 칸 뒤는 피하고 끝에 ⠤."""
    word = "⠉⠨⠞" * 4
    ln = lines.make_line(word, 1, 3, divide=divider())
    assert ln.text == "⠉⠤" and ln.rest == word[1:]
    assert ln.split.forced and "원문 대응" in ln.split.note
    ln = lines.make_line(word, 1, 3)                                  # 나누기 함수가 없어도 같다
    assert ln.text == "⠉⠤" and ln.split.forced


@pytest.mark.rule("R01-088")
def test_l1_through_api_findings_preserve_and_line_ends():
    data = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": "so counterrevolutionaries rose"}]}
    res = api.format_ir(data, Mini(), overrides={"page": {"cells_per_line": 12}}, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok, (res.lint, res.preserve_problems)
    forced = [a for a in res.findings if a.code == "FORCED_SPLIT"]
    assert forced and all("원문 글자 경계" in a.message for a in forced)
    body = [ln.rstrip(BLANK) for ln in res.pages[0] if ln.strip(BLANK)]
    assert any(ln.endswith(HYPHEN) for ln in body)


# ---- L2 문장부호·대문자가 붙은 낱말도 사전으로 ---------------------------------------------------------

MEN = {"meningitis": ["men", "in", "gi", "tis"]}


@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("word", ["meningitis,", "MENINGITIS", "Meningitis.", '"meningitis"', "meningitis"])
def test_l2_dictionary_after_normalizing_punctuation_and_case(word):
    out = walk(word, 7, divider(word, candidates=MEN))
    assert out[0].split is not None and not out[0].split.forced, out[0]
    assert_line_ends(out)


@pytest.mark.rule("R01-088")
def test_l2_pieces_get_their_caps_and_punctuation():
    """윗조각은 대문자 낱말 표시, 아랫조각은 문장부호 — 아랫조각에 ⠠⠠를 새로 붙이지 않음(UEB §8.4.4, 12-22 F2)."""
    up = lines.make_line(tb("MENINGITIS,"), 1, 8, divide=divider("MENINGITIS,", candidates=MEN))
    assert up.text.startswith("⠠⠠") and not up.rest.startswith("⠠") and up.rest.endswith("⠂")


# ---- L3 아랫조각에 새 낱말 첫머리 약자가 생기면 그 자리는 버림 ---------------------------------------------

@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("width", range(3, 9))
@pytest.mark.parametrize("word, cands", [
    ("unbecoming", ["un", "be", "com", "ing"]),
    ("uncommon", ["un", "com", "mon"]),
    ("misconduct", ["mis", "con", "duct"]),
    ("undisturbed", ["un", "dis", "turbed"]),
    ("VOLCANOCONIOSIS", ["vol", "cano", "co", "ni", "o", "sis"]),       # 대문자 표시 뒤의 새 약자 (⠠⠠⠒)
    ("Uncommon", ["un", "com", "mon"]),
])
def test_l3_no_new_word_start_contraction_in_lower_piece(word, cands, width):
    """UEB §10.13: 나눈 자리를 걸쳐 쓰는 약자·새로 생기는 낱말 첫머리 약자는 쓰지 않는다."""
    if word.isupper() and width < 5:
        pytest.skip("대문자 표시 ⠠⠠ 두 칸 + 글자 + ⠤가 들어가지 않는 줄 — 점자 칸 경계 나누기로 감(원문 조각 아님)")
    out = walk(word, width, divider(word, candidates={word: cands}))
    for ln in out:
        sp = ln.split
        if sp is not None and sp.lower.lstrip("⠠⠰")[:1] in "⠆⠒⠲⠤":
            assert sp.original.endswith(sp.lower), f"아랫조각에 새 약자: {sp}"


# ---- L4 hyphen_break가 꺼져도 줄보다 긴 낱말은 하이픈 뒤를 먼저 -----------------------------------------

@pytest.mark.rule("R01-089")
def test_l4_long_hyphen_compound_splits_after_hyphen():
    word = "counter-revolutionaries"
    ln = lines.make_line(tb(word), 1, 12, divide=divider(word))
    assert ln.text == tb("counter-") and ln.rest == tb("revolutionaries")
    assert not ln.split.forced


@pytest.mark.rule("R01-089")
def test_l4_dictionary_comes_before_hyphen():
    word = "anti-establishment"
    ln = lines.make_line(tb(word), 1, 13, divide=divider(word, candidates={word: ["anti-", "estab", "lish", "ment"]}))
    assert ln.text == tb("anti-estab") + HYPHEN


@pytest.mark.rule("R01-089")
def test_l4_hyphen_break_off_still_keeps_short_compounds_whole():
    """줄보다 짧은 하이픈 낱말은 그대로 다음 줄로(RB-030 꺼짐) — L4는 줄보다 긴 낱말에만."""
    ln = lines.make_line(tb("aa well-known"), 1, 11, divide=divider("well-known"))
    assert ln.text == tb("aa") and ln.rest == tb("well-known")


# ---- F2 대문자 낱말을 나눈 아랫조각에 대문자 표시를 새로 붙이지 않음 (12-22 전수 검사) ----------------------
#
# UEB §8.4.4: 줄 끝 나눔을 위해 넣은 하이픈은 대문자 낱말 모드를 끝내지 않는다 —
# INTERNATIONAL → ⠠⠠⠔⠞⠻⠤ / ⠝⠁⠰⠝⠁⠇ (ueb_nameth_rbmt 12_section08_capitalisation.md:237-246).

@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("word, cands, width", [
    ("MENINGITIS,", MEN, 8),                                     # 사전 음절 자리
    ("COUNTERREVOLUTIONARIES", {}, 12),                          # 글자 경계 강제 분할
])
def test_f2_caps_word_lower_piece_has_no_new_caps_indicator(word, cands, width):
    text, out, divide = tb(word), [], divider(word, candidates=cands)
    while text:
        out.append(lines.make_line(text, 1, width, divide=divide))
        text = out[-1].rest
    assert out[0].text.startswith("⠠⠠") and out[0].split is not None
    for ln in out[1:]:
        assert not ln.text.startswith("⠠"), [x.text for x in out]


# ---- F1 하이픈 자리에서 나눌 때 보통 점자 꼴을 그대로 (12-22 전수 검사) -----------------------------------
#
# UEB §10.13.2: 이미 있는 하이픈에서 낱말을 나누면 나누기 전의 점자 꼴을 그대로 쓴다.
# 실제 ueb는 `based-braille-translation` 통째로는 braille을 ⠃⠗⠇로 쓰지만, `-`로 끝나는 조각
# `based-braille-`만 따로 주면 ⠃⠗⠁⠊⠇⠇⠑로 쓴다(12-22 한 줄 인라인 전수 검사 long_hyphen). 조각을 다시
# 점역하면 알림 없이 점자가 바뀐다. 아래 번역기는 그 동작만 흉내 낸다.

def hy_word(w: str) -> str:
    """하이픈 낱말 안의 braille은 ⠃⠗⠇ — 단, 낱말이 `-`로 끝나면(조각) 글자대로."""
    whole = not w.endswith("-")
    return HYPHEN.join("⠃⠗⠇" if whole and p.lower() == "braille" else (mini_word(p) if p else "")
                       for p in w.split("-"))


class HyTr(Mini):
    def translate(self, texts):
        self.calls += 1
        return [" ".join(hy_word(w) for w in t.split(" ")) for t in texts]


HY = T.guarded(HyTr())
F1_WORD = "based-braille-translation-systems"


def hy_divider(*sources: str):
    return lines.make_divider(HY, {}, sources=[(s, HY.translate([s])[0]) for s in sources])


@pytest.mark.rule("R01-089")
@pytest.mark.parametrize("width", range(10, 30))
def test_f1_hyphen_split_keeps_whole_word_braille(width):
    """하이픈 자리에서 나눈 윗조각 + 아랫조각 = 나누기 전 점자(조각을 다시 점역하지 않음).

    폭 9 이하는 `translation-`(10칸)이 줄에 들어가지 않아 글자 경계 강제 분할(L1, FORCED_SPLIT)이 섞이므로 뺀다."""
    whole = HY.translate([F1_WORD])[0]
    assert "⠃⠗⠇" in whole
    text, out, divide = whole, [], hy_divider(F1_WORD)
    while text:
        ln = lines.make_line(text, 1, width, divide=divide)
        out.append(ln)
        text = ln.rest
    joined = "".join(ln.text for ln in out)
    assert joined == whole, [ln.text for ln in out]
    assert all(not ln.split.forced for ln in out if ln.split is not None)


@pytest.mark.rule("R01-089")
def test_f1_upper_piece_takes_whole_word_cells():
    """⠃⠗⠇이 그대로면 `based-braille-`(10칸)가 12칸 줄에 들어간다. 다시 점역하면 14칸이라 `based-`에서 나눔."""
    whole = HY.translate([F1_WORD])[0]
    ln = lines.make_line(whole, 1, 12, divide=hy_divider(F1_WORD))
    assert ln.text == "⠃⠁⠎⠑⠙⠤⠃⠗⠇⠤" and ln.text + ln.rest == whole


@pytest.mark.rule("R01-089")
def test_f1_unmatched_hyphen_cell_is_reported_not_silent():
    """⠤가 com 약자로도 쓰여 원문 하이픈과 짝지을 수 없으면 조각을 다시 점역하되, 꼴이 바뀌면 forced(FORCED_SPLIT)."""
    word = "combat-braille-translations"
    whole = HY.translate([word])[0]
    ln = lines.make_line(whole, 1, 14, divide=hy_divider(word))
    assert ln.text + ln.rest != whole
    assert ln.split.forced and "하이픈 자리의 점자 칸" in ln.split.note


@pytest.mark.rule("R01-089")
def test_f1_lower_wordsign_only_piece_is_reported():
    """UEB §10.13.2 단서: 나눈 조각이 아래 칸 기호뿐이면 아래 칸 낱말 약자를 쓰지 않음 — 엔진은 정하지 않고 알림."""
    assert lines._lower_wordsign_only("⠆⠤") and lines._lower_wordsign_only("⠦⠤")
    assert not lines._lower_wordsign_only("⠔⠤")           # in-depth ⠔⠤ (UEB 예시 그대로)
    assert not lines._lower_wordsign_only("⠢")            # had-enough ⠢ (UEB 예시 그대로)
    assert not lines._lower_wordsign_only("⠛⠤")


@pytest.mark.rule("R01-089")
def test_f1_through_api_no_spelled_out_braille():
    data = {"meta": {}, "body": [{"type": "para", "style": "blocked", "text": f"A {F1_WORD} works."}]}
    res = api.format_ir(data, HyTr(), overrides={"page": {"cells_per_line": 20}}, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok, (res.lint, res.preserve_problems)
    body = "".join(ln.rstrip(BLANK) for ln in res.pages[0])
    assert "⠃⠗⠇" in body and "⠃⠗⠁⠊⠇⠇⠑" not in body
    assert not [a for a in res.findings if a.code == "FORCED_SPLIT"]


# ---- 줄 끝 검사 (L+) -------------------------------------------------------------------------------

def P(line, content, joiner="", split=None, seq=0):
    return Placement(1, line, seq, 0, content, joiner, split)


@pytest.mark.rule("R01-088")
def test_line_end_check_allows_blank_slash_hyphen_and_divided_form():
    ok = [P(0, "⠁⠃", BLANK), P(1, "⠁⠸⠌"), P(2, "⠁⠤"),
          P(3, "⠁⠤", split=lines.Split("⠁⠃", "⠁⠤", "⠃")), P(4, "⠃⠉")]
    assert lint.check_line_ends(ok) == []


@pytest.mark.rule("R01-088")
def test_line_end_check_finds_cut_inside_word():
    bad = [P(0, "⠉⠨", split=lines.Split("⠉⠨⠞", "⠉⠨", "⠞", forced=True)), P(1, "⠞")]
    got = lint.check_line_ends(bad)
    assert len(got) == 1 and "R01-088" in got[0]
    assert lint.check_line_ends([P(0, "⠁⠃", seq=0), P(1, "⠉", seq=1)]) == []     # 블록 끝은 줄 끝이 자유


@pytest.mark.rule("R01-088")
def test_line_end_check_rejects_hyphen_after_prefix_cell():
    """12-21 점검 S1: 줄 끝 ⠤만 보고 통과시키지 않음 — 여러 칸 기호(⠨⠞) 첫 칸 뒤에서 자르고 ⠤를 붙여도 위반(L1이 되살아나면 lint가 잡음)."""
    bad = [P(0, "⠁⠁⠁⠨⠤", split=lines.Split("⠁⠁⠁⠨⠞⠁⠁", "⠁⠁⠁⠨⠤", "⠞⠁⠁", forced=True)), P(1, "⠞⠁⠁")]
    assert len(lint.check_line_ends(bad)) == 1


@pytest.mark.rule("R01-089")
def test_line_end_check_rejects_break_after_com_sign_or_dash():
    """12-21 점검 S1: 기록 없는 줄 끝 ⠤는 원문 하이픈 뒤(R01-089)일 때만 — 낱말 첫머리 com 약자(⠤)·줄표(⠠⠤)·⠤⠤ 뒤는 위반."""
    for bad in ([P(0, "⠁⠁⠀⠤"), P(1, "⠏⠥⠞⠻")], [P(0, "⠁⠁⠠⠤"), P(1, "⠃⠃")], [P(0, "⠁⠤⠤"), P(1, "⠃")],
                [P(0, "⠁⠤"), P(1, "⠀⠀⠤⠃")]):
        assert len(lint.check_line_ends(bad)) == 1, bad


def test_line_end_check_is_part_of_format_ir(monkeypatch):
    monkeypatch.setattr(lint, "check_line_ends", lambda placements: ["줄 끝 위반 (시험)"])
    res = api.format_ir({"meta": {}, "body": [{"type": "para", "text": "aa"}]}, Mini(), end_statement=False)
    assert "줄 끝 위반 (시험)" in res.lint


# ---- L5 줄보다 긴 낱말이 든 원고를 끝까지 ------------------------------------------------------------

LONG = "pneumonoultramicroscopicsilicovolcanoconiosis"
LONG_CANDS = {LONG: ["pneu", "mono", "ultra", "micro", "scopic", "silico", "volcano", "coniosis"]}
COMPOUND = "antidisestablishmentarianism-and-supercalifragilisticexpialidocious"
URL = "https://www.example.com/averyveryveryverylongpathsegmentwithoutanybreaksatall"
EMAIL = "firstname.middlename.lastname.longer@subdomain.exampledomain.com"
LONG_DOC = {"meta": {"title": f"On {LONG}"}, "body": [
    {"type": "heading", "level": 1, "text": f"The {LONG.upper()} story"},
    {"type": "para", "text": f"A {LONG} case, then {LONG}, and {LONG.upper()} plus {COMPOUND}, see {URL} or {EMAIL} now."},
    {"type": "list", "items": [{"text": f"{LONG}."}, {"text": f"{COMPOUND}"}]},
    {"type": "footnote", "mark": "*", "text": f"Note on {URL}"},
    {"type": "para", "text": "End."},
]}


def assert_long_doc_ok(res):
    assert res.engine_errors == [], res.engine_errors
    assert res.lint == [], res.lint                      # 줄 끝 검사(L+) 포함
    assert res.preserve_ok, res.preserve_problems
    for page in res.pages:
        for ln in page:
            body = ln.rstrip(BLANK)
            if body.endswith(HYPHEN):
                assert body[-2:-1] not in PREFIX_CELLS, f"여러 칸 기호가 갈림: {body}"


@pytest.mark.rule("R01-088")
@pytest.mark.rule("R01-089")
@pytest.mark.parametrize("cands", [None, LONG_CANDS], ids=["no-dictionary", "dictionary"])
def test_l5_manuscript_with_long_words_end_to_end(cands):
    res = api.format_ir(LONG_DOC, Mini(), hyphenation=cands)
    assert_long_doc_ok(res)
    lines_ = [ln.rstrip(BLANK) for p in res.pages for ln in p]
    hyphen_ups = [tb(COMPOUND[: i + 1]) for i, ch in enumerate(COMPOUND) if ch == "-"]
    assert any(ln.endswith(u) for ln in lines_ for u in hyphen_ups)                  # 하이픈 뒤 (L4)
    assert any(ln.endswith("⠸⠌⠐") for ln in lines_)           # URL은 빗금 뒤 + 줄 이음 ⠐ (12-17 U1, GTM 17.2)
    assert any(ln.endswith("⠈⠁⠐") for ln in lines_)           # 이메일은 @ 뒤 + ⠐
    forced = [a for a in res.findings if a.code == "FORCED_SPLIT"]
    assert forced and all("원문" in a.message or "주소" in a.message for a in forced)


@pytest.mark.rule("R01-088")
def test_l5_dictionary_reduces_forced_splits():
    def count(c):
        return sum(a.code == "FORCED_SPLIT" for a in api.format_ir(LONG_DOC, Mini(), hyphenation=c).findings)
    assert count(LONG_CANDS) < count(None)


@pytest.mark.rule("R01-088")
@pytest.mark.parametrize("width", [16, 21, 27, 33])
def test_l5_narrow_pages(width):
    assert_long_doc_ok(api.format_ir(LONG_DOC, Mini(), hyphenation=LONG_CANDS,
                                     overrides={"page": {"cells_per_line": width}}))

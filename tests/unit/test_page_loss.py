"""12-22 독립검사 후속: 점자 쪽 첫머리의 원본 쪽 번호 사라짐(②③)과 좁은 설정(20칸) 문제 (/fix-page-loss).

독립검사(`검증 기록/독립검사_1222/`)는 결과 쪽만 보고 찾았다. 여기서는 같은 모양의 작은 손 IR로 재현한다.
번역기는 BRF 낱말을 그대로 점자로 바꾸는 가짜 번역기라, 낱말 길이로 줄을 정확히 채울 수 있다.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.common.brf import BLANK, to_unicode as U
from en_braille_formats.layout import numbers


class Tr:
    """원문 낱말(BRF 글자) → 같은 글자의 점자. 낱말 사이 빈칸은 U+2800."""

    def translate(self, texts):
        return [BLANK.join(U(w) for w in t.lower().split()) for t in texts]


def _ir(body):
    return {"meta": {"language": "en"}, "body": body}


def page(n=None, kind="normal", last=None):
    node = {"type": "page", "kind": kind}
    if n:
        node["n"] = n
    if last:
        node["last"] = last
    return node


def para(text, style="indented"):
    return {"type": "para", "style": style, "text": text}


def full_page_para(cells, lines, label):
    """원본 쪽 번호 label인 점자 쪽 하나를 꼭 채우는 들여쓴 단락(3-1) 글. 다음 원본 쪽이 다음 점자 쪽 첫머리에 온다."""
    mb = config.load().min_blank_before_number
    first = cells - (len(numbers.print_label(label)) + mb) - 2          # 1줄: 번호 자리, 3칸에서 시작
    last = cells - (len(numbers.braille_label(1)) + mb)                 # 마지막 줄: 점자 쪽 번호 자리
    words = ["x" * first] + ["x" * cells] * (lines - 2) + ["x" * last]
    return " ".join(words)


def _labels_shown(res):
    """결과 쪽의 줄 끝 글(쪽 번호 자리) 모음."""
    return [ln.rstrip(BLANK) for p in res.pages for ln in p]


def _shown(res, n):
    label = numbers.print_label(n)
    return any(ln.endswith(label) for ln in _labels_shown(res))


def _not_lost(res, n):
    """원본 쪽 n이 결과에 보이거나, 적어도 사람이 볼 알림(asks)이 있다 — 알림 없이 사라지지 않음 (최소 기준)."""
    return _shown(res, n) or any(a.code == "PAGE_COUNT_MISMATCH" for a in res.asks)


C, N = 40, 25


# ---- P1 ② 본문 없는 원본 쪽 뒤에 다른 번호 체계 (독립검사 seed 36·10) -------------------------------------------
@pytest.mark.rule("R01-119")
@pytest.mark.rule("R01-115")
@pytest.mark.parametrize("where", ["문서 첫머리", "점자 쪽 첫머리"])
@pytest.mark.xfail(strict=True, reason="P1 ② 재현 — 고치기 전")
def test_p1_empty_page_before_other_numbering_system_is_not_lost(where):
    """§1.11.8: 빈 쪽은 다음 글 쪽과 결합하되(d) 번호 체계가 다르면 결합하지 않음 — 그래도 13이 알림 없이 사라지면 안 됨."""
    head = [] if where == "문서 첫머리" else [page("1"), para(full_page_para(C, N, "1"))]
    res = api.format_ir(_ir(head + [page("13"), page("i"), para("aa bb")]), Tr())
    assert not res.engine_errors
    assert _not_lost(res, "13")
    assert _shown(res, "i")
    assert res.preserve_ok and not res.lint


# ---- P1 ③ 본문 없는 원본 쪽에 빈 줄 문맥 전환만 (독립검사 seed 253) ---------------------------------------------
@pytest.mark.rule("R01-119")
@pytest.mark.rule("R01-084")
@pytest.mark.parametrize("where", ["문서 첫머리", "점자 쪽 첫머리"])
@pytest.mark.xfail(strict=True, reason="P1 ③ 재현 — 고치기 전")
def test_p1_page_with_only_blank_context_break_is_not_lost(where):
    """빈 줄 문맥 전환만 있는 원본 쪽 148 뒤에 153 — 148이 알림 없이 사라지면 안 됨."""
    head = [] if where == "문서 첫머리" else [page("147"), para(full_page_para(C, N, "147"))]
    body = head + [page("148"), {"type": "break", "kind": "context"}, page("153"), para("aa bb")]
    res = api.format_ir(_ir(body), Tr())
    assert not res.engine_errors
    assert _not_lost(res, "148")
    assert _shown(res, "153") or any(ln.endswith(numbers.print_label("148", "153")) for ln in _labels_shown(res))
    assert res.preserve_ok and not res.lint


# ---- P2 20칸: 쪽을 넘는 가운데 제목과 긴 이어지는 쪽 번호 → ValueError로 BRF 없음 (독립검사 seed 240·298) ------------
@pytest.mark.rule("R01-094")
@pytest.mark.rule("R04-023")
def test_p2_centered_heading_continuing_beside_long_continuation_label_has_brf():
    """가운데 제목이 다음 점자 쪽으로 넘어가면 1줄은 이어지는 쪽 번호(a#aj) 자리만큼 짧다. 미리 고른 줄을 그대로 쓰면
    번호 앞 빈칸이 3칸보다 모자라 ValueError → BRF가 사라졌다. 남은 제목을 그 줄 칸 수로 다시 고르게 나눠야 한다."""
    cfg = config.load(overrides={"page": {"cells_per_line": 20, "lines_per_page": 8}})
    heading = " ".join(["abcd"] * 20)            # 문서 끝 제목이라 다음 쪽으로 옮기지 않고 쪽 가운데서 시작해 넘어감
    res = api.format_ir(_ir([page("10"), para("ab ab ab ab ab"), {"type": "heading", "level": 1, "text": heading}]),
                        Tr(), cfg)
    assert not res.engine_errors and res.brf
    for p in res.pages:
        assert all(len(ln) <= cfg.cells_per_line for ln in p)
    assert res.preserve_ok


# ---- P3 20칸: 종결선이 1줄 원본 쪽 번호와 겹치면 하이픈으로 나뉨 (독립검사 cases.py 「종결선으로 끝」) ------------------
@pytest.mark.rule("R01-026")
def test_p3_termination_line_is_never_divided():
    """종결선(§1.5: 점 5 + 점 2-5 열두 칸, 가운데 새 줄)은 낱말이 아니므로 나누지 않는다. 1줄에 들어가지 않으면 다음 줄로."""
    cfg = config.load(overrides={"page": {"cells_per_line": 20, "lines_per_page": 8}})
    body = [page("5"), para(full_page_para(20, 8, "5")), {"type": "break", "kind": "termination"}]
    res = api.format_ir(_ir(body), Tr(), cfg)
    assert not res.engine_errors
    term = U('"' + "3" * 12)
    rows = [ln.strip(BLANK) for p in res.pages for ln in p]
    assert any(ln.startswith(term) for ln in rows)                 # 종결선 13칸이 한 줄에 통째로
    assert not any("FORCED_SPLIT" == a.code for a in res.findings)
    assert res.preserve_ok and not res.lint


# ---- ②′ 본문 없는 쪽 + 그림만 있는 쪽 뒤에 번호 없는 쪽 (독립검사 seed 204) — 전수 검사 B와 같은 종류 ----------
@pytest.mark.rule("R01-119")
@pytest.mark.parametrize("where", ["문서 첫머리", "점자 쪽 첫머리"])
@pytest.mark.xfail(strict=True, reason="②′ — 전수 검사 B와 같이 점역 전문가 질문 Q9 답 대기(12-22 사용자 결정: B와 함께 둠)")
def test_p1_empty_and_image_pages_before_unnumbered_page_are_not_lost(where):
    """§1.11.8 d: 빈 쪽·그림만 있는 쪽은 다음 글 쪽과 결합(100-101)하지만, 다음 쪽이 번호 없는 쪽이면 결합할 수 없음."""
    head = [] if where == "문서 첫머리" else [page("99"), para(full_page_para(C, N, "99"))]
    body = head + [page("100"), page("101"), {"type": "image"}, page(kind="unnumbered"), para("aa bb")]
    res = api.format_ir(_ir(body), Tr())
    assert not res.engine_errors
    assert _not_lost(res, "100") and _not_lost(res, "101")

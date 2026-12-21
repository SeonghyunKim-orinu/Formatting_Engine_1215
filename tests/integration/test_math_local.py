"""수식 구간을 이 컴퓨터의 ueb 엔진으로 (12-17 M1·M2). 실행: `uv run --group ueb-local pytest -m ueb_local`."""
import pytest

from en_braille_formats import api
from en_braille_formats.translate import translators

pytestmark = pytest.mark.ueb_local

NEM_OPEN, NEM_CLOSE, DOLLAR = "⠸⠩", "⠸⠱", "⠈⠎"


@pytest.fixture(scope="module")
def tr():
    try:
        return translators.LocalUebTranslator()
    except translators.TranslatorError as e:
        pytest.skip(str(e))


def ir_of(*texts):
    return {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": t} for t in texts]}


def body(res):
    return "".join("".join(p) for p in res.pages)


def test_m1_math_span_is_nemeth_and_money_stays_money(tr):
    """같은 단락의 \\(x^2\\)는 Nemeth(switch 지시자 안), $5는 통화 기호 그대로."""
    res = api.format_ir(ir_of("It cost $5 and \\(x^2 + y^2 = z^2\\) here."), tr)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    b = body(res)
    assert NEM_OPEN in b and NEM_CLOSE in b and DOLLAR in b


def test_m2_money_only_paragraph_is_never_math(tr):
    """수식 구간이 없는 블록은 어떤 모드에서도 기본 모드 — $5 and $10이 수식으로 읽히지 않는다."""
    for mode in ("nemeth", "ueb_technical"):
        res = api.format_ir(ir_of("It cost $5 and $10 respectively."), tr,
                            overrides={"translate": {"math_mode": mode}})
        b = body(res)
        assert NEM_OPEN not in b and b.count(DOLLAR) == 2, mode


def test_m2_ueb_technical_mode_has_no_nemeth_switch(tr):
    res = api.format_ir(ir_of("Then \\(x^2 + 1\\) grows."), tr, overrides={"translate": {"math_mode": "ueb_technical"}})
    assert res.engine_errors == [] and NEM_OPEN not in body(res)


def test_m1_money_and_math_in_one_paragraph(tr):
    """한 단락에 $5 and $10과 수식이 함께 있어도 돈은 통화 기호, 수식 구간은 하나."""
    res = api.format_ir(ir_of("It cost $5 and $10, while \\(x^2\\) holds."), tr)
    b = body(res)
    assert b.count(NEM_OPEN) == 1 and b.count(DOLLAR) == 2


def test_g2_newline_inside_math_still_nemeth(tr):
    """수식 구간 안 줄바꿈(LaTeX에서는 빈칸)이 있어도 Nemeth로 점역 (12-17 G2)."""
    res = api.format_ir(ir_of("Then \\(a +\nb\\) here."), tr, end_statement=False)
    assert NEM_OPEN in body(res) and NEM_CLOSE in body(res)


def _unread(res):
    return [a for a in res.asks if a.code == "MATH_UNREAD"]


def test_unknown_latex_command_is_asked(tr):
    """ueb가 글자째 점역한 모르는 명령(\\foo)은 MATH_UNREAD (12-17)."""
    res = api.format_ir(ir_of(r"Then \(\foo x\) here."), tr, end_statement=False)
    assert len(_unread(res)) == 1 and "\\foo" in _unread(res)[0].message


def test_known_commands_and_page_fragments_are_not_asked(tr):
    """아는 명령과, 쪽 경계용 조각(깨진 LaTeX)의 경고는 알리지 않음."""
    data = {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": "1"}, {"type": "para", "text": r"Then \(\frac{a}{b} + \sqrt{x"},
                     {"type": "page", "n": "2"}, {"type": "para", "text": r"+ y} = c\) ok.", "cont": True, "join": "space"}]}
    assert _unread(api.format_ir(data, tr, end_statement=False)) == []


@pytest.mark.rule("R16-029")
def test_r16_029_switch_closed_before_notes_and_reopened(tr):
    """인쇄 쪽을 넘는 수식 사이에 그 쪽 각주가 놓이면 각주 앞에서 ⠸⠱, 쪽 바뀜 표시 뒤에서 ⠸⠩ (UPDATE-2024 #24)."""
    doc = {"meta": {"language": "en", "title": None, "running_head": None},
           "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "Body.*"},
                    {"type": "footnote", "mark": "*", "text": "Note."},
                    {"type": "para", "text": "See \\(a +"}, {"type": "page", "n": "2"},
                    {"type": "para", "text": "b\\) ok.", "cont": True, "join": "space"}]}
    res = api.format_ir(doc, tr, end_statement=False)
    assert res.engine_errors == [] and res.lint == [] and res.preserve_ok
    lines = [ln for p in res.pages for ln in p]
    sep = next(k for k, ln in enumerate(lines) if ln.startswith("⠐⠒⠒⠒⠒⠒⠒"))
    ind = next(k for k, ln in enumerate(lines) if ln.startswith("⠤⠤⠤"))
    before, after = "".join(lines[:sep]), "".join(lines[ind:])
    assert before.count(NEM_OPEN) == before.count(NEM_CLOSE) == 1
    assert after.count(NEM_OPEN) == after.count(NEM_CLOSE) == 1

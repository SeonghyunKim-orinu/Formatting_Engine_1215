"""수식 구간 (12-17 M1~M3, 사용자 결정 12-17).

- M1: IR 글 안의 `\\(LaTeX\\)`를 수식 구간으로 약속한다(새 필드 없음). 블록은 여전히 통째로 한 번 점역한다(2차 4.1).
- M2: 수식 모드는 설정 `[translate] math_mode`(nemeth | ueb_technical, 기본 nemeth). 수식 구간이 든 블록에만 적용.
- M3: DOCX 수식은 extract가 글 자리에 `$LaTeX$`(글자 $는 `\\$`)로 준다 → 리더가 `\\(…\\)`·`$`로 바꾼다.
  extract가 다 읽지 못한 수식(notes의 「수식 변환 경고」)은 asks `MATH_UNREAD`.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.common.alerts import ASKS
from en_braille_formats.common.brf import to_unicode
from en_braille_formats.model import ir
from en_braille_formats.reader import document as d
from en_braille_formats.translate import translators
from en_braille_formats.translate.ueb import translate_blocks

MATH_TEXT = "It cost $5 and \\(x^2\\) here."
MATH_SENT = "It cost \\$5 and \\(x^2\\) here."  # 번역기에 보내는 꼴: 수식 밖 $는 \$ (M1 보강)


def _plain(t: str) -> str:
    return to_unicode("".join(c for c in t.upper() if c.isalnum() or c == " ")) or "⠿"


class Rec:
    """부른 글과 인자를 적어 두는 번역기 (math_mode를 받음)."""

    def __init__(self):
        self.calls = []

    def translate(self, texts, **kw):
        self.calls.append((list(texts), kw))
        return [_plain(t) for t in texts]


class Plain:
    """지금까지의 약속대로 translate(texts)만 아는 번역기."""

    def translate(self, texts):
        return [_plain(t) for t in texts]


def ir_of(*texts):
    return {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": t} for t in texts]}


def text(t, level=None, center=False):
    return ("text", (t, 12, False, center), level)


# ---- M1: 수식 구간 약속 ---------------------------------------------------------------------------

def test_m1_math_span_goes_with_its_paragraph_in_one_batch():
    """수식 구간이 든 단락도 통째로, 다른 블록과 함께 batch 한 번 (nemeth 기본값)."""
    rec = Rec()
    tr = translate_blocks(ir.validate(ir_of(MATH_TEXT, "No math.")), rec)
    assert len(rec.calls) == 1 and rec.calls[0][1] == {}
    assert rec.calls[0][0][:2] == [MATH_SENT, "No math."]
    assert len(tr.nodes) == 2


@pytest.mark.parametrize("bad", ["open \\(x^2 only", "close x^2\\) only", "\\(a \\(b\\) c\\)"],
                         ids=["unclosed", "unopened", "nested"])
def test_m1_unbalanced_math_span_is_rejected(bad):
    """짝이 안 맞는 \\( \\)는 입력 오류 — 이유와 함께 거부 (C-3 검증기)."""
    with pytest.raises(ir.IRError) as e:
        ir.validate(ir_of(bad))
    assert any("수식" in r for r in e.value.reasons)


# ---- M2: 수식 모드 설정 ---------------------------------------------------------------------------

def test_m2_config_math_mode_default_and_override():
    assert config.load().math_mode == "nemeth"
    assert config.load(overrides={"translate": {"math_mode": "ueb_technical"}}).math_mode == "ueb_technical"
    with pytest.raises(config.ConfigError):
        config.load(overrides={"translate": {"math_mode": "latex"}})


def test_m2_ueb_technical_only_for_blocks_with_math():
    """ueb_technical이면 수식 구간이 든 블록만 math_mode를 붙여 따로 보낸다. 나머지는 기본 모드 batch."""
    rec = Rec()
    tr = translate_blocks(ir.validate(ir_of("No math.", MATH_TEXT, "Cost $5 and $10.")), rec,
                          math_mode="ueb_technical")
    plain_call = [c for c in rec.calls if c[1] == {}]
    math_call = [c for c in rec.calls if c[1] == {"math_mode": "ueb_technical"}]
    assert len(plain_call) == 1 and len(math_call) == 1
    assert MATH_TEXT not in plain_call[0][0] and math_call[0][0] == [MATH_SENT]
    assert [tr.nodes[i].units[0] for i in sorted(tr.nodes)] == [_plain("No math."), _plain(MATH_TEXT),
                                                                _plain("Cost $5 and $10.")]


def test_m2_format_ir_uses_config_math_mode():
    rec = Rec()
    res = api.format_ir(ir_of(MATH_TEXT), rec, overrides={"translate": {"math_mode": "ueb_technical"}})
    assert res.engine_errors == [] and any(kw == {"math_mode": "ueb_technical"} for _, kw in rec.calls)


def test_m2_nemeth_default_works_with_old_translators():
    """기본값(nemeth)에서는 translate(texts)만 아는 번역기도 그대로 쓴다 (ueb 기본 모드가 \\(…\\)를 Nemeth로)."""
    res = api.format_ir(ir_of(MATH_TEXT), Plain())
    assert res.engine_errors == [] and res.preserve_ok


def test_m2_guarded_translator_passes_math_mode():
    rec = Rec()
    translators.GuardedTranslator(rec).translate(["a"], math_mode="ueb_technical")
    assert rec.calls == [(["a"], {"math_mode": "ueb_technical"})]


def test_m2_api_translator_sends_math_mode_to_single_convert(monkeypatch):
    """ueb-api batch는 math_mode를 받지 않으므로(서버 api/server.py:1159-1176) /api/convert로 한 글씩."""
    sent = []
    t = translators.UebApiTranslator(url="http://example.invalid")
    monkeypatch.setattr(t, "_request", lambda path, payload=None: sent.append((path, payload)) or {"output": "⠁"})
    assert t.translate(["a", "b"], math_mode="ueb_technical") == ["⠁", "⠁"]
    assert sent == [("/api/convert", {"text": "a", "grade": 2, "math_mode": "ueb_technical"}),
                    ("/api/convert", {"text": "b", "grade": 2, "math_mode": "ueb_technical"})]


# ---- M3: DOCX 수식 → 수식 구간 ---------------------------------------------------------------------

def test_m3_extract_math_becomes_span_and_literal_dollar_returns():
    """extract는 수식을 $LaTeX$로, 글자 $는 \\$로 준다(extract mathtex.escape_dollar)."""
    res = d.build_ir({"items": [text("Let $h_t = \\sigma(x)$ cost \\$5 and \\$10.")]})
    para = [n for n in res["body"] if n["type"] == "para"][0]
    assert para["text"] == "Let \\(h_t = \\sigma(x)\\) cost $5 and $10."


def test_m3_escaped_dollar_inside_math_stays_in_latex():
    res = d.build_ir({"items": [text("Price $\\$x + 1$ now.")]})
    assert [n for n in res["body"] if n["type"] == "para"][0]["text"] == "Price \\(\\$x + 1\\) now."


def test_m3_unreadable_math_is_asked():
    notes = {"수식 → $LaTeX$": 2, "수식 변환 경고 — 모르는 기호 ⊛ (U+229B) — 그대로 둠": 1}
    res = d.build_ir({"items": [text("A $x ⊛ y$ B.")], "notes": notes})
    found = [a for a in res.get("alerts", []) if a["code"] == "MATH_UNREAD"]
    assert len(found) == 1 and "⊛" in found[0]["message"]
    out = api.format_ir(res, Plain())
    assert [a.code for a in out.asks] == ["MATH_UNREAD"]


def test_m3_math_unread_is_an_ask_code():
    assert "MATH_UNREAD" in ASKS


def test_m1_money_beside_math_is_escaped_for_the_translator():
    """수식 구간이 든 글에서는 ueb가 $5 … $10도 수식으로 짝짓는다 → 수식 밖 $는 \\$로 보낸다 (12-17 확인)."""
    rec = Rec()
    translate_blocks(ir.validate(ir_of("It cost $5 and $10, while \\(x^2\\) holds.", "Only $5 and $10.")), rec)
    assert rec.calls[0][0][:2] == ["It cost \\$5 and \\$10, while \\(x^2\\) holds.", "Only $5 and $10."]
    rec = Rec()
    translate_blocks(ir.validate(ir_of("Already \\$5, \\(\\$x\\) here.")), rec)
    assert rec.calls[0][0][0] == "Already \\$5, \\(\\$x\\) here."

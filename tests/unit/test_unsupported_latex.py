"""ueb가 읽지 못한 LaTeX 명령 (12-17, 사용자 지시).

ueb는 모르는 명령(`\\foo`)을 글자째 점역하고(⠸⠩ FOO … ⠸⠱) 로그에 `unsupported_latex`만 남긴다 — 점자 독자는
내용과 구별할 수 없다. 번역기가 입력마다 그 목록을 `last_unsupported`로 알려 주면 엔진이 MATH_UNREAD(asks)를 낸다.
쪽 경계를 찾으려고 보낸 조각(깨진 LaTeX)에서 난 것은 출력과 상관없으므로 알리지 않는다.
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.translate import translators as T
from en_braille_formats.translate.ueb import translate_blocks

META = {"language": "en", "title": None, "running_head": None}


class Flagging:
    """입력에 `\\foo`가 있거나 조각 표지(`{a}\\)`)가 있으면 읽지 못한 명령으로 알리는 가짜 번역기."""

    def __init__(self):
        self.last_unsupported = None

    def translate(self, texts, **kw):
        self.last_unsupported = [(["\\foo"] if "\\foo" in t else []) + (["\\frac"] if "{a}\\)" in t else [])
                                 for t in texts]
        return ["⠿" for _ in texts]


def doc(*nodes, **meta):
    return ir.validate({"meta": {**META, **meta}, "body": [{"type": "page", "n": "1"}] + list(nodes)})


def unread(tr):
    return [(a.where, a.message) for a in tr.alerts.items if a.code == "MATH_UNREAD"]


@pytest.mark.xfail(strict=True, reason="구현 전")
def test_unknown_command_in_paragraph_is_asked():
    got = unread(translate_blocks(doc({"type": "para", "text": r"Then \(\foo x\) here."}), Flagging()))
    assert len(got) == 1 and got[0][0] == "블록 1" and "\\foo" in got[0][1]


@pytest.mark.xfail(strict=True, reason="구현 전")
@pytest.mark.parametrize("node", [
    {"type": "heading", "level": 1, "text": r"On \(\foo\)"},
    {"type": "list", "items": [{"text": r"Item \(\foo\)", "level": 1}]},
])
def test_unknown_command_in_other_blocks(node):
    assert [w for w, _ in unread(translate_blocks(doc(node), Flagging()))] == ["블록 1"]


@pytest.mark.xfail(strict=True, reason="구현 전")
def test_unknown_command_in_title():
    tr = translate_blocks(doc({"type": "para", "text": "Text."}, title=r"On \(\foo\)"), Flagging())
    assert [w for w, _ in unread(tr)] == ["표제"]


def test_fragments_sent_for_page_boundary_are_not_reported():
    body = [{"type": "para", "text": r"Then \(\frac{a}"}, {"type": "page", "n": "2"},
            {"type": "para", "text": r"{b} = c\) ok.", "cont": True, "join": "none"}]
    assert unread(translate_blocks(doc(*body), Flagging())) == []


@pytest.mark.xfail(strict=True, reason="구현 전")
def test_unknown_command_in_split_paragraph_reported_once():
    body = [{"type": "para", "text": r"Then \(\foo +"}, {"type": "page", "n": "2"},
            {"type": "para", "text": r"b\) ok.", "cont": True, "join": "space"}]
    assert [w for w, _ in unread(translate_blocks(doc(*body), Flagging()))] == ["블록 1"]


def test_translator_without_report_is_unchanged():
    class Plain:
        def translate(self, texts, **kw):
            return ["⠿" for _ in texts]
    assert unread(translate_blocks(doc({"type": "para", "text": r"Then \(\foo x\) here."}), Plain())) == []


@pytest.mark.xfail(strict=True, reason="구현 전")
def test_guarded_translator_passes_report_through():
    g = T.guarded(Flagging())
    g.translate([r"\(\foo\)", "plain"])
    assert g.last_unsupported == [["\\foo"], []]


@pytest.mark.xfail(strict=True, reason="구현 전")
def test_ueb_api_convert_reads_unsupported_latex(monkeypatch):
    api = T.UebApiTranslator(url="http://example.invalid")
    monkeypatch.setattr(api, "_request", lambda path, payload=None: {"output": "⠿", "unsupported_latex": ["\\foo"]})
    api.translate([r"\(\foo\)"], math_mode="nemeth")
    assert api.last_unsupported == [["\\foo"]]


def test_ueb_api_batch_does_not_know():
    """batch 응답에는 unsupported_latex가 없다(서버 api/server.py:1159-1189) — 모름(None). ueb-api 쪽 요청."""
    api = T.UebApiTranslator(url="http://example.invalid")
    api._request = lambda path, payload=None: {"results": [{"output": "⠿", "success": True}]}
    api.translate(["x"])
    assert getattr(api, "last_unsupported", None) is None

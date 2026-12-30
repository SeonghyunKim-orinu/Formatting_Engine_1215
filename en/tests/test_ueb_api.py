"""ueb-api 연결부 (할 일 4-3). 실제 서버 대신 이 컴퓨터 안의 가짜 서버로 요청·응답 모양을 본다.

실제 서버 확인(요청 필드·인증 머리글·/version)은 0-6 키를 받은 뒤 tests/test_ueb_api_live.py에서 한다.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import translate as translators

SECRET = "test-secret-not-a-real-key"


class _Fake(BaseHTTPRequestHandler):
    seen: list = []
    reply: dict | None = None
    status = 200
    unsupported_field = True    # False: /api/convert 응답에 unsupported_latex 칸이 없는 서버
    notes_field = True          # False: transcriber_notes를 모르는 서버(요청 칸을 무시하고 본문 주석을 넣음)

    def log_message(self, *a):          # 시험 출력에 요청 기록을 남기지 않음
        pass

    def _send(self, body: dict):
        data = json.dumps(body).encode("utf-8")
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        _Fake.seen.append(("GET", self.path, dict(self.headers), None))
        self._send({"version": "fake-1"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        _Fake.seen.append(("POST", self.path, dict(self.headers), body))
        if _Fake.reply is not None:
            self._send(_Fake.reply)
        elif self.path == "/api/convert":   # 서버 api_convert: 한 글, 읽지 못한 LaTeX 명령을 함께
            t = body["text"]
            out = {"success": True, "output": " ".join("⠁" * len(w) for w in t.split())}
            if _Fake.unsupported_field:
                out["unsupported_latex"] = ["\\foo"] if "\\foo" in t else []
            self._send(out)
        else:   # 글자 수만큼 ⠁, 빈칸은 ueb-api처럼 U+0020으로 돌려준다
            self._send({"results": [_fake_result(t, body) for t in body["texts"]]})


_SYMS = {"⌘": ("symbol", "U+2318", "⠹", "always"), "→": ("arrow", "U+2192", "⠰⠳⠕", "conditional")}


def _fake_result(t: str, body: dict) -> dict:
    """batch 결과 하나: 낱말마다 글자 수만큼 ⠁, ⌘·→는 그 점자. ueb-api처럼 본문 주석(⠈⠨⠣⠞⠝⠈⠨⠜)을 기본으로 넣고,
    transcriber_notes를 아는 서버는 요청에 따라 알림을 담고 inline_notes=false면 본문 주석을 뺀다 (12-29 문서의 모양)."""
    words = []
    for w in t.split():
        if w in _SYMS:
            inline = not (_Fake.notes_field and body.get("inline_notes") is False)
            words.append(("⠈⠨⠣⠞⠝⠈⠨⠜ " if inline else "") + _SYMS[w][2])
        else:
            words.append("⠁" * len(w))
    out = {"output": " ".join(words)}
    if _Fake.notes_field and body.get("transcriber_notes"):
        out["transcriber_notes"] = [{"kind": k, "clause": "UEB 3.26.1", "print": p, "braille": b, "position": i,
                                     "requirement": r} for i, ch in enumerate(t) if ch in _SYMS
                                    for k, p, b, r in [_SYMS[ch]]]
    return out


@pytest.fixture
def server():
    _Fake.seen, _Fake.reply, _Fake.status, _Fake.unsupported_field, _Fake.notes_field = [], None, 200, True, True
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)   # 끌 때 0.5초 기다림 줄임
    th.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def test_batch_sends_texts_once_and_normalizes_blank(server):
    tr = translators.UebApiTranslator(server, SECRET)
    out = tr.translate(["ab c", "d"])
    assert out == ["⠁⠁⠀⠁", "⠁"]                                         # U+0020 → U+2800
    posts = [s for s in _Fake.seen if s[0] == "POST"]
    assert len(posts) == 1 and posts[0][3] == {"texts": ["ab c", "d"], "grade": 2}   # 한 번의 batch
    headers = {k.lower(): v for k, v in posts[0][2].items()}             # 머리글 이름은 대소문자 구별 없음
    assert headers.get("x-api-key") == SECRET                            # 서버 api/auth.py


def test_version_is_recorded_in_result(server):
    tr = translators.UebApiTranslator(server, SECRET)
    res = api.run({"meta": {"language": "en"}, "body": [{"type": "para", "text": "hello"}]}, tr)
    assert res.translator_version == {"version": "fake-1"}
    assert not res.engine_errors and res.preserve_ok


def test_one_block_is_one_translation_unit(server):
    tr = translators.UebApiTranslator(server, SECRET)
    api.run({"meta": {"language": "en"}, "body": [
        {"type": "para", "text": "one two"}, {"type": "para", "text": "three"}]}, tr)
    texts = [s[3]["texts"] for s in _Fake.seen if s[0] == "POST"]
    assert texts == [["one two", "three"]]                              # 블록끼리 잇지 않음


def test_failed_item_in_batch_is_error(server):
    _Fake.reply = {"results": [{"index": 0, "output": None, "success": False, "error": "x"}]}
    tr = translators.UebApiTranslator(server, SECRET)
    with pytest.raises(translators.TranslatorError):
        tr.translate(["x"])


def test_wrong_result_count_is_engine_error_without_key(server):
    _Fake.reply = {"results": []}
    tr = translators.UebApiTranslator(server, SECRET)
    res = api.run({"meta": {"language": "en"}, "body": [{"type": "para", "text": "x"}]}, tr)
    assert res.engine_errors and res.brf == ""
    assert SECRET not in " ".join(res.engine_errors)


def test_server_error_does_not_leak_key(server):
    _Fake.status = 500
    tr = translators.UebApiTranslator(server, SECRET)
    with pytest.raises(translators.TranslatorError) as e:
        tr.translate(["x"])
    assert SECRET not in str(e.value)


def test_missing_url_is_error(monkeypatch):
    monkeypatch.delenv("UEB_API_URL", raising=False)
    with pytest.raises(translators.TranslatorError):
        translators.UebApiTranslator()


def test_load_env_reads_only_named_values(tmp_path, monkeypatch):
    monkeypatch.delenv("UEB_API_URL", raising=False)
    monkeypatch.delenv("OTHER", raising=False)
    env = tmp_path / ".env"
    env.write_text("# 주석\nUEB_API_URL=http://localhost:1\nOTHER=1\n", encoding="utf-8")
    translators.load_env(env)
    import os
    assert os.environ["UEB_API_URL"] == "http://localhost:1" and "OTHER" not in os.environ


# ---- 수식 글은 /api/convert 로 — MATH_UNREAD (12-24, ueb-api 요청 2를 엔진 쪽에서 막음) ---------------------------

MATH = r"Let \(\foo x\) be."


def test_math_texts_go_one_by_one_and_report_unread(server):
    """수식 구간이 든 글만 /api/convert 로 보내 읽지 못한 명령을 받고, 나머지는 batch 한 번."""
    tr = translators.UebApiTranslator(server, SECRET)
    out = tr.translate(["plain words", MATH, "more"])
    posts = [(s[1], s[3]) for s in _Fake.seen if s[0] == "POST"]
    assert posts == [("/api/convert/batch", {"texts": ["plain words", "more"], "grade": 2}),
                     ("/api/convert", {"text": MATH, "grade": 2})]     # math_mode 를 붙이지 않음 = batch 와 같은 기본값
    assert tr.last_unsupported == [[], ["\\foo"], []]
    assert len(out) == 3 and all(out)


def test_math_unread_becomes_an_ask_with_the_real_api_shape(server):
    """batch 만 쓰던 때는 실제 서버로 돌리면 MATH_UNREAD 가 나오지 않았다."""
    tr = translators.UebApiTranslator(server, SECRET)
    res = api.run({"meta": {"language": "en"}, "body": [{"type": "para", "text": "hello"},
                                                         {"type": "para", "text": MATH}]}, tr, end_statement=False)
    asks = [a for a in res.asks if a.code == "MATH_UNREAD"]
    assert [a.where for a in asks] == ["블록 1"] and "\\foo" in asks[0].message


def test_no_math_means_one_batch_as_before(server):
    tr = translators.UebApiTranslator(server, SECRET)
    tr.translate(["a", "b"])
    assert [s[1] for s in _Fake.seen if s[0] == "POST"] == ["/api/convert/batch"]
    assert tr.last_unsupported == [[], []]


def test_server_without_unsupported_field_is_unknown_not_clean(server):
    """응답에 unsupported_latex 칸이 없으면 「읽지 못한 것 없음」이 아니라 「모름」(None) — 거짓으로 깨끗하다고 하지 않는다."""
    _Fake.unsupported_field = False
    tr = translators.UebApiTranslator(server, SECRET)
    tr.translate([MATH])
    assert tr.last_unsupported is None


def test_failed_convert_is_error_without_key(server):
    _Fake.reply = {"success": False, "error": "x"}
    tr = translators.UebApiTranslator(server, SECRET)
    with pytest.raises(translators.TranslatorError) as e:
        tr.translate([MATH])
    assert SECRET not in str(e.value)


# ---- 점역자 주 알림 (ueb-api transcriber_notes, 12-29) -------------------------------------------------------
# 설정 transcriber_notes.mode: off(기본, 요청 그대로) · report(받아서 결과에만) · engine(ueb 본문 주석을 끄고 엔진이 넣음)

from en_braille_formats import config as _config  # noqa: E402
from en_braille_formats.brf import to_brf  # noqa: E402

TN = "⠈⠨⠣"


def _doc(*paras, technical=False):
    return {"meta": {"language": "en", "technical": technical},
            "body": [{"type": "page", "n": "1"}] + [{"type": "para", "text": p} for p in paras]}


def _run(server, doc, mode):
    tr = translators.UebApiTranslator(url=server, key=SECRET)
    cfg = _config.load(overrides={"transcriber_notes": {"mode": mode}})
    return api.run(doc, tr, cfg, end_statement=False), tr


def _posts():
    return [s[3] for s in _Fake.seen if s[0] == "POST"]


def test_notes_off_sends_the_same_request_as_before(server):
    res, _ = _run(server, _doc("see ⌘ here"), "off")
    assert all("transcriber_notes" not in b and "inline_notes" not in b for b in _posts())
    assert res.transcriber_notes == [] and res.special_symbols == [] and not res.engine_errors


def test_notes_report_keeps_braille_and_returns_located_notes(server):
    off, _ = _run(server, _doc("plain words", "see ⌘ here"), "off")
    _Fake.seen = []
    rep, _ = _run(server, _doc("plain words", "see ⌘ here"), "report")
    assert all(b.get("transcriber_notes") is True and "inline_notes" not in b for b in _posts())
    assert rep.brf == off.brf                                     # ueb가 넣은 본문 주석 그대로
    assert [(n["where"], n["block"], n["print"], n["position"]) for n in rep.transcriber_notes] == [("블록 2", 2, "U+2318", 4)]
    assert rep.special_symbols == [{"kind": "symbol", "print": "U+2318", "braille": "⠹", "clause": "UEB 3.26.1",
                                    "requirement": "always", "count": 1, "first": "블록 2"}]


def test_notes_engine_turns_off_ueb_notes_and_places_one_before_the_block(server):
    res, _ = _run(server, _doc("plain words", "see ⌘ here"), "engine")
    assert any(b.get("inline_notes") is False for b in _posts())
    lines = [ln.rstrip("⠀") for p in res.pages for ln in p if ln.strip("⠀")]
    k = next(i for i, ln in enumerate(lines) if TN in ln)
    assert lines[k].startswith("⠀" * 6 + TN + "⠨⠿⠹⠀")               # 7-5 문단, 언급 표시 + 쓴 점자 (UEB 3.13.1)
    assert "⠞⠝" not in "".join(lines)                              # ueb 본문 주석은 없음
    assert lines[k + 1].startswith("⠀⠀⠁⠁⠁") or lines[k + 2].startswith("⠀⠀⠁⠁⠁")   # 주석 다음이 그 단락
    assert res.preserve_ok and not res.lint and len(res.special_symbols) == 1   # 부록 G 기호: 목록에도


def test_notes_engine_symbol_used_twice_goes_to_the_list_only(server):
    res, _ = _run(server, _doc("see ⌘ here", "and ⌘ again"), "engine")
    assert TN not in "".join(ln for p in res.pages for ln in p)
    assert [(s["count"], s["first"]) for s in res.special_symbols] == [(2, "블록 1")]


def test_notes_engine_arrows_are_not_explained_in_technical_material(server):
    res, _ = _run(server, _doc("go → there", technical=True), "engine")
    assert res.special_symbols == [] and TN not in "".join(ln for p in res.pages for ln in p)
    res, _ = _run(server, _doc("go → there"), "engine")           # 기술 자료 아님: conditional은 목록에만
    assert [s["kind"] for s in res.special_symbols] == ["arrow"]
    assert TN not in "".join(ln for p in res.pages for ln in p)


def test_notes_engine_with_a_server_that_does_not_know_notes_changes_nothing(server):
    off, _ = _run(server, _doc("see ⌘ here"), "off")
    _Fake.notes_field = False
    res, _ = _run(server, _doc("see ⌘ here"), "engine")
    assert res.brf == off.brf and res.transcriber_notes == [] and res.special_symbols == []


def test_notes_split_paragraph_is_counted_once(server):
    doc = {"meta": {}, "body": [{"type": "page", "n": "1"}, {"type": "para", "text": "see ⌘ and"},
                                {"type": "page", "n": "2"}, {"type": "para", "text": "more words", "cont": True, "join": "space"}]}
    res, _ = _run(server, doc, "report")
    assert [(n["where"], n["position"]) for n in res.transcriber_notes] == [("블록 1", 4)]


def test_notes_request_is_undone_after_the_run(server):
    _, tr = _run(server, _doc("see ⌘ here"), "engine")
    assert tr.notes is False and tr.inline_notes is True


def test_notes_report_drops_malformed_items():
    got = [[{"kind": "symbol", "print": "U+2318", "braille": "⠹", "position": 1, "requirement": "always"},
            {"kind": "", "print": "x", "braille": "⠁"}, {"kind": "symbol", "print": "x", "braille": "⠁", "position": "3"},
            "junk"]]
    assert [n["print"] for n in translators.notes_report(got, 1)[0]] == ["U+2318"]
    assert translators.notes_report(got, 2) is None and translators.notes_report("x", 1) is None


def test_notes_mode_must_be_known():
    with pytest.raises(_config.ConfigError):
        _config.load(overrides={"transcriber_notes": {"mode": "always"}})


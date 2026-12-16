"""ueb-api 연결부 (할 일 4-3). 실제 서버 대신 이 컴퓨터 안의 가짜 서버로 요청·응답 모양을 본다.

실제 서버 확인(요청 필드·인증 머리글·/version)은 0-6 키를 받은 뒤 tests/integration/에서 한다.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from en_braille_formats import api
from en_braille_formats.translate import translators

SECRET = "test-secret-not-a-real-key"


class _Fake(BaseHTTPRequestHandler):
    seen: list = []
    reply: dict | None = None
    status = 200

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
        else:   # 글자 수만큼 ⠁, 빈칸은 ueb-api처럼 U+0020으로 돌려준다
            self._send({"results": [{"output": " ".join("⠁" * len(w) for w in t.split())}
                                    for t in body["texts"]]})


@pytest.fixture
def server():
    _Fake.seen, _Fake.reply, _Fake.status = [], None, 200
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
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
    res = api.format_ir({"meta": {"language": "en"}, "body": [{"type": "para", "text": "hello"}]}, tr)
    assert res.translator_version == {"version": "fake-1"}
    assert not res.engine_errors and res.preserve_ok


def test_one_block_is_one_translation_unit(server):
    tr = translators.UebApiTranslator(server, SECRET)
    api.format_ir({"meta": {"language": "en"}, "body": [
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
    res = api.format_ir({"meta": {"language": "en"}, "body": [{"type": "para", "text": "x"}]}, tr)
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

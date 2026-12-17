"""번역기 결과의 모양 (12-17 검증 V1~V4).

엔진은 번역기 결과를 그대로 받아 놓기만 하므로, 번역기가 낼 수 있는 어떤 모양에도 멈추거나 조용히 틀리면 안 된다.
- V1 빈 점자·빈칸만인 결과 → 쪽 채우기가 끝나지 않았음 → engine_errors
- V2 줄바꿈(\\n·\\r\\n·\\r)·탭 → 지워져 두 낱말이 붙었음 → 빈칸 하나
- V3 6점 점자(U+2800~U+283F)가 아닌 글자(8점 점자, 영문자 등) → BrfError가 밖으로 나왔음 → engine_errors
- V4 앞뒤 빈칸, 안쪽 빈칸 여러 개 → 점자 보존 검사가 실패했음 → 앞뒤는 걷고 안쪽은 하나로

모든 경우: 예외 없이 Result가 나오고, 결과가 있으면 lint 0·점자 보존 통과.
"""
import pytest

from en_braille_formats import api
from en_braille_formats.common.brf import BLANK, to_brf, to_unicode
from en_braille_formats.translate import translators as T



def plain(text: str) -> str:
    """원문 → 단순 점자 (글자만, 빈칸은 U+0020 — ueb-api처럼)."""
    return to_unicode("".join(c for c in text.upper() if c.isalpha() or c == " ")).replace(BLANK, " ")


class Shaped:
    """plain 결과를 shape로 바꿔 돌려주는 번역기. shape(원문, 점자) → 돌려줄 글."""

    def __init__(self, shape, only=None):
        self.shape, self.only = shape, only

    def translate(self, texts):
        return [self.shape(t, plain(t)) if self.only is None or self.only in t else plain(t) for t in texts]


def doc(*body, **meta):
    return {"meta": meta, "body": list(body)}


P = lambda t, **k: {"type": "para", "text": t, **k}
EVERY_PLACE = doc(
    {"type": "heading", "level": 1, "text": "Head target"},
    P("Para target words here"),
    {"type": "list", "items": [{"text": "Item target"}, {"text": "other"}]},
    {"type": "footnote", "mark": "*", "text": "Note target"},
    P("tail"),
    title="Title target",
)


def run(data, tr, **kw):
    kw.setdefault("end_statement", False)
    return api.format_ir(data, tr, **kw)


def assert_ok(res):
    assert res.engine_errors == [], res.engine_errors
    assert res.lint == [], res.lint
    assert res.preserve_ok, res.preserve_problems


def assert_engine_error(res, needle):
    assert res.engine_errors and res.pages == [] and res.brf == ""
    assert any(needle in e for e in res.engine_errors), res.engine_errors


# ---- V1 빈 결과 -----------------------------------------------------------------------------------
# 고치기 전에는 끝나지 않던 결함이라, 같은 프로세스에서 돌리면 시험 전체가 멈춘다. 모든 경우를 별도 프로세스
# 하나에서 제한 시간을 두고 돌려 결과만 받는다 — 다시 멈추게 되면 시험이 멈추지 않고 「끝나지 않음」으로 실패한다.
V1_OUTS = {"empty": "", "U2800": BLANK, "U2800x3": BLANK * 3, "space": " ", "space-newline": "  \n ", "tab": "\t"}
V1_WHERE = ["Head", "Para", "Item", "Note", "Title"]
V1_TIMEOUT = 60
_UTF8_ENV = {**__import__("os").environ, "PYTHONUTF8": "1"}   # 자식 프로세스의 한글 출력이 cp949로 깨지지 않게


@pytest.fixture(scope="module")
def v1_results():
    import json
    import subprocess
    import sys
    from pathlib import Path
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(Path(__file__).parent)!r})\n"
        "from test_translator_output import EVERY_PLACE, Shaped, run, V1_OUTS, V1_WHERE\n"
        "for oid, out in V1_OUTS.items():\n"
        "    for w in V1_WHERE:\n"
        "        r = run(EVERY_PLACE, Shaped(lambda t, b, out=out: out, only=w))\n"
        "        print(json.dumps([oid, w, r.engine_errors, len(r.pages)], ensure_ascii=False), flush=True)\n"
    )
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_UTF8_ENV,
                             timeout=V1_TIMEOUT).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    got = {}
    for line in (out or "").splitlines():
        oid, w, errs, pages = json.loads(line)
        got[(oid, w)] = (errs, pages)
    return got


@pytest.mark.parametrize("oid", list(V1_OUTS))
@pytest.mark.parametrize("where", V1_WHERE)
def test_v1_blank_result_is_engine_error(v1_results, oid, where):
    """어느 자리(제목·단락·목록·각주·서명)에서 빈 결과가 와도 멈추지 않고 engine_errors."""
    assert (oid, where) in v1_results, f"{V1_TIMEOUT}초 안에 끝나지 않음 (빈 결과 {oid!r}, 자리 {where})"
    errs, pages = v1_results[(oid, where)]
    assert errs and pages == 0 and any("빈 점자" in e for e in errs), errs


def test_v1_blank_block_braille_does_not_hang_paginator():
    """번역기를 거치지 않고 빈 점자 블록이 쪽 채우기에 와도(방어) 끝난다. 이것도 별도 프로세스에서."""
    import subprocess
    import sys
    code = (
        "from en_braille_formats.common import config\n"
        "from en_braille_formats.common.brf import BLANK\n"
        "from en_braille_formats.layout import paginator\n"
        "res = paginator.fill([paginator.Block('para_indented', BLANK * 2), paginator.Block('para_indented', '\u2801')],"
        " config.load())\n"
        "print(sum(1 for p in res.pages for t in p.tags if t == 'para_indented'))\n"
    )
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_UTF8_ENV,
                             timeout=V1_TIMEOUT)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{V1_TIMEOUT}초 안에 끝나지 않음 (빈 점자 블록)")
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "1"


# ---- V2 줄바꿈 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r", "\t", " \n "], ids=["LF", "CRLF", "CR", "tab", "space-LF-space"])
def test_v2_line_break_in_result_becomes_one_blank(nl):
    tr = Shaped(lambda t, b: b.replace(" ", nl))
    res = run(doc(P("aa bb cc")), tr)
    assert_ok(res)
    assert to_brf(res.pages[0][0]).strip() == "AA BB CC"


def test_v2_normalize():
    assert T.normalize("⠁\n⠃") == "⠁⠀⠃"
    assert T.normalize("⠁\r\n⠃") == "⠁⠀⠃"
    assert T.normalize("⠁ \n ⠃") == "⠁⠀⠃"


# ---- V3 6점 점자가 아닌 글자 -------------------------------------------------------------------------

@pytest.mark.parametrize("out, code", [("⡁⠃", "U+2841"), ("⠁⣿", "U+28FF"), ("⠁A", "U+0041"), ("⠁é", "U+00E9"),
                                       ("⠁​⠃", "U+200B")],
                         ids=["8dot-first", "8dot-last", "latin", "accent", "zero-width"])
@pytest.mark.parametrize("where", ["Para", "Title"])
def test_v3_non_six_dot_result_is_engine_error(out, code, where):
    assert_engine_error(run(EVERY_PLACE, Shaped(lambda t, b: out, only=where)), code)


# ---- V4 빈칸 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("shape", [
    lambda b: b + "   ",
    lambda b: "   " + b,
    lambda b: BLANK * 2 + b + BLANK * 2,
    lambda b: b.replace(" ", "   "),
    lambda b: b.replace(" ", BLANK * 2),
], ids=["trailing", "leading", "U2800-both", "inner-spaces", "inner-U2800"])
@pytest.mark.parametrize("words", [3, 40], ids=["one-line", "many-lines"])
def test_v4_extra_blanks_keep_braille(shape, words):
    """앞뒤 빈칸·안쪽 빈칸 여러 개: 보존 검사 통과, 줄 끝에 빈칸이 남지 않음, 낱말 순서 그대로."""
    text = " ".join(f"w{chr(97 + i % 26)}x" for i in range(words))
    res = run(doc(P(text, style="blocked"), P("next")), Shaped(lambda t, b: shape(b), only="w"))
    assert_ok(res)
    body = " ".join(to_brf(ln).strip() for ln in res.pages[0] if ln.strip(BLANK))
    assert to_brf(T.normalize(plain(text))) in " ".join(body.split())


def test_v4_normalize_blanks():
    assert T.normalize(" ⠁  ⠃ ") == "⠁⠀⠃"
    assert T.normalize("⠀⠀⠁⠀⠀⠀⠃⠀") == "⠁⠀⠃"


# ---- 나눈 꼴 조각도 같은 검사를 지남 -------------------------------------------------------------------

def test_divider_pieces_are_checked_too():
    """긴 낱말 조각을 다시 점역한 결과가 빈 결과이면 그 자리는 못 쓰고, 멈추지 않는다."""
    word = "abcdefghijklmnop"
    tr = Shaped(lambda t, b: "" if t in ("abcdefgh", "ijklmnop") else b)
    res = run(doc(P(word, style="blocked")), tr, overrides={"page": {"cells_per_line": 12}},
              hyphenation={word: ["abcdefgh", "ijklmnop"]})
    assert res.engine_errors and "빈 점자" in res.engine_errors[0]

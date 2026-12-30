"""번역기 약속과 구현 — 사전 번역기, ueb-api 연결, 로컬 ueb 엔진 (층 1, 할 일 1-4·4-3).

번역기는 Translator 약속 하나로 주입합니다. 엔진은 어느 번역기인지 확인하지 않습니다.
- translate(texts): 입력마다 따로 점역해 순서대로 유니코드 점자(빈칸 U+2800)를 돌려준다.
  batch처럼 입력끼리 영향을 주지 않는다(2차 기획서 4.1).
- translate(texts, math_mode="ueb_technical"): 글 안 수식 구간 \\(…\\)을 그 모드로 (12-17 M2). 엔진은 설정이
  ueb_technical이고 수식 구간이 든 블록일 때만 이 인자를 준다. 기본(nemeth)은 인자 없이 — ueb 기본 모드가
  \\(…\\)를 Nemeth + switch 지시자로 점역하므로, 인자를 모르는 번역기도 그대로 쓸 수 있다.

IR을 블록 단위로 나눠 번역기에 보내는 일은 ueb.translate_blocks(층 2)가 합니다(12-16 분리).
이 모듈은 brf(층 0)와 표준 라이브러리만 씁니다.
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import sys
import threading
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Mapping, Protocol, Sequence, runtime_checkable

from .brf import BLANK, to_unicode

_MATH_OPEN = "\\("   # IR 의 수식 구간 시작 \( (ir.MATH_OPEN 과 같은 글자 — translate 는 ir 을 가져오지 않는다, 층 1)


class TranslationMissing(KeyError):
    """사전에 없는 글을 점역하려 할 때 (사전 번역기는 조용히 넘어가지 않는다)."""

    def __str__(self) -> str:
        """오류 문구: 사전에 없는 글."""
        return f"사전에 없는 글입니다: {self.args[0]!r}"


class TranslatorError(RuntimeError):
    """번역기가 점역하지 못했을 때 (ueb-api 호출 실패, 로컬 엔진 오류, 약속과 다른 결과)."""


@runtime_checkable
class Translator(Protocol):
    """번역기 약속: translate(texts) → 입력마다 유니코드 점자 (2차 기획서 4.1).

    고를 수 있는 것: `last_unsupported` — 직전 translate의 입력마다 ueb가 읽지 못해 글자째 점역한 LaTeX 명령 목록
    (`[["\\foo"], []]`). 모르면 없거나 None. 엔진은 이것으로 MATH_UNREAD를 낸다 (12-17).
    `last_notes` — 직전 translate의 입력마다 ueb-api `transcriber_notes`(설명이 필요한 점자를 썼다는 알림) 목록.
    모르면 없거나 None. `request_notes(inline)` — 알림을 받게 하고 본문 주석을 ueb가 넣을지(inline) 정한다. 되면 True (12-29).
    """
    def translate(self, texts: Sequence[str]) -> list[str]:
        """입력 글마다 따로 점역한 유니코드 점자 목록."""
        ...


def unsupported_report(got, n: int) -> list[list[str]] | None:
    """번역기의 last_unsupported가 약속 모양(입력 n개마다 명령 글 목록)이면 그대로, 아니면 None (12-17 7차 R1)."""
    if not isinstance(got, (list, tuple)) or len(got) != n:
        return None
    if not all(g is None or (isinstance(g, (list, tuple)) and all(isinstance(c, str) for c in g)) for g in got):
        return None
    return [list(g or []) for g in got]


NOTE_KEYS = ("kind", "clause", "print", "braille", "position", "requirement")   # ueb-api transcriber_notes 항목 (12-29)


def notes_report(got, n: int) -> list[list[dict]] | None:
    """번역기의 last_notes가 약속 모양(입력 n개마다 항목 목록)이면 고른 항목만 담아, 아니면 None (12-29).
    항목은 kind·print·braille 글, position 정수나 None, requirement always|conditional — 모양이 틀린 항목은 버린다."""
    if not isinstance(got, (list, tuple)) or len(got) != n or not all(g is None or isinstance(g, (list, tuple)) for g in got):
        return None

    def ok(x) -> bool:
        return (isinstance(x, dict) and all(isinstance(x.get(k), str) and x.get(k) for k in ("kind", "print", "braille"))
                and (x.get("position") is None or (isinstance(x.get("position"), int) and not isinstance(x.get("position"), bool)))
                and x.get("requirement", "always") in ("always", "conditional"))
    return [[{k: x.get(k) for k in NOTE_KEYS} | {"requirement": x.get("requirement") or "always",
                                                  "clause": str(x.get("clause") or "")}
             for x in (g or []) if ok(x)] for g in got]


class GuardedTranslator:
    """번역기를 감싸 실패를 두 가지로만 내게 한다 (2차 기획서 2.3 engine_errors).

    - TranslationMissing: 그 글을 점역할 수 없음(사전에 없음). 긴 낱말 나누기는 이때 다른 자리를 찾는다.
    - TranslatorError: 그 밖의 모든 실패 — 번역기 안의 예외(원인은 __cause__에), 목록이 아니거나
      수가 다르거나 글이 아닌 결과. 엔진은 이 둘만 받으면 되므로 번역기마다 예외를 알 필요가 없다.
    version()은 감싼 번역기에 없으면 None.
    """

    def __init__(self, inner):
        """translate를 가진 번역기만 받는다. 아니면 TypeError."""
        if not callable(getattr(inner, "translate", None)):
            raise TypeError(f"번역기는 translate(texts)를 가진 객체여야 합니다: {type(inner).__name__}")
        self.inner = inner
        self._n = 0

    @property
    def last_unsupported(self) -> list[list[str]] | None:
        """감싼 번역기가 알린 직전 입력마다 읽지 못한 LaTeX 명령. 없거나 수가 맞지 않으면 None (12-17)."""
        return unsupported_report(getattr(self.inner, "last_unsupported", None), self._n)

    @property
    def last_notes(self) -> list[list[dict]] | None:
        """감싼 번역기가 알린 직전 입력마다 점역자 주 알림. 없거나 모양이 틀리면 None (12-29)."""
        return notes_report(getattr(self.inner, "last_notes", None), self._n)

    def request_notes(self, inline: bool | None) -> bool:
        """감싼 번역기에 점역자 주 알림을 받게 한다(inline: ueb가 본문 주석도 넣는가, None이면 끔). 지원하지 않으면 False (12-29)."""
        ask = getattr(self.inner, "request_notes", None)
        if not callable(ask):
            return False
        try:
            return bool(ask(inline))
        except Exception:
            return False

    def translate(self, texts: Sequence[str], math_mode: str | None = None) -> list[str]:
        """감싼 번역기로 점역한다. 실패·약속과 다른 결과는 TranslatorError, 결과는 정리(normalize)하고 6점 점자·빈 점자를 확인한다 (12-17 V1~V4).

        math_mode는 주어졌을 때만 감싼 번역기에 넘긴다(12-17 M2).
        """
        texts = list(texts)
        self._n = len(texts)
        try:
            out = self.inner.translate(texts, math_mode=math_mode) if math_mode else self.inner.translate(texts)
        except (TranslationMissing, TranslatorError):
            raise
        except Exception as e:
            raise TranslatorError(f"번역기 오류: {type(e).__name__}: {e}") from e
        if not isinstance(out, (list, tuple)):
            raise TranslatorError(f"번역기 결과가 목록이 아닙니다: {type(out).__name__}")
        if len(out) != len(texts):
            raise TranslatorError(f"번역기 결과 수가 입력 수와 다릅니다: 입력 {len(texts)}, 결과 {len(out)}")
        if not all(isinstance(x, str) for x in out):
            raise TranslatorError("번역기 결과에 글이 아닌 값이 있습니다")
        return [_checked(t, normalize(b)) for t, b in zip(texts, out)]

    def version(self):
        """감싼 번역기의 version() 결과. 없으면 None, 실패는 TranslatorError."""
        get = getattr(self.inner, "version", None)
        if get is None:
            return None
        try:
            return get()
        except TranslatorError:
            raise
        except Exception as e:
            raise TranslatorError(f"번역기 버전 확인 오류: {type(e).__name__}: {e}") from e


def guarded(translator) -> GuardedTranslator:
    """번역기를 GuardedTranslator로 감싼다(이미 감쌌으면 그대로). 번역기가 아니면 TypeError."""
    return translator if isinstance(translator, GuardedTranslator) else GuardedTranslator(translator)


# 문장 끝: . ? ! 뒤(닫는 따옴표·괄호 포함)의 빈칸. 빈칸에서만 나누므로 낱말은 깨지지 않는다.
_SENTENCE_END = re.compile(r"(?<=[.?!])[\"'”’)\]]*\s+")


def split_sentences(text: str) -> list[str]:
    """단락을 빈칸에서만 문장으로 나눈다 (2차 기획서 4.1 ①)."""
    out, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        end = m.start() + len(m.group(0).rstrip())
        out.append(text[start:end].strip())
        start = m.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


_BLANKS = re.compile("[ \t\r\n\u2800]+")


def normalize(braille: str) -> str:
    """번역기 결과의 빈칸 모양을 하나로 맞춘다 (12-17 V2·V4).

    빈칸(U+0020)·탭·줄바꿈(\\n·\\r\\n·\\r)·U+2800이 이어진 곳은 U+2800 하나로, 앞뒤 빈칸은 걷는다.
    줄바꿈을 지우면 두 낱말이 붙어 점자가 바뀌고(V2), 앞뒤·여러 빈칸은 줄 만들기가 줄 끝에서 버려
    점자 보존 검사가 어긋난다(V4). 줄은 엔진이 만들므로 번역기의 줄바꿈·빈칸 수는 낱말 경계 하나로만 읽는다.
    """
    return _BLANKS.sub(BLANK, braille).strip(BLANK)


def _checked(text: str, braille: str) -> str:
    """정리한 번역기 결과가 6점 점자이고, 글이 있으면 비지 않았는지 본다 (12-17 V1·V3, R01-002).

    엔진은 6점 점자(U+2800~U+283F)만 BRF로 낼 수 있다. 다른 글자를 고치거나 버리면 점자가 바뀌므로 오류로 낸다.
    글이 있는데 빈 점자이면 그 블록을 놓을 수 없다(쪽 채우기가 끝나지 않던 원인).
    """
    for ch in braille:
        if not "\u2800" <= ch <= "\u283f":
            raise TranslatorError(f"번역기 결과에 6점 점자가 아닌 글자 U+{ord(ch):04X}가 있습니다: {text[:40]!r}")
    if not braille and text.strip():
        raise TranslatorError(f"번역기 결과가 빈 점자입니다: {text[:40]!r}")
    return braille


class DictTranslator:
    """사전 번역기 (할 일 1-4). 지침 예시·정렬 CSV의 원문 → 점자 쌍을 그대로 돌려준다.

    사전에 단락 전체가 없으면 문장으로 나눠 찾아 U+2800 하나로 잇는다. 하나라도 없으면 오류.
    """

    def __init__(self, entries: Mapping[str, str]):
        """원문 → 점자 사전으로 만든다 (점자는 normalize)."""
        self._d = {k.strip(): normalize(v) for k, v in entries.items()}

    def __len__(self) -> int:
        """사전 항목 수."""
        return len(self._d)

    @classmethod
    def from_brf(cls, entries: Mapping[str, str]) -> "DictTranslator":
        """BRF(ASCII) 점자 사전으로 만든다."""
        return cls({k: to_unicode(v) for k, v in entries.items()})

    @classmethod
    def from_csv(cls, path: str | Path) -> "DictTranslator":
        """정렬 CSV(열 text, uni_brl)로 만든다."""
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            return cls({row["text"]: row["uni_brl"] for row in csv.DictReader(f)})

    def merged(self, other: "DictTranslator") -> "DictTranslator":
        """두 사전을 합친 새 사전 (겹치면 other가 이김)."""
        return DictTranslator({**self._d, **other._d})

    def _one(self, text: str) -> str:
        """글 하나를 사전에서 찾는다. 없으면 문장으로 나눠 찾고, 그래도 없으면 TranslationMissing."""
        key = text.strip()
        if key in self._d:
            return self._d[key]
        parts = split_sentences(key)
        if len(parts) > 1 and all(p in self._d for p in parts):
            return BLANK.join(self._d[p] for p in parts)
        raise TranslationMissing(text)

    def translate(self, texts: Sequence[str], math_mode: str | None = None) -> list[str]:
        """입력마다 사전 점자를 돌려준다. math_mode는 쓰지 않는다(사전의 원문 → 점자 그대로)."""
        return [self._one(t) for t in texts]


class UebApiTranslator:
    """ueb-api 연결 (할 일 4-3). 주소·키는 .env의 UEB_API_URL·UEB_API_KEY에서만 읽는다.

    약속은 서버 코드(ueb_nameth_rbmt v5.10.1-beta `api/server.py`·`api/auth.py`)로 확인했다:
    POST /api/convert/batch {"texts": [...], "grade": 2} → {"results": [{"output", "success"}]},
    키는 X-API-Key 머리글(Authorization: Bearer도 받음), batch에는 `batch` 스코프 키가 필요하다.
    """

    def __init__(self, url: str | None = None, key: str | None = None, timeout: float = 60.0,
                 batch_path: str = "/api/convert/batch"):
        """주소·키를 인자나 .env 환경 변수(UEB_API_URL, UEB_API_KEY)에서 읽는다. 주소가 없으면 TranslatorError."""
        self.url = (url or os.environ.get("UEB_API_URL") or "").rstrip("/")
        self.key = key or os.environ.get("UEB_API_KEY") or ""
        if not self.url:
            raise TranslatorError("UEB_API_URL이 설정되지 않았습니다 (.env)")
        self.timeout = timeout
        self.batch_path = batch_path
        self.last_unsupported: list[list[str]] | None = None
        self.notes = False            # 요청에 "transcriber_notes": true (12-29). 기본은 보내지 않음 — 지금까지와 같은 요청
        self.inline_notes = True      # False면 "inline_notes": false — 본문 주석은 서식 엔진이 넣음
        self.last_notes: list[list[dict]] | None = None

    def request_notes(self, inline: bool | None) -> bool:
        """점역자 주 알림을 받는다 (ueb-api develop, 12-29). inline=False면 ueb가 본문에 주석을 넣지 않게 한다.
        None이면 처음처럼 끈다(요청에 아무것도 붙이지 않음)."""
        self.notes, self.inline_notes = inline is not None, inline is not False
        return True

    def _note_fields(self, payload: dict) -> dict:
        """요청 본문에 점역자 주 선택을 붙인다 (알림을 켰을 때만 — 끄면 요청은 예전 그대로)."""
        if self.notes:
            payload["transcriber_notes"] = True
            if not self.inline_notes:
                payload["inline_notes"] = False
        return payload

    def _request(self, path: str, payload: dict | None = None) -> dict:
        """ueb-api에 JSON 요청을 보낸다. 실패하면 키 없이 경로만 담은 TranslatorError."""
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.url + path, data=data, method="POST" if data else "GET")
        req.add_header("Content-Type", "application/json")
        if self.key:
            req.add_header("X-API-Key", self.key)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310 (설정된 주소만)
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # 키가 로그에 남지 않도록 주소·경로만 적는다
            raise TranslatorError(f"ueb-api 호출 실패: {path}: {type(e).__name__}") from None

    def version(self) -> dict:
        """/version 응답 (실행마다 결과에 기록)."""
        return self._request("/version")

    def translate(self, texts: Sequence[str], math_mode: str | None = None) -> list[str]:
        """입력을 grade 2로 점역한다. 실패한 입력이 있거나 응답 모양이 다르면 TranslatorError.

        - 수식 구간 \\( 이 없는 글: batch 한 번 (/api/convert/batch).
        - 수식 구간이 든 글: /api/convert 로 한 글씩 — batch 응답에는 읽지 못한 LaTeX 명령(unsupported_latex)이 없어
          (ueb-api 요청 2), 실제 서버로 돌리면 MATH_UNREAD 가 나오지 않던 것을 막는다 (12-24). 두 경로는 서버에서 같은
          text_to_braille 를 같은 기본값(math_mode 없음, nemeth_mode 끔)으로 부르므로 점자는 같다
          (ueb_nameth_rbmt api/server.py api_convert·api_convert_batch, develop 66a1a12).
        - math_mode 가 있으면 batch 가 그 인자를 받지 않으므로 모든 글을 /api/convert 로 (12-17 M2).
        last_unsupported: 입력마다 읽지 못한 명령. 수식 글의 응답에 unsupported_latex 칸이 없으면(그 칸이 없는 서버) None — 모름.
        """
        self.last_unsupported = None
        self.last_notes = None
        texts = list(texts)
        if not texts:
            return []
        single = list(range(len(texts))) if math_mode else [k for k, t in enumerate(texts) if _MATH_OPEN in t]
        plain = [k for k in range(len(texts)) if k not in set(single)]
        outs: list[str] = [""] * len(texts)
        unread: list[list[str]] = [[] for _ in texts]
        notes: list[list[dict] | None] = [None] * len(texts)
        if plain:
            got = self._batch([texts[k] for k in plain], plain)
            for k, b, ns in zip(plain, got, self._batch_notes):
                outs[k], notes[k] = b, ns
        known = True
        for k in single:
            outs[k], unread[k], has = self._convert_one(texts[k], math_mode)
            notes[k] = self._one_notes
            known = known and has
        self.last_unsupported = unread if known else None
        # 알림을 켰는데 한 입력이라도 칸이 없으면(그 기능이 없는 서버) 모름 — 엔진은 아무것도 놓지 않는다
        self.last_notes = [n for n in notes] if self.notes and all(n is not None for n in notes) else None
        return outs

    def _batch(self, texts: list[str], index: list[int]) -> list[str]:
        """POST /api/convert/batch {"texts", "grade": 2} → 입력마다 점자. index 는 오류 문구에 쓸 원래 입력 번호."""
        res = self._request(self.batch_path, self._note_fields({"texts": texts, "grade": 2}))
        try:
            results = res["results"]
            self._batch_notes = [_notes_of(r) for r in results]
            failed = [index[k] if k < len(index) else k for k, r in enumerate(results)
                      if not r.get("success", True) or r["output"] is None]
            if failed:
                raise TranslatorError(f"ueb-api가 점역하지 못한 입력: {failed[:5]}")
            outs = [normalize(r["output"]) for r in results]
        except (KeyError, TypeError, AttributeError):
            raise TranslatorError("ueb-api batch 응답 형식이 예상과 다릅니다") from None
        if len(outs) != len(texts):
            raise TranslatorError("ueb-api batch 결과 수가 입력 수와 다릅니다")
        return outs

    def _convert_one(self, text: str, math_mode: str | None = None) -> tuple[str, list[str], bool]:
        """POST /api/convert {"text", "grade": 2[, "math_mode"]} 한 글 (서버 api/server.py api_convert).
        → (점자, 읽지 못한 LaTeX 명령 — 응답의 unsupported_latex, 그 칸이 응답에 있었는가).
        math_mode 를 주지 않으면 서버 기본(batch 와 같음)으로 점역한다."""
        payload = {"text": text, "grade": 2}
        if math_mode:
            payload["math_mode"] = math_mode
        res = self._request("/api/convert", self._note_fields(payload))
        out = res.get("output") if isinstance(res, dict) else None
        self._one_notes = _notes_of(res) if isinstance(res, dict) else None
        if not isinstance(out, str) or res.get("success") is False:
            raise TranslatorError("ueb-api convert 응답 형식이 예상과 다릅니다")
        has = "unsupported_latex" in res
        unread = res.get("unsupported_latex") or []
        return normalize(out), ([str(c) for c in unread] if isinstance(unread, list) else []), has


def _notes_of(result: dict) -> list[dict] | None:
    """ueb-api 결과 하나의 transcriber_notes (목록이 아니거나 칸이 없으면 None — 모름)."""
    got = result.get("transcriber_notes") if isinstance(result, dict) else None
    return list(got) if isinstance(got, list) else None


LOCAL_ENV = "UEB_BRAILLE_PATH"   # ueb_nameth_rbmt 저장소 폴더 (ueb_braille 패키지가 든 곳). .env에 적는다


def _installed_ueb_braille():
    """설치된 ueb_braille (없으면 None)."""
    try:
        import ueb_braille
        return ueb_braille
    except ImportError:
        return None


def _import_ueb_braille():
    """ueb_braille을 불러온다: 설치본이 있으면 그것, 없으면 UEB_BRAILLE_PATH(환경 변수 또는 .env) 폴더에서."""
    mod = _installed_ueb_braille()
    if mod is not None:
        return mod
    load_env(names=(LOCAL_ENV,))
    path = os.environ.get(LOCAL_ENV)
    if not path or not (Path(path) / "ueb_braille").is_dir():
        raise TranslatorError(f"ueb_braille을 찾지 못했습니다: .env의 {LOCAL_ENV}에 ueb_nameth_rbmt 폴더를 적으세요")
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True               # 남의 저장소에 __pycache__를 만들지 않음
    sys.path.insert(0, str(path))
    try:
        import ueb_braille
        return ueb_braille
    finally:
        sys.path.remove(str(path))
        sys.dont_write_bytecode = keep


class LocalUebTranslator:
    """이 컴퓨터의 ueb_braille 라이브러리로 점역한다 (ueb-api 서버와 같은 엔진, 키·네트워크 불필요).

    저장소 폴더는 `.env`의 UEB_BRAILLE_PATH로 알려 준다(패키지 설정에 이 컴퓨터의 경로를 적지 않음).
    서버와 같은 줄표·말줄임표 처리를 위해 `pip install -e "en[ueb-local]"`(wordfreq)을 함께 쓴다.
    결과는 ueb-api의 grade 2와 같은 함수(`UEBConverter.text_to_braille`)에서 나온다.
    """

    def __init__(self, grade: int = 2):
        """로컬 ueb_braille을 불러 변환기를 만든다 (설치본 → UEB_BRAILLE_PATH)."""
        self._module = _import_ueb_braille()
        self._conv = self._module.UEBConverter()
        self.grade = grade
        self.last_unsupported: list[list[str]] | None = None

    def version(self) -> dict:
        """로컬 엔진 이름과 버전."""
        return {"engine": "ueb_braille (local)", "version": self._module.__version__}

    def translate(self, texts: Sequence[str], math_mode: str | None = None) -> list[str]:
        """입력마다 로컬 엔진으로 점역한다 (ueb-api grade 2와 같은 함수). math_mode는 주어졌을 때만 넘긴다 (12-17 M2)."""
        kw = {"math_mode": math_mode} if math_mode else {}
        out, unread = [], []
        for t in texts:
            with _unsupported_latex() as cmds:
                out.append(normalize(self._conv.text_to_braille(t, grade=self.grade, **kw)))
            unread.append(cmds)
        self.last_unsupported = unread
        return out


class _UnsupportedLatex(logging.Handler):
    """ueb 로그의 `unsupported_latex`(읽지 못해 글자째 점역한 LaTeX 명령)를 모은다 — ueb-api 서버와 같은 방법
    (ueb_nameth_rbmt `api/server.py:630-655`). 같은 스레드의 기록만."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self._thread = threading.get_ident()
        self.commands: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.thread == self._thread:
            for cmd in getattr(record, "unsupported_latex", ()):
                if cmd not in self.commands:
                    self.commands.append(cmd)


@contextmanager
def _unsupported_latex():
    """점역하는 동안 ueb가 읽지 못한 LaTeX 명령을 모으는 목록을 준다."""
    handler = _UnsupportedLatex()
    log = logging.getLogger("ueb_braille")
    log.addHandler(handler)
    try:
        yield handler.commands
    finally:
        log.removeHandler(handler)


def load_env(path: str | Path | None = None, names: Iterable[str] = ("UEB_API_URL", "UEB_API_KEY")) -> None:
    """.env를 환경 변수로 읽는다(이미 있으면 그대로). 값은 출력하지 않는다.

    path가 없으면 저장소 최상위(braille_formats/)의 .env 전체를 extract의 load_env로 읽는다(ko와 같은 .env 하나).
    path를 주면 그 파일에서 이름이 정해진 값만 읽는다.
    """
    if path is None:
        from braille_formats_extract.common import load_env as _root_env
        _root_env()
        return
    p = Path(path)
    if not p.exists():
        return
    wanted = set(names)
    for line in p.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        k, v = line.split("=", 1)
        if k.strip() in wanted and v.strip():
            os.environ.setdefault(k.strip(), v.strip())

class CallableTranslator:
    """함수 하나로 된 번역기를 Translator 약속으로 감싼다 (ko 공개 계약과 같은 꼴: callable(text) → 점자).

    함수는 글 하나를 받아 유니코드 점자 글을 돌려준다. ko 게이트웨이처럼 {"braille_text": …} dict 를 돌려줘도 된다.
    함수에 version 속성(callable)이 있으면 version()으로 쓴다.
    """

    def __init__(self, fn):
        """callable 만 받는다. 아니면 TypeError."""
        if not callable(fn):
            raise TypeError(f"번역기는 translate(texts)를 가진 객체나 callable(text)이어야 합니다: {type(fn).__name__}")
        self.fn = fn

    def translate(self, texts: Sequence[str], math_mode: str | None = None) -> list[str]:
        """글마다 함수를 한 번씩 부른다. math_mode 는 함수가 키워드로 받을 때만 넘긴다."""
        out = []
        for t in texts:
            r = self.fn(t, math_mode=math_mode) if math_mode else self.fn(t)
            out.append(r.get("braille_text") if isinstance(r, dict) else r)
        return out

    def version(self):
        """함수의 version() 결과. 없으면 None."""
        get = getattr(self.fn, "version", None)
        return get() if callable(get) else None


def as_translator(obj):
    """공개 API 입구: translate 를 가진 객체는 그대로, callable 은 CallableTranslator 로 (ko 의 callable 계약)."""
    if callable(getattr(obj, "translate", None)) or isinstance(obj, GuardedTranslator):
        return obj
    return CallableTranslator(obj)


def default_gateway(timeout: float = 60.0) -> UebApiTranslator:
    """환경 변수(저장소 최상위 .env 자동 로드)에서 ueb-api 주소·키를 찾아 번역기를 만든다 (ko default_gateway 와 같은 자리).

    주소: UEB_API_URL / 키: UEB_API_KEY. 주소가 없으면 TranslatorError."""
    load_env()
    return UebApiTranslator(timeout=timeout)


GatewayTranslator = UebApiTranslator   # ko 와 같은 이름 — 영어는 ueb-api 가 점역 게이트웨이다

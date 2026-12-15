"""번역기 약속과 구현 — 사전 번역기, ueb-api 연결 (층 2, 할 일 1-4·4-3).

번역기는 Translator 약속 하나로 주입합니다. 엔진은 어느 번역기인지 확인하지 않습니다.
- translate(texts): 입력마다 따로 점역해 순서대로 유니코드 점자(빈칸 U+2800)를 돌려준다.
  batch처럼 입력끼리 영향을 주지 않는다(2차 기획서 4.1).
"""
from __future__ import annotations

import csv
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Iterable, Mapping, Protocol, Sequence, runtime_checkable

from .brf import BLANK, to_unicode


class TranslationMissing(KeyError):
    """사전에 없는 글을 점역하려 할 때 (사전 번역기는 조용히 넘어가지 않는다)."""

    def __str__(self) -> str:
        return f"사전에 없는 글입니다: {self.args[0]!r}"


class TranslatorError(RuntimeError):
    """ueb-api 호출이 실패했을 때."""


@runtime_checkable
class Translator(Protocol):
    def translate(self, texts: Sequence[str]) -> list[str]:
        """입력 글마다 따로 점역한 유니코드 점자 목록."""
        ...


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


def normalize(braille: str) -> str:
    """ueb-api 결과의 빈칸(U+0020)을 U+2800으로, 줄바꿈을 지운다."""
    return braille.replace(" ", BLANK).replace("\r", "").replace("\n", "")


class DictTranslator:
    """사전 번역기 (할 일 1-4). 지침 예시·정렬 CSV의 원문 → 점자 쌍을 그대로 돌려준다.

    사전에 단락 전체가 없으면 문장으로 나눠 찾아 U+2800 하나로 잇는다. 하나라도 없으면 오류.
    """

    def __init__(self, entries: Mapping[str, str]):
        self._d = {k.strip(): normalize(v) for k, v in entries.items()}

    def __len__(self) -> int:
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
        return DictTranslator({**self._d, **other._d})

    def _one(self, text: str) -> str:
        key = text.strip()
        if key in self._d:
            return self._d[key]
        parts = split_sentences(key)
        if len(parts) > 1 and all(p in self._d for p in parts):
            return BLANK.join(self._d[p] for p in parts)
        raise TranslationMissing(text)

    def translate(self, texts: Sequence[str]) -> list[str]:
        return [self._one(t) for t in texts]


class UebApiTranslator:
    """ueb-api 연결 (할 일 4-3). 주소·키는 .env의 UEB_API_URL·UEB_API_KEY에서만 읽는다.

    batch 요청 필드는 서버 코드 기준 texts(0-6에서 실제 호출로 확인할 것).
    """

    def __init__(self, url: str | None = None, key: str | None = None, timeout: float = 60.0,
                 batch_path: str = "/api/convert/batch"):
        self.url = (url or os.environ.get("UEB_API_URL") or "").rstrip("/")
        self.key = key or os.environ.get("UEB_API_KEY") or ""
        if not self.url:
            raise TranslatorError("UEB_API_URL이 설정되지 않았습니다 (.env)")
        self.timeout = timeout
        self.batch_path = batch_path

    def _request(self, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.url + path, data=data, method="POST" if data else "GET")
        req.add_header("Content-Type", "application/json")
        if self.key:
            req.add_header("Authorization", f"Bearer {self.key}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310 (설정된 주소만)
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # 키가 로그에 남지 않도록 주소·경로만 적는다
            raise TranslatorError(f"ueb-api 호출 실패: {path}: {type(e).__name__}") from None

    def version(self) -> dict:
        """/version 응답 (실행마다 결과에 기록)."""
        return self._request("/version")

    def translate(self, texts: Sequence[str]) -> list[str]:
        if not texts:
            return []
        res = self._request(self.batch_path, {"texts": list(texts)})
        try:
            outs = [normalize(r["output"]) for r in res["results"]]
        except (KeyError, TypeError):
            raise TranslatorError("ueb-api batch 응답 형식이 예상과 다릅니다") from None
        if len(outs) != len(texts):
            raise TranslatorError("ueb-api batch 결과 수가 입력 수와 다릅니다")
        return outs


def load_env(path: str | Path = ".env", names: Iterable[str] = ("UEB_API_URL", "UEB_API_KEY")) -> None:
    """.env에서 이름이 정해진 값만 환경 변수로 읽는다(이미 있으면 그대로). 값은 출력하지 않는다."""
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

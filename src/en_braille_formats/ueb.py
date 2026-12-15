"""번역기 약속과 구현 — 사전 번역기, ueb-api 연결 (층 2, 할 일 1-4·4-3).

번역기는 Translator 약속 하나로 주입합니다. 엔진은 어느 번역기인지 확인하지 않습니다.
- translate(texts): 입력마다 따로 점역해 순서대로 유니코드 점자(빈칸 U+2800)를 돌려준다.
  batch처럼 입력끼리 영향을 주지 않는다(2차 기획서 4.1).
"""
from __future__ import annotations

import csv
import json
import os
import sys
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

    약속은 서버 코드(ueb_nameth_rbmt v5.10.1-beta `api/server.py`·`api/auth.py`)로 확인했다:
    POST /api/convert/batch {"texts": [...], "grade": 2} → {"results": [{"output", "success"}]},
    키는 X-API-Key 머리글(Authorization: Bearer도 받음), batch에는 `batch` 스코프 키가 필요하다.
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
            req.add_header("X-API-Key", self.key)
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
        res = self._request(self.batch_path, {"texts": list(texts), "grade": 2})
        try:
            results = res["results"]
            failed = [r.get("index", k) for k, r in enumerate(results) if not r.get("success", True) or r["output"] is None]
            if failed:
                raise TranslatorError(f"ueb-api가 점역하지 못한 입력: {failed[:5]}")
            outs = [normalize(r["output"]) for r in results]
        except (KeyError, TypeError, AttributeError):
            raise TranslatorError("ueb-api batch 응답 형식이 예상과 다릅니다") from None
        if len(outs) != len(texts):
            raise TranslatorError("ueb-api batch 결과 수가 입력 수와 다릅니다")
        return outs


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
    서버와 같은 줄표·말줄임표 처리를 위해 `uv sync --group ueb-local`(wordfreq)을 함께 쓴다.
    결과는 ueb-api의 grade 2와 같은 함수(`UEBConverter.text_to_braille`)에서 나온다.
    """

    def __init__(self, grade: int = 2):
        self._module = _import_ueb_braille()
        self._conv = self._module.UEBConverter()
        self.grade = grade

    def version(self) -> dict:
        return {"engine": "ueb_braille (local)", "version": self._module.__version__}

    def translate(self, texts: Sequence[str]) -> list[str]:
        return [normalize(self._conv.text_to_braille(t, grade=self.grade)) for t in texts]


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


# ---------------------------------------------------------------------------
# 블록 단위 점역 (2차 기획서 4.1 「점역 단위」, 4.4 문단 중간 쪽 바뀜)
# 블록 하나 = 점역 단위 하나. 블록끼리 이어 보내지 않는다. 입력은 모두 한 번의 batch로 보낸다.
# ---------------------------------------------------------------------------
from dataclasses import dataclass, field  # noqa: E402

from . import ir  # noqa: E402
from .alerts import Alerts  # noqa: E402


@dataclass
class Translated:
    """IR 노드 하나의 점역 결과. units는 노드 안의 점역 단위(목록 항목, 각주 단락 등)별 점자."""

    index: int
    units: list[str]
    mapping: str = "para"           # sentence | para (대응 단위)
    page_split_word: bool = False   # 원본 쪽 경계에서 낱말이 나뉨 (E-1)


@dataclass
class Translation:
    nodes: dict[int, Translated] = field(default_factory=dict)
    title: str | None = None
    running_head: str | None = None
    alerts: Alerts = field(default_factory=Alerts)


def _footnote_texts(node: ir.Footnote) -> list[str]:
    paras = node.paras or [node.text]
    # [확인 필요] 각주 표시 기호와 글을 잇는 법: 원고 표기대로 붙여 보냄 (decisions.md)
    return [node.mark + paras[0]] + paras[1:]


def _find_cut(whole: str, front: str, back: str, sep: str) -> tuple[int, bool]:
    """전체 점자에서 앞·뒤 조각의 경계 자리를 찾는다. (자리, 확실한가)"""
    if whole == front + sep + back:
        return len(front), True
    if front and whole.startswith(front) and whole[len(front):len(front) + len(sep)] == sep:
        return len(front), True
    if back and whole.endswith(back) and (not sep or whole[: len(whole) - len(back)].endswith(sep)):
        return len(whole) - len(back) - len(sep), True
    return -1, False


def translate_blocks(doc: ir.Document, translator: Translator, sentence_mapping: bool = False) -> Translation:
    """IR 문서를 블록 단위로 점역한다. 쪽·표·그림 노드는 점역하지 않는다.

    sentence_mapping이 참이면 단락을 문장으로도 보내 결과를 비교한다(다르면 PARA_ONLY_MAPPING).
    """
    out = Translation()
    texts: list[str] = []
    plan: list[tuple] = []

    def ask(s: str) -> int:
        texts.append(s)
        return len(texts) - 1

    body = list(doc.body)
    for i, node in enumerate(body):
        if isinstance(node, ir.Para):
            if node.cont:
                j = i - 2
                while not isinstance(body[j], ir.Para):
                    j -= 1
                front = body[j]
                sep = " " if node.join == "space" else ""
                plan.append(("cont", i, j, ask(front.text + sep + node.text), ask(front.text), ask(node.text)))
            else:
                sents = split_sentences(node.text) if sentence_mapping else []
                plan.append(("para", i, ask(node.text), [ask(s) for s in sents] if len(sents) > 1 else []))
        elif isinstance(node, ir.Heading):
            plan.append(("units", i, [ask(node.text)]))
        elif isinstance(node, ir.List):
            plan.append(("units", i, [ask(it.text) for it in node.items]))
        elif isinstance(node, ir.Footnote):
            plan.append(("units", i, [ask(t) for t in _footnote_texts(node)]))
        elif isinstance(node, ir.Break) and node.kind == "context" and node.symbol:
            plan.append(("units", i, [ask(node.symbol)]))
    title_k = ask(doc.meta.title) if doc.meta.title else None
    rh_k = ask(doc.meta.running_head) if doc.meta.running_head else None

    res = translator.translate(texts) if texts else []
    if len(res) != len(texts):
        raise TranslatorError("번역기 결과 수가 입력 수와 다릅니다")
    res = [normalize(r) for r in res]

    for step in plan:
        if step[0] == "units":
            _, i, ks = step
            out.nodes[i] = Translated(i, [res[k] for k in ks])
        elif step[0] == "para":
            _, i, k, sks = step
            t = Translated(i, [res[k]])
            if sks:
                if BLANK.join(res[s] for s in sks) == res[k]:
                    t.mapping = "sentence"
                else:
                    out.alerts.add("PARA_ONLY_MAPPING", f"블록 {i}", (), "문장별 점역을 이은 결과가 단락 통째 점역과 다름 (E-2)")
            out.nodes[i] = t
        else:
            _, i, j, kw, kf, kb = step
            node = body[i]
            whole, front, back = res[kw], res[kf], res[kb]
            sep = BLANK if node.join == "space" else ""
            cut, sure = _find_cut(whole, front, back, sep)
            if not sure:
                # 경계를 확실히 못 찾음: 원문 길이 비율로 가장 가까운 빈칸에서 자름 (CUT_UNSURE)
                full_len = len(body[j].text) + len(node.text)
                guess = round(len(whole) * len(body[j].text) / max(full_len, 1))
                if sep:
                    left, right = whole.rfind(BLANK, 0, guess + 1), whole.find(BLANK, guess)
                    cands = [c for c in (left, right) if c > 0]
                    guess = min(cands, key=lambda c: abs(c - guess)) if cands else guess
                cut = guess
                out.alerts.add("CUT_UNSURE", f"블록 {i}", ("R01-091",), "나뉜 문단의 쪽 경계 자리를 확실히 찾지 못함")
            head, tail = whole[:cut], whole[cut + len(sep):] if sure else whole[cut:].lstrip(BLANK)
            split_word = node.join == "none"
            if split_word:
                # E-1 기본값: 줄 끝 나눔 규칙(UEB §10.13)을 준용해 앞 조각 끝에 ⠤ (PAGE_SPLIT_WORD)
                head = head + "⠤"
                out.alerts.add("PAGE_SPLIT_WORD", f"블록 {i}", ("R01-091",), "원본 쪽 경계에서 나뉜 낱말 (E-1 기본값)")
            prev = out.nodes.get(j)
            if prev is not None:
                prev.units = [head]
                prev.page_split_word = split_word
            out.nodes[i] = Translated(i, [tail])
    out.title = res[title_k] if title_k is not None else None
    out.running_head = res[rh_k] if rh_k is not None else None
    return out

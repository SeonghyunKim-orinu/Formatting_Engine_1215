"""설정·오류·집계 — 모든 층이 쓰는 기반. .env 읽기(load_env·env), 파서 오류(ParseError),
변환 집계(tally), 원본 zip XML 태그 셈(zip_tag_counts), kordoc 찾기(converter). 패키지 안 다른 모듈을 가져오지 않는다."""
import functools
import os
import shutil
import zipfile
from pathlib import Path


def tally(notes, key, n=1):
    """파서가 스스로 한 변환·삭제를 센다 — 단계 검사기가 추측하지 않도록."""
    if notes is not None:
        notes[key] = notes.get(key, 0) + n


def zip_tag_counts(path, prefix: str, want: dict) -> dict:
    """zip 안 prefix 로 시작하는 .xml 에서 태그 수 {want[로컬명]: 수}. hwpx·docx(hwp 는 변환본)의 raw_counts 가 쓴다.
    파일을 열거나 읽지 못하면 예외를 그대로 낸다."""
    import xml.etree.ElementTree as etree
    out = {}
    with zipfile.ZipFile(path) as z:
        for nm in (n for n in z.namelist() if n.startswith(prefix) and n.endswith(".xml")):
            for el in etree.parse(z.open(nm)).getroot().iter():
                tag = el.tag.rpartition("}")[2]
                if tag in want:
                    out[want[tag]] = out.get(want[tag], 0) + 1
    return out


@functools.cache
def load_env():
    """저장소 최상위(braille_formats/)의 .env 를 환경변수로 — 처음 쓸 때 한 번 (이미 설정된 값은 유지, 따옴표 금지 규약).
    .env 는 git 미추적 — 시크릿은 파일로만 주입한다(.env.example 참조). import 때 읽지 않는다 —
    엔진을 쓰지 않는 호출자 환경까지 바꾸지 않게."""
    f = Path(__file__).parents[2] / ".env"
    if f.exists():
        for ln in f.read_text().splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, _, v = ln.partition("=")
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


def env(name: str, default=None):
    """환경변수 (.env 반영 후)."""
    load_env()
    return os.environ.get(name) or default


def converter():
    """kordoc 실행 파일 경로 — 환경변수 KORDOC_BIN(.env 포함, 경로나 PATH 에 있는 이름), 없으면 PATH 의 kordoc. 못 찾으면 None."""
    return shutil.which(env("KORDOC_BIN") or "kordoc")


class ParseError(RuntimeError):
    """원본을 읽지 못함 — 형식이 다르거나 깨진 파일, 변환 시간 초과. 파서 네 개(hwp·hwpx·docx·pdf)와
    pipeline 이 같은 예외를 낸다 (BadZipFile·KeyError·ValueError 등 원인별 예외를 하나로).
    원인 예외는 __cause__ 에 남는다. RuntimeError 를 이어받는다(외부 호출자의 except RuntimeError 호환용,
    저장소 안에는 그런 except 없음)."""


def parse_errors(fmt: str):
    """파서 extract()·document 조립 감싸기 — 안에서 난 예외를 ParseError(「형식 읽기 실패: 원인」)로."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(path, *a, **kw):
            try:
                return fn(path, *a, **kw)
            except ParseError:
                raise
            except Exception as e:
                raise ParseError(f"{fmt} 읽기 실패 ({Path(str(path)).name}): {type(e).__name__}: {e}") from e
        return wrapper
    return deco


__all__ = ["load_env", "env", "converter", "ParseError", "parse_errors", "tally", "zip_tag_counts"]

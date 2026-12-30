"""en_braille_formats — BANA Braille Formats 2016 기반 영어 점자 서식 엔진 (BRF 생성기).

다른 프로젝트에서 설치:
    pip install -e extract -e en   (저장소 최상위에서. 원고 읽기 층 braille_formats_extract 를 함께)

공개 계약 (라이브러리 연동, ko_braille_formats 와 같은 모양). 바꾸면 버전을 올린다:
    from en_braille_formats import parse_file, format_ir, ParseError, UnsupportedFormat, TranslatorError
    ir = parse_file(blob, "manuscript.docx")["ir"]            # 원본 바이트 → IR (docx)
    ir = parse_file(blob, "manuscript.docx", pdf=pdf_blob)["ir"]  # 인쇄 PDF 로 원본 쪽 경계 (영어만)
    out = format_ir(ir, translator=tr)                         # IR → brf·pages·asks·findings·engine_errors
  tr: translate(texts) 를 가진 번역기(UebApiTranslator 등) 또는 callable(text) → 점자 글. 주지 않으면 default_gateway().
  장애는 TranslatorError 예외, 사전에 없는 글 등 결과를 못 만든 이유는 engine_errors (translate 실패 규약).
  서식 규칙의 근거: docs/guideline/ (BANA 통합본·규칙 노트).

그 밖(pipeline.run·read, Result)은 개발용이라 바뀔 수 있다. 주소·키는 저장소 최상위 .env (UEB_API_URL·UEB_API_KEY·UEB_BRAILLE_PATH 등)."""
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path

from . import brf, ir, layout
from .translate import GatewayTranslator, TranslatorError, default_gateway


def _version() -> str:
    """패키지 버전 = git 태그 en/vX.Y.Z (pyproject setuptools_scm). 산출물(format_ir 의 version)에 함께 남긴다.

    소스 체크아웃에서 돌면 git 에서 지금 계산하고(개발 설치 메타데이터는 설치 시점 값에 멈추므로),
    git·setuptools_scm 이 없으면 설치 메타데이터, 그것도 없으면 0+unknown. 계산 규칙은 pyproject.toml 한 곳.
    """
    en = Path(__file__).resolve().parents[1]
    try:
        try:
            import tomllib
        except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
            import tomli as tomllib
        from setuptools_scm import get_version
        cfg = tomllib.loads((en / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools_scm"]
        if (en / cfg["root"] / ".git").exists():
            return get_version(root=str(en / cfg["root"]), tag_regex=cfg["tag_regex"],
                               git_describe_command=cfg["git_describe_command"],
                               fallback_version=cfg.get("fallback_version"))
    except Exception:
        pass
    try:
        return _dist_version("en_braille_formats")
    except PackageNotFoundError:  # 설치 없이 sys.path로 임포트한 경우
        return "0+unknown"


__version__ = _version()


def make_brf(doc: dict, translate, out_path: str = None) -> str:
    """IR dict → BRF 텍스트. format_ir 과 같은 경로에서 BRF 만 꺼낸다. out_path 주면 저장도 한다. doc 는 바꾸지 않는다."""
    from .pipeline import format_ir
    text = format_ir(doc, translator=translate)["brf"]
    if out_path:
        Path(out_path).write_bytes(text.encode("ascii"))
    return text


from braille_formats_extract.common import ParseError  # noqa: E402


def __getattr__(name):
    """pipeline 공개 이름은 처음 쓸 때 불러온다 (패키지 가져오기를 가볍게, ko 와 같은 방식)."""
    if name in ("parse_file", "format_ir", "UnsupportedFormat"):
        from . import pipeline
        globals()[name] = value = getattr(pipeline, name)
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))


__all__ = ["__version__", "parse_file", "format_ir", "ParseError", "UnsupportedFormat", "TranslatorError",
           "make_brf", "GatewayTranslator", "default_gateway", "ir", "layout", "brf"]

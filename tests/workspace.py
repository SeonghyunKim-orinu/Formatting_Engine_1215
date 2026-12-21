"""저장소 밖 작업 공간 자료(동화책·시험 원고)의 경로 — 시험과 scripts가 함께 씀.

자료 폴더는 환경 변수 또는 저장소 `.env`의 EN_BF_DATA_PATH, 없으면 저장소 옆 `../data`(작업 공간).
새로 받은 저장소에서는 이 값을 작업 공간의 `data` 폴더로 적으면 자료를 쓰는 시험이 건너뛰지 않음(ROADMAP 「이식 전」).
자료는 기사 글·동화책이라 저장소에 넣지 않는다.
"""
import os
from pathlib import Path

from en_braille_formats.translate.translators import load_env

ROOT = Path(__file__).resolve().parents[1]
DATA_ENV = "EN_BF_DATA_PATH"
BOOK_CSV = "보이지 않아도 괜찮아_점자정렬.csv"
BOOK_PDF = "보이지 않아도 괜찮아 영문 텍스트 편집본.pdf"


def data_dir(env_file: Path | None = None) -> Path:
    """작업 공간 자료 폴더: 환경 변수 → `.env`(기본은 저장소 것) → 저장소 옆 `../data`."""
    load_env(env_file if env_file is not None else ROOT / ".env", names=(DATA_ENV,))
    return Path(os.environ.get(DATA_ENV) or ROOT.parent / "data")


def book_csv() -> Path:
    """동화책 정렬 CSV (사전 번역기의 두 번째 사전)."""
    return data_dir() / BOOK_CSV


def book_pdf() -> Path:
    """동화책 인쇄 PDF (원본 쪽 경계 시험)."""
    return data_dir() / BOOK_PDF


def manuscript_dir() -> Path:
    """4단계 시험 원고(DOCX + 인쇄 PDF) 폴더."""
    return data_dir() / "sample" / "manuscript"

"""이식 전(ROADMAP 「이식 전」): 저장소 밖 경로를 환경 변수·.env로 바꿀 수 있다.

새로 받은 저장소(작업 공간 밖)에서도 자료 폴더·extract 사본을 가리킬 수 있어야 한다.
"""
import sys

import pytest

import workspace
from en_braille_formats.reader import document as d


def _unset(monkeypatch, name):
    """시험 동안 환경 변수를 비우고, 끝나면 시험 전 상태로 되돌린다(.env를 읽어 생긴 값도 지움)."""
    monkeypatch.setenv(name, "x")
    monkeypatch.delenv(name)


def test_data_dir_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv(workspace.DATA_ENV, str(tmp_path))
    assert workspace.data_dir() == tmp_path
    assert workspace.book_csv().parent == tmp_path
    assert workspace.manuscript_dir() == tmp_path / "sample" / "manuscript"


def test_data_dir_from_env_file(monkeypatch, tmp_path):
    _unset(monkeypatch, workspace.DATA_ENV)
    env = tmp_path / ".env"
    env.write_text(f"# 주석\n{workspace.DATA_ENV}={tmp_path / 'd'}\n", encoding="utf-8")
    assert workspace.data_dir(env_file=env) == tmp_path / "d"


def test_data_dir_defaults_to_workspace_data(monkeypatch, tmp_path):
    _unset(monkeypatch, workspace.DATA_ENV)
    assert workspace.data_dir(env_file=tmp_path / "없음.env") == workspace.ROOT.parent / "data"


def test_extract_path_from_env_file(monkeypatch, tmp_path):
    """EN_BF_EXTRACT_PATH도 UEB_BRAILLE_PATH처럼 .env에서 읽는다."""
    fake = tmp_path / "extract"
    (fake / "braille_formats_extract").mkdir(parents=True)
    (fake / "braille_formats_extract" / "__init__.py").write_text("", encoding="utf-8")
    (fake / "braille_formats_extract" / "docx.py").write_text("MARK = 'fake'\n", encoding="utf-8")
    _unset(monkeypatch, d.EXTRACT_ENV)
    monkeypatch.setattr(d, "_DEFAULT_EXTRACT", tmp_path / "없음")
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(f"{d.EXTRACT_ENV}={fake}\n", encoding="utf-8")
    for m in [m for m in sys.modules if m.startswith("braille_formats_extract")]:
        monkeypatch.delitem(sys.modules, m)
    mod = d.load_extract("docx")
    assert mod.MARK == "fake"
    for m in [m for m in sys.modules if m.startswith("braille_formats_extract")]:
        monkeypatch.delitem(sys.modules, m)

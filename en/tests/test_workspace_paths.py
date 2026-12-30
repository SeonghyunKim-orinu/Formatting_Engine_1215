"""이식 전(ROADMAP 「이식 전」): 저장소 밖 경로를 환경 변수·.env로 바꿀 수 있다.

새로 받은 저장소(작업 공간 밖)에서도 자료 폴더·extract 사본을 가리킬 수 있어야 한다.
"""
import sys

import pytest

import workspace
from en_braille_formats import document as d
from en_braille_formats import translate as T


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


def test_load_env_default_is_repo_root_env(monkeypatch):
    """path 없이 부르면 저장소 최상위 .env를 extract의 load_env로 읽는다 (ko와 같은 .env 하나, 12-24 이전)."""
    import braille_formats_extract.common as c
    seen = []
    monkeypatch.setattr(c, "load_env", lambda: seen.append(True))
    T.load_env()
    assert seen == [True]

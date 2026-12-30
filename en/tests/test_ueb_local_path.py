"""LocalUebTranslator가 설치 없이 경로(환경 변수 UEB_BRAILLE_PATH)에서 ueb_braille을 불러오는지 (이식 전 정리).

pyproject·requirements.txt에 이 컴퓨터의 폴더 경로를 적지 않기 위함. 가짜 ueb_braille 패키지로 시험한다.
"""
import sys

import pytest

from en_braille_formats import translate as translators

FAKE = '''
__version__ = "9.9.9-fake"
class UEBConverter:
    def text_to_braille(self, text, grade=2):
        return " ".join("\\u2801" * len(w) for w in text.split())
'''


@pytest.fixture
def no_real(monkeypatch):
    for m in [m for m in sys.modules if m == "ueb_braille" or m.startswith("ueb_braille.")]:
        monkeypatch.delitem(sys.modules, m)
    monkeypatch.setattr(sys, "path", [p for p in sys.path if "ueb_nameth_rbmt" not in p])
    monkeypatch.setattr(translators, "_installed_ueb_braille", lambda: None)


def test_local_translator_loads_from_env_path(no_real, monkeypatch, tmp_path):
    pkg = tmp_path / "ueb_braille"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(FAKE, encoding="utf-8")
    monkeypatch.setenv(translators.LOCAL_ENV, str(tmp_path))
    tr = translators.LocalUebTranslator()
    assert tr.version()["version"] == "9.9.9-fake"
    assert tr.translate(["ab c"]) == ["⠁⠁⠀⠁"]                 # 빈칸은 U+2800으로
    assert not list(pkg.glob("__pycache__"))                 # 남의 저장소에 캐시를 만들지 않음


def test_local_translator_without_path_says_how(no_real, monkeypatch, tmp_path):
    monkeypatch.delenv(translators.LOCAL_ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("braille_formats_extract.common.load_env", lambda: None)   # 저장소 최상위 .env도 읽지 않음
    with pytest.raises(translators.TranslatorError, match=translators.LOCAL_ENV):
        translators.LocalUebTranslator()

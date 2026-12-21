"""liblouis 역번역기 — 왕복 검증 ③의 두 번째(독립) 역번역기 (12-21 사용자 결정, RT Should).

점역에 쓴 로컬 ueb_braille로만 되돌리면 그 역번역기의 착오(⠦ his ↔ 여는 따옴표 등)를 번역기 탓과 가를 수 없어,
따로 만든 liblouis(UEB 2급 표 en-ueb-g2.ctb)로 한 번 더 되돌립니다. 엔진 코드가 아니라 검증 도구라 scripts/에 둡니다.

설치: liblouis 공식 Windows 배포판(github.com/liblouis/liblouis/releases, 예: liblouis-3.40.0-win64.zip)을 풀고
그 폴더를 .env의 LIBLOUIS_PATH에 적습니다(bin/liblouis.dll, share/liblouis/tables/). 저장소에는 넣지 않습니다.
라이선스: liblouis LGPL-2.1-or-later — 배포하지 않고 실행할 때 DLL을 부르기만 합니다.
공식 파이썬 바인딩(louis)은 PyPI에 없어(같은 이름의 PyPI 패키지는 다른 것) ctypes로 함수 하나만 부릅니다.
"""
import ctypes
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from en_braille_formats.translate.translators import load_env  # noqa: E402

ENV = "LIBLOUIS_PATH"
TABLES = ("unicode.dis", "en-ueb-g2.ctb")            # 입력은 유니코드 점자, UEB 2급


class LouisMissing(RuntimeError):
    """LIBLOUIS_PATH가 없거나 DLL·표를 찾지 못함."""


class LouisBack:
    """유니코드 점자 → 글 (liblouis lou_backTranslateString)."""

    def __init__(self, path: str | Path | None = None):
        if path is None:
            load_env(ROOT / ".env", names=(ENV,))
            path = os.environ.get(ENV)
        if not path:
            raise LouisMissing(f"{ENV}가 비어 있음 — liblouis 배포판 폴더를 .env에 적으세요")
        base = Path(path)
        dll = base / "bin" / "liblouis.dll"
        tables = base / "share" / "liblouis" / "tables"
        if not dll.exists() or not all((tables / t).exists() for t in TABLES):
            raise LouisMissing(f"{base}에 bin/liblouis.dll 또는 {', '.join(TABLES)}가 없음")
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(base / "bin"))
        self._lib = ctypes.CDLL(str(dll))
        self._lib.lou_version.restype = ctypes.c_char_p
        self._char = self._lib.lou_charSize()
        # DLL은 파일 이름을 Windows ANSI 코드 페이지로 읽음(경로에 한글이 있으면 UTF-8로는 못 찾음)
        enc = "mbcs" if os.name == "nt" else "utf-8"
        self._tables = ",".join(str(tables / t).replace("\\", "/") for t in TABLES).encode(enc)
        self.version = self._lib.lou_version().decode()

    def __call__(self, braille: str) -> str:
        if not braille:
            return ""
        ctype = ctypes.c_uint32 if self._char == 4 else ctypes.c_uint16
        codes = [ord(c) for c in braille]
        inbuf = (ctype * len(codes))(*codes)
        inlen = ctypes.c_int(len(codes))
        cap = len(codes) * 8 + 32
        out = (ctype * cap)()
        outlen = ctypes.c_int(cap)
        ok = self._lib.lou_backTranslateString(self._tables, inbuf, ctypes.byref(inlen), out,
                                               ctypes.byref(outlen), None, None, 0)
        if not ok:
            raise RuntimeError("liblouis 역번역 실패")
        return "".join(chr(out[i]) for i in range(outlen.value))

"""PDF 우선 엔진(pdffirst) 겉면 — 추출기 모듈은 pdffirst 안쪽을 이 모듈로만 가져온다. 안쪽 모듈 나눔이 바뀌면 아래 표만
고친다.

이름은 가져가는 순간 연다: 함수 안 `from ..pdffirst_api import pdfpage` 가 그때 pdffirst 를 연다 — 무거운 엔진을 PDF 를
읽을 때까지 열지 않고, 이 모듈을 열어도 엔진 쪽 import 가 돌지 않아 순환이 생기지 않는다. 값은 담아 두지 않고 매번 엔진
쪽에서 읽는다(엔진 모듈 속성을 바꿔 끼우면 그대로 따른다).
"""
import importlib

# 이름 → (pdffirst 안 모듈, 그 안 이름 — None 이면 모듈 자체)
_NAMES = {
    "pdfpage": ("pdfpage", None),             # 쪽 열기·글자층·쪽 그림
    "segment": ("segment", None),             # 공문서 칸 나누기(segment.blocks)
    "kordoc": ("docseg.kordoc_io", "kordoc"),  # kordoc JSON(칸·그림)
    "bold": ("docseg.pagefacts", "bold"),     # 영역 글자 가운데 굵은 글자 비율
    "size": ("docseg.pagefacts", "size"),     # 영역 글자 크기별 글자 수
    "build": ("exam.build", None),            # 시험지 빌드(exam.build.build)
    "profiles": ("profiles", None),           # 교과 프로파일 — 모듈 전역 ROOT·ACTIVE 를 바꾸므로 모듈째 넘긴다
}


def __getattr__(name):
    if name not in _NAMES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod, attr = _NAMES[name]
    m = importlib.import_module(f".vendor.pdffirst.{mod}", __package__)
    return m if attr is None else getattr(m, attr)

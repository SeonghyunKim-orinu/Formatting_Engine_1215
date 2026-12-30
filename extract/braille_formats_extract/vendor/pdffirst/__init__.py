"""PDF 우선 엔진 — 쪽 정보 층(pdfpage, pypdfium2), 공문서 칸 나누기(segment·docseg), 두 경로가 같이 쓰는 글자층 조립
(textlayer), 시험지 경로(exam). 입구는 둘이다 — 공문서는 segment.blocks(쓰는 곳 pdf.py), 시험지는 exam.build.build(쓰는 곳
pdf_exam.py).

pdf-extractor 저장소에서 옮겨 왔고, 원본은 더 쓰지 않으므로 이 엔진의 결함은 여기서 고친다. 각 모듈의 demo·__main__ 과 harness·tests
안내는 원본 저장소 기준이라 여기서는 돌지 않는다.
원본과 다른 곳: 가져오기 경로(패키지 상대), kordoc 실행 파일 찾기(docseg.kordoc_io → formats.hwp.converter, KORDOC_BIN),
표 틀을 표로 두는 인자(segment.blocks·tidy 의 unbox, docseg.cleanup.bands 의 head), 교과 원본 폴더(profiles 는
MATH_PDF_ROOT·SCIENCE_PDF_ROOT 를 쓸 때 읽고 비면 멈춤).
"""

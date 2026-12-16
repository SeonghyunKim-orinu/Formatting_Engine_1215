# 변경 기록

## 0.1.0.dev0 (로컬)

- 프로젝트 뼈대 생성 (3차 개발 계획서 2.3)
- `.gitignore` 보강: `env/`, `.env.*`(단 `.env.example` 제외), 시험·검사 도구 캐시, `*.log`·`out/`, `.claude/settings.local.json`, `desktop.ini`
- `.env.example`의 ueb-api 주소를 자리표시(`<ueb-api-host>`)로 바꿈
- uv 가상환경: `uv.lock`, `requirements.txt`(고정 버전) 추가, README에 가상환경 사용법 (0-2)
- 커밋 전 시험 훅 `scripts/pre-commit`, pytest 표시(`rule`, `ueb_api`) 등록, 층 등록 확인 시험 (0-8)
- 골든 정답 형식(`tests/golden/README.md`)과 Example 1-12·1-13 정답, 형식 시험, 검수 요청 문서 (1-5a)
- 설정 `standard.toml`·`config.py`: 블록 서식 표, 빈 줄 「없음」 조합, 각주 둘째 단락 5-3, 권 끝 문구 설정 (1-1)
- IR 노드·검증기(`ir.py`), 이유를 모두 모아 거부 (1-2)
- 쪽 번호 문자열 `numbers.py`: 이어지는 쪽 a·b·aa, 결합·마주 보는 쪽, 점자 쪽 번호 (1-3)
- 사전 번역기 `DictTranslator`(지침 예시·정렬 CSV), 번역기 약속 `Translator` (1-4)
- 줄 만들기 `lines.make_line` ↔ 쪽 채우기 약속 (1-6), 끝까지 흐름 IR → BRF와 `test_skeleton.py` (1-8)
- Section 1 예시 골든 정답 11개(검수 전 `verified=false`), 쪽 첫머리 빈 줄 확정 (1-5b, 1-7)
- 줄 바꿀 자리(빈칸·빗금·설정 시 하이픈), 긴 낱말 나눈 꼴과 강제 분할 (2-1, 2-2)
- 블록 서식 적용 시험: 단락 3-1·1-1, 문맥 전환, 종결선, 단순 목록 (2-4)
- 쪽 채우기·쪽 틀·쪽 바뀜 표시·번호 없는 쪽·결합 번호·각주·권 끝 문구 단위 시험, 권 끝 문구 주석 규칙 번호 바로잡음 (3-1~3-6)
- lint·점자 보존 검사가 위반을 잡는지 시험 (3-7)
- ueb-api 연결부 가짜 서버 시험, 실제 연결 시험 자리 `tests/integration/` (4-3)
- 공개 API 시험, 동화책 한 권 끝까지 BRF 시험 `tests/test_book.py` (4-4)
- Section 4 제목: 균형 잡힌 가운데 제목, running head 뒤 제목 3줄, 쪽 번호 줄에만 못 들어가는 낱말은 다음 줄로, 제목 검사(lint), 골든 7개 (5-1~5-4)
- 이 컴퓨터의 ueb_braille로 점역하는 `LocalUebTranslator`와 의존성 그룹 `ueb-local`, `-m ueb_local` 시험(골든 사전 대조·동화책 한 권·4-5 나눈 꼴)
- ueb-api 연결부를 서버 코드에 맞춤: `X-API-Key` 머리글, batch `grade`, 실패 항목 오류 처리
- 골든 입력 IR의 원문 영어 오기 바로잡음(Example 1-8, Sample 1-1, Sample 1-3)
- 12-15 전체 검토 고칠 점: 빈 원본 쪽 결합 번호(R01-119), 목록 뒤 각주 구분선 앞 빈 줄(RC-081), 각주 뒤 쪽 바뀜 표시 앞 빈 줄(RC-087), 이어지는 목록 사이 빈 줄(R08-011), 로마·아라비아 결합 거부(R01-115), 엔진 오류를 engine_errors로·설정 검사, lint R04-016 각주 오탐
- 병합 전 검토: 목록 → 쪽 바뀜 → 다른 목록일 때 빈 줄은 표시 뒤에만(R08-014), 그림·표만 있는 본문은 engine_errors
- 4-1 `document`: extract(로컬 사본 경로) 결과 → 영어 IR, DOCX에서 들여쓰기·목록 여부 읽기
- 4-2 `pdfpages`: 인쇄 PDF(pypdf) 대조로 원본 쪽 경계·문단 분할(cont·join)·각주 쪽, `PAGE_COUNT_MISMATCH`
- 4-4 `parse_file`: DOCX + 인쇄 PDF → IR. 시험 원고(Word로 만든 CNN 기사 5쪽)와 정답, 끝까지 BRF 시험, `scripts/render_manuscript.py`
- 4-2 보강: 동화책 인쇄 PDF로 시험(85문장 중 84문장이 쪽 지도와 같음), 숫자만 다른 머리말 걷기, 쪽 순서·글 순서 사슬
- 로컬 ueb 엔진은 `.env`의 `UEB_BRAILLE_PATH`에서 불러옴 — `pyproject.toml`·`uv.lock`에 이 컴퓨터의 경로를 남기지 않음
- `scripts/golden_sheet.py`: 골든 정답 대조표
- `hyphen_break`: 낱말 첫머리 com 약자 `⠤` 뒤에서 줄을 바꾸지 않음 (G7)
- 권 끝 문구로 마지막 줄을 넘길 때 바로 위 제목도 함께 넘김, 점자 보존 유지 (R01-048·R04-016)
- 시험이 없던 자동 활용 규칙 42개를 시험 20개로 확인(규칙 99 → 138/219), 같은 중요도 cell-5 제목 사이 빈 줄 없앰 (R04-030)
- 반자동 활용 규칙 12개 시험(규칙 → 150/219), 인쇄 PDF에서 가려지거나 인쇄되지 않은 쪽 번호를 앞뒤 인쇄 번호로 채움 (R01-104·105)
- 번역기를 `translators`(층 1)로 분리, `ueb`(층 2)에는 블록 단위 점역만 남김. 동작 변경 없음 — `ueb.DictTranslator` 등은 `translators.DictTranslator`로

# 1차 완료 기준 점검 (3차 계획서 6.4)

기준 커밋: `develop` `cc14613` (2026-12-21). 시험 숫자는 여기 적지 않고 README 「6. 시험」 표(`scripts/stats.py --write`)를 봅니다(12-22). 다시 점검할 때는 아래 「확인한 명령」을 그대로 돌리고 이 표를 고칩니다.

## 요약

| # | 기준 (계획서 6.4) | 판정 | 남은 것 |
|---|---|---|---|
| 1 | BRF의 모든 줄 ≤ 그 줄에 쓸 수 있는 칸 수, 모든 쪽 ≤ 25줄 | **충족** | – |
| 2 | 시험 목록을 칸 단위로 모두 통과 | **부분** | 작성자 대조 **25/25**(12-21), 알려진 차이 2(Q2·Q6 — 전문가 답 대기), unbecoming 나눈 꼴(ueb-api 요청) |
| 3 | ueb-api를 연결해 표 없는 원고 한 권이 끝까지 BRF, 원본 쪽 번호·쪽 바뀜 표시 | **충족 (dev 서버 기준)** | 12-24 실제 ueb-api dev `3d80e5d`로 시험 원고 한 권 9쪽 BRF, lint 0·보존 통과. 운영 서버(:8151)는 미확인 |
| 4 | 강제 분할·`CUT_UNSURE`·목록·각주는 `findings`, 표와 쪽 번호 문제는 `asks` | **충족** | `PAGE_LABEL_CHANGED`는 쪽 번호 관련이지만 `findings`(12-21 사용자 결정) |
| 5 | 층 경계 시험 통과 | **충족** | – |
| 6 | 모든 시험 결과가 점자 보존 검사 통과 | **충족 (엔진 자기 기록 기준)** | 보존 검사는 엔진이 남긴 줄 기록으로 되돌려 비교함 — 쪽만 보고 하는 독립 확인은 왕복 검증 ①(아래 6). 엔진 오류로 BRF를 내지 않는 결과는 검사 대상 아님 |

엔진 쪽에서 더 할 일 없이 남은 것은 **작성자 대조(2)** 와 **외부 답(2: Q2·Q6, unbecoming 요청)** 입니다.

## 기준별 근거

### 1. 줄 칸 수·쪽 줄 수 — 충족

- `check/lint.py`의 `check`가 모든 결과의 쪽마다 줄 수(`lines_per_page`)·줄마다 칸 수(`cells_per_line`)를 검사하고, 1줄 원본 쪽 번호와 25줄 점자 쪽 번호 자리도 봅니다(R01-092~094·137·143).
- 모든 시험의 `format_ir` 결과를 모아 보니(아래 「확인한 명령」 2) 기본 337번·로컬 엔진 19번 호출에서 칸 수·줄 수 위반 **0**.
  lint가 나온 14건은 모두 일부러 넣은 원고 문제입니다: 무작위 원고의 금지 제목 조합 13건(R04-029·038, 5-3 lint가 잡아야 하는 것), 줄 끝 검사 시험 1건.
- 시험 원고 한 권: `tests/integration/test_manuscript.py::test_manuscript_formats_to_brf`가 칸 수·줄 수를 따로 단언.
- 무작위 원고 1,500개(`scripts/fuzz_layout.py`) 보존·lint 실패 0 (12-16). 이 검사는 lint·보존·예외만 판정하고 배치가 맞는지는 보지 않습니다(배치는 단위·골든 시험). 12-22부터 원고 30%는 나눈 꼴 사전 없이 강제 분할을 지납니다(점검 S3).

### 2. 시험 목록 칸 단위 통과 — 부분

시험 목록(2차 기획서 5.3, `.claude/rules/testing.md`): 골든 25개(layout 23 + numbers 2, 12-21 08·16장 5개 더함) + 나눈 꼴 2개.

| 항목 | 결과 |
|---|---|
| 골든 layout 23개 (`test_golden_layout`) | 모두 칸 단위 통과, 작성자 대조 끝(`verified = true`, 12-21) |
| 골든 numbers 2개 (Example 1-12·1-13, 17줄) | 모두 통과, 작성자 대조 끝 |
| 알려진 차이 (`test_golden_layout_known_differences`) | xfail 2: Example 1-4 가운데 정렬 앞 빈칸 8 vs 9(**Q2** — 앞 빈칸 수만 뺌, 권 끝 문구 글과 25줄 자리는 본 비교, 12-22 점검 S5), Example 4-2 제목·저자 사이 빈 줄(**Q6**). 비교 줄에서 뺀 차이이며 남은 질문 |
| meningitis 나눈 꼴 | 로컬 엔진으로 UEB 예시와 같음 |
| unbecoming 나눈 꼴 | xfail 1: 조각 becoming이 be 약자(⠆)로 나옴 — **ueb-api 쪽 요청**(4-5). 엔진은 그 자리를 버리고 다른 자리에서 나눔(L3) |

12-21 작성자가 골든 25개를 원본 PDF와 대조해 모두 `verified = true`로 확정했습니다(**25/25**). R04-040·041이 규칙 수에 정식으로 들어가 165 → **167/221**. 「모두 통과」까지 남은 것은 Q2·Q6(전문가 답)과 unbecoming(ueb-api)입니다.

### 3. 원고 한 권 끝까지 — 충족 (dev 서버 기준)

- 시험 원고(DOCX + 인쇄 PDF, `data/sample/manuscript/`)가 `parse_file` → `format_ir` → BRF 9쪽. lint 0·보존 통과, 원본 쪽 번호가 쪽 바뀜 표시 줄 끝(R01-095)이나 1줄 오른쪽 끝(R01-092)에 모두 나옴, 쪽마다 FF.
  - 사전 대신 길이 번역기: `test_manuscript_formats_to_brf`
  - 로컬 UEB 엔진(`LocalUebTranslator`): `tests/integration/test_ueb_local.py::test_test_manuscript_end_to_end`
- 원고에는 표가 하나 있어 `TABLE_SKIPPED`(asks)로 넘깁니다. 「표 없는 원고」 조건보다 넓게 확인한 셈입니다.
- 동화책 「보이지 않아도 괜찮아」도 로컬 엔진으로 끝까지(`test_book_end_to_end_with_engine`).
- **실제 ueb-api(12-24):** dev `v5.10.2-beta` `3d80e5d`로 시험 원고 한 권 — `tests/integration/test_ueb_api_live.py::test_manuscript_end_to_end_from_real_api`(`-m ueb_api`). `/version`은 결과(`translator_version`)에 기록됨.
- **남은 것:** 운영 서버(:8151) 확인은 이식(6단계) 때. batch 응답에 `unsupported_latex`가 없어 실제 서버에서는 `MATH_UNREAD`가 나오지 않음(ueb-api 요청 2).

### 4. 알림 나누기 — 충족

`common/alerts.py`:

| 계획서의 항목 | 코드 | 묶음 | 시험 파일 수 |
|---|---|---|---|
| 강제 분할 | `FORCED_SPLIT` | findings | 7 |
| 자른 자리 불확실 | `CUT_UNSURE` | findings | 4 |
| 목록 (중첩 목록) | `NESTED_LIST` | findings | 1 |
| 각주 배치 | `FOOTNOTE_PLACED` | findings | 2 |
| 표 | `TABLE_SKIPPED` | asks | 5 |
| 쪽 번호 문제 (인쇄 쪽 수·번호 불일치, 스캔 PDF) | `PAGE_COUNT_MISMATCH` | asks | 4 |

- 단순 목록은 블록 서식대로 놓을 뿐 알림이 없습니다. 「목록 처리」 알림은 1차 범위 밖인 중첩 목록(`NESTED_LIST`)입니다.
- 쪽 번호 표기를 바꾼 곳(R01-124·125)은 `PAGE_LABEL_CHANGED`로 **findings**에 둡니다. 규칙대로 바꿨고 전사자 주에 적을 일이라 사람이 정할 질문이 아니기 때문입니다(12-21 사용자 결정). 기준 4의 「쪽 번호 문제는 asks」와 글자로는 다르므로 적어 둡니다.

### 5. 층 경계 — 충족

`tests/test_boundary.py` 통과(모든 모듈이 `LAYER`에 있고 자기보다 아래 층만 import).

### 6. 점자 보존 — 충족 (엔진 자기 기록 기준)

- `api.format_ir`가 모든 결과에 `check/preserve.py`를 돌려 `preserve_problems`를 채웁니다.
- 시험 파일 21개(단언 31곳)가 `preserve_ok`를 직접 단언합니다. 골든은 모두 단언합니다(`tests/test_golden.py` `test_golden_layout`).
- 단언하지 않는 시험까지 보려고 모든 `format_ir` 호출을 모았더니(「확인한 명령」 2, 12-21 `cc14613`) 기본 337번·로컬 엔진 19번 중 **보존 실패 0**.
  엔진 오류(`engine_errors`)로 BRF를 내지 않은 58번(빈 본문·잘못된 설정 등을 일부러 넣는 시험)은 검사할 결과가 없어 뺐습니다.
- **이 판정의 한계(12-22 점검 S7):** 보존 검사는 엔진이 쪽을 채우며 남긴 줄 기록(`Placement`)으로 블록 점자를 되살려 비교합니다.
  기록 자체가 틀리면(엔진이 줄을 잘못 놓고 기록도 그렇게 남기면) 같이 틀려 잡지 못합니다. 그래서 「충족」은 **엔진의 결과가 엔진 자신의 기록과 맞는다**는 뜻입니다.
  기록 없이 완성된 쪽만 보고 블록 점자를 되찾아 견주는 독립 확인은 왕복 검증 ①(`check/roundtrip.py`, `scripts/roundtrip.py`)입니다:
  시험 원고·동화책·배치 골든 23개 ① 차이 0, 무작위 원고 1000개 중 ① 다른 문서 8(걷어내기 모호, 12-21).

## 확인한 명령

1. 시험 — 통과 수·규칙 수는 README 「6. 시험」(`uv run python scripts/stats.py --write`). 여기에는 판정에 쓰는 내용만 적습니다.

   ```text
   uv run pytest -q -rxXs
     실패 0이어야 함
     xfail: test_golden_layout_known_differences[example_1_4] (Q2), [example_4_2] (Q6)
     skipped: test_long_word_split.py:183 (대문자 표시가 든 줄 — 원문 조각 아님)
   uv run --group ueb-local python -m pytest -m ueb_local -q -rxXs
     실패 0, xfail 1 (unbecoming)
   uv run pytest -q tests/test_golden.py tests/test_boundary.py
     실패 0, xfail 2 (위 Q2·Q6)
   ```

2. 모든 `format_ir` 결과의 보존·lint 모으기 — 엔진·시험은 그대로 두고 저장소 밖 임시 플러그인으로 `api.format_ir`를 감싸 결과만 읽음(`-p preserve_audit`). 기본 337번 호출(엔진 오류 58)·로컬 엔진 19번, 보존 실패 0, lint 14건(위 1 참고).

## 1차 완료까지 남은 것

| 무엇 | 누가 | 막는 기준 |
|---|---|---|
| ~~골든 원본 PDF 대조, `verified = true`~~ — 12-21 25/25 완료 | 작성자 | 2 |
| Q2·Q6 (알려진 차이 2) | 점역 전문가 (엔진 완성 뒤 모아서) | 2 |
| unbecoming 나눈 꼴 — be 약자를 만들지 않게 | ueb-api 쪽 (박은서 님 쪽 요청 경로) | 2 |
| 가로획 글자 Đ·đ — UEB §4.2 표대로 `⠈⠒`(@3) + 글자로, Đ 한 글자로 대문자 낱말 표시(⠠⠠)가 붙지 않게(통합본:14448). 지금은 `⠙⠸`(D_)·`⠠⠠⠙⠸`, 왕복 검증 ③에서 찾음(12-21) | ueb-api 쪽 (박은서 님 쪽 요청 경로) | – (번역기 몫, 서식 엔진 기준 밖) |
| ~~ueb-api 키로 실제 서버 한 권 점역, `/version` 기록~~ — 12-24 dev 서버로 완료 | – | 3 |

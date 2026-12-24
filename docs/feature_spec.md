# 서식 엔진 기능 개발서

ueb-api가 점역한 점자를 BANA *Braille Formats 2016* Section 1·4(+ 8장 목록·16장 각주 일부)에 따라 쪽에 놓아 BRF로 내는
`en_braille_formats`의 **기능별 명세**입니다. 기능마다 무엇을 받고 무엇을 내는지, 어느 모듈이 맡는지, 근거 규칙, 설정 키,
알림, 시험, 한계를 한곳에 모았습니다.

| 이 문서에 없는 것 | 볼 곳 |
|---|---|
| 설치·실행·써 보기, 시험 숫자 | `README.md` (시험 숫자는 「6. 시험」 표 — `scripts/stats.py --write`로만 갱신) |
| 코드를 처음부터 읽는 순서 | `docs/engine_walkthrough.md` (12-16 기준이라 그 뒤 더한 모듈은 이 문서 참고) |
| 결정의 날짜·근거·누가 정했는지 | `docs/decisions.md` |
| 바뀐 것 | `docs/CHANGELOG.md` |
| 점역 전문가에게 물을 것 | `docs/expert_questions.md` |
| 1차 완료 기준 점검 | `docs/completion_check.md` |
| 규칙별 시험 분류(A·B·C) | `docs/rule_coverage.md` |

기준: `develop` 2026-12-22. 규칙 번호(R01-079 등)는 작업 공간의 `rule/NN_*.md`, 「통합본」은 BANA 지침 통합본 md입니다.

---

## 1. 전체 흐름

```text
DOCX ──read_document──▶ IR dict ──place_pages(인쇄 PDF)──▶ IR dict(원본 쪽 경계)        ← api.parse_file
                                     │
IR dict ──validate──▶ Document ──translate_blocks(번역기)──▶ Translation                ┐
        ──build_blocks──▶ 블록 목록 ──fill(make_line·divider)──▶ 채운 쪽               │ api.format_ir
        ──frame.apply──▶ 25줄 쪽 ──preserve·lint──▶ Result(brf, 알림, 검사)            ┘
```

| 층 | 모듈 | 맡은 일 | 기능 절 |
|---|---|---|---|
| 0 | `common/config` · `brf` · `alerts` | 설정 읽기, 유니코드↔BRF, 알림 | 2.10 · 2.11 · 2.12 |
| 1 | `model/ir` | IR 노드와 검증 | 2.1 |
| 1 | `layout/numbers` | 원본·점자 쪽 번호 문자열 | 2.5 |
| 1 | `translate/translators` | 번역기 약속과 세 구현 | 2.3 |
| 2 | `translate/ueb` | 블록 단위 점역, 수식 구간, 쪽에서 나뉜 낱말 | 2.3 |
| 2 | `layout/lines` | 줄 만들기, 긴 낱말 나누기 | 2.4 |
| 3 | `layout/paginator/` | 쪽 채우기(블록·빈 줄·쪽 바뀜·각주·제목·권 끝) | 2.6 |
| 3 | `layout/frame` | 쪽 틀(번호 자리, running head) | 2.7 |
| 4 | `reader/document` · `pdfpages` | 원고 → IR, 인쇄 PDF 쪽 경계 | 2.2 |
| 4 | `check/lint` · `preserve` | 서식 검사, 점자 보존 검사 | 2.8 |
| 4 | `check/trace` · `unformat` · `roundtrip` | 대시보드·왕복 검증용 기록과 걷어내기 | 2.9 (동결) |
| 5 | `api` | `parse_file`, `format_ir`, `Result` | 2.13 |

층 규칙: 모듈은 자기보다 아래 층만 import합니다(`tests/test_boundary.py`가 검사). 엔진 안 점자는 처음부터 끝까지 유니코드
(U+2800~28FF)이고, BRF(NABASCII)로는 출력 직전에 한 번만 바꿉니다.

### 1.1 등급 (MoSCoW)과 지금 상태

| 등급 | 기능 | 상태 |
|---|---|---|
| Must | IR, 사전·로컬 번역기, 줄 만들기, 단락, 쪽 채우기, 쪽 틀, 쪽 번호, 쪽 바뀜 표시, lint·보존 검사, DOCX·PDF 리더, 공개 API | 완료 |
| Should | 긴 낱말 나누기, 목록·문맥 전환·종결선, 각주, 권 끝 문구, Section 4 제목 | 완료 |
| Could | 긴 숫자 나누기(2-3), running head 켜기, `hyphen_break`, 문자·숫자 조합 쪽 번호 | running head·`hyphen_break`·조합 쪽 번호는 설정·함수로 있음, 긴 숫자는 없음 |
| Won't (1차) | 표(12-24부터 단순 표는 놓음 — 아래 「표」), 중첩 목록, 표제지, 서체, 분권, 양면, 그림 설명, 웹페이지(HTML) 리더 | 만들지 않고 알림만(`TABLE_SKIPPED`·`NESTED_LIST`·`IMAGE_SKIPPED`) |

---

## 2. 기능 명세

각 기능은 같은 칸으로 씁니다: **목적 · 입력/출력 · 모듈 · 동작 · 근거 · 설정 · 알림 · 시험 · 한계와 남은 질문**.

### 2.1 IR (중간 표현)과 검증

- **목적:** 원고 종류와 상관없이 엔진이 받는 한 가지 모양. 서식 정보(블록 종류)와 원본 쪽 경계만 담고 점자는 담지 않습니다.
- **입력/출력:** dict(JSON 모양) → `ir.Document(meta, body)`. 잘못된 곳은 모두 모아 `IRError(reasons)` 하나로.
- **모듈:** `model/ir.py` — `validate`, 노드 dataclass, `math_spans`, `clean_text`, `para_chains`, `chain_text`.

| 노드 | 필드 | 뜻 · 근거 |
|---|---|---|
| `Meta` | `language`, `title`, `running_head` | 서명(본문 1쪽 1줄, R01-064), running head 글(R01-070) |
| `Page` | `n`, `kind`(normal·combined·facing·unnumbered), `last`, `implied` | 원본 쪽의 시작. 결합·마주 보는 쪽은 `last`(R01-114~119) |
| `Para` | `text`, `style`(indented 3-1 · blocked 1-1), `cont`, `join`(space·none) | R01-079·080. `cont`는 앞 원본 쪽에서 이어지는 뒷부분(R01-091) |
| `Heading` | `text`, `level`(1 가운데 · 2 cell-5 · 3 cell-7) | Section 4, 설정 `[headings]` |
| `List` / `ListItem` | `items`, `level` | 단순 목록 1-3(R08). level 2 이상은 1단계로 내고 알림 |
| `Footnote` | `mark`, `text`(단락은 `\n`) | R16-012~021 |
| `Break` | `kind`(context·termination), `symbol` | 문맥 전환 R01-084~086, 종결선 R01-028 |
| `Table`, `Image` | `raw` | 1차 범위 밖, 놓지 않고 알림 |

- **검증 규칙:** 빈 글 거부(보이지 않는 글자를 지운 뒤에도, 12-17 N7), `cont` 단락은 `page` 바로 뒤이고 앞에 단락이 있어야 함,
  수식 구간 `\(…\)` 짝(나뉜 단락은 이어 붙인 글로 봄, 12-17 N1), level은 1 이상 정수.
- **글 정리:** `clean_text` — 폭 없는 빈칸 등 보이지 않는 글자 지움, U+00A0 → 빈칸(12-17 I1). HTML 엔티티 풀기는 리더 옵션(I2).
- **원문 글자 `\(`:** IR에서 `\\(`로 적으면 원문 글자, 번역기에 보내기 직전 `unescape_literal`로 되돌림(12-17 N2).
- **시험:** `tests/unit/test_ir.py`, `test_math_spans.py`, `test_input_cleanup.py`, `test_literal_parens.py`.
- **한계:** 노드 종류·필드는 2차 기획서 2.2의 `(안)`대로 확정(1-2). 위·아래 첨자는 extract가 주지 않아 없음([확인 필요], extract 요청).

### 2.2 원고 읽기 — DOCX → IR, 인쇄 PDF → 원본 쪽 경계

- **목적:** 사람이 가진 원고(DOCX + 인쇄 PDF)를 IR로. 인쇄본 쪽 번호와 쪽 경계를 IR `page` 노드로 넣습니다.
- **입력/출력:** `api.parse_file(path, pdf=None, *, html_entities=False)` → IR dict. 원고 읽기 알림은 dict의 `"alerts"` 키에 담겨 `format_ir` 결과로 이어짐.
- **모듈:** `reader/document.py`(`read_document`, `build_ir`, `read_docx_info`), `reader/pdfpages.py`(`read_pdf_pages`, `strip_furniture`, `place_pages`).
- **동작 (DOCX):**
  - 글 추출은 한글 서식 엔진의 `extract`를 **경로로 불러** 씁니다(`.env` `EN_BF_EXTRACT_PATH`, 없으면 작업 공간 사본). 태그 고정 설치는 이식 때(0-4).
  - 단락 스타일로 제목 수준·들여쓴/블록 단락·목록을 가름. 머리말·꼬리말은 읽지 않음(R01-013).
  - 각주·미주, 수식(OMML → `\(LaTeX\)`), 글상자, 문서 안 쪽 나눔을 IR로. 빈 단락·빈 각주는 거름(12-17 I3).
- **동작 (PDF):**
  - `pypdf`로 쪽마다 글을 읽고, 위·아래 3줄의 머리말·꼬리말·쪽 번호를 걷어 냄(`strip_furniture`).
  - IR 글과 쪽 글을 맞대어 쪽이 시작하는 자리를 찾고, 단락 가운데면 단락을 나눠 `cont`·`join`을 붙임(4-2).
  - 쪽 경계에서 나뉜 낱말은 앞·뒤 조각으로 나눔(E-1 기본값 → 2.3). 수식 첫머리 쪽은 인쇄된 모양으로 대조(12-17 P).
- **PDF 없이:** `pdf`를 주지 않으면 Word가 마지막 저장 때 남긴 쪽 흔적으로 **문단 단위** 쪽 경계만 잡음(문단 중간 쪽 바뀜은 못 찾음).
- **근거:** R01-091(쪽에서 나뉜 단락), R01-095~110(쪽 바뀜 표시), §1.10.1(쪽 경계의 낱말).
- **알림:** `PAGE_COUNT_MISMATCH`(쪽 수·순서가 맞지 않음, 글 층 없는 스캔 PDF, 번호 거꾸로·반복 — 12-17 P1·P2), `MATH_UNREAD`(못 읽은 수식).
- **시험:** `tests/unit/test_document.py`, `test_pdfpages.py`, `test_pdf_math_match.py`, `test_split_paragraphs.py`,
  `tests/integration/test_manuscript.py`(시험 원고 DOCX+PDF), `tests/test_book.py`(동화책 PDF 32쪽).
- **한계:** HWPX 리더 없음. 표는 병합 칸·표 속 표·그림이 없는 단순 표만 `rows`·`header_rows`(DOCX `w:tblHeader`)로 읽고, 나머지는 칸 글만(`TABLE_SKIPPED`). 웹페이지(HTML) 리더는 1차 Won't(12-17 W1). PDF가 없거나 깨지면 원인을 말하는 `ValueError`(12-17 R2).

### 2.3 점역 연결 — 번역기 약속과 블록 단위 점역

- **목적:** 글 → 점자는 엔진이 하지 않습니다. 번역기를 약속(`Protocol`) 하나로 받아 블록 단위로 부르고, 결과 모양은 바꾸지 않습니다(R01-002).
- **번역기 약속:** `translate(texts: Sequence[str]) -> list[str]` (`translate/translators.py`의 `Translator` Protocol). 세 구현은 고를 수 있는 인자 `math_mode`도 받음.

| 구현 | 쓰는 곳 | 설정 |
|---|---|---|
| `DictTranslator` | 단위·골든 시험(지침 예시 사전, 동화책 정렬 CSV). 없는 글이면 `TranslationMissing` | – |
| `LocalUebTranslator` | 1차 점역(같은 엔진의 로컬 라이브러리), `-m ueb_local` 시험 | `.env` `UEB_BRAILLE_PATH` |
| `UebApiTranslator` | 실제 ueb-api(이식 때). `/version`을 결과에 기록 | `.env` `UEB_API_URL`·`UEB_API_KEY` |

- **`GuardedTranslator`:** 어느 번역기든 감싸서 결과를 점검합니다 — 개수, 글이 있는데 빈 점자, 6점 밖 글자(모두 `TranslatorError`), ASCII 빈칸 → U+2800, 줄바꿈이 낱말을 붙이지 않게(12-17 V1~V3). 모양을 고치거나 버리지 않고 오류로 냄(R01-002).
- **블록 단위 점역 `translate_blocks(doc, translator, sentence_mapping=False, math_mode="nemeth") -> Translation`:**
  - 블록 하나 = 점역 단위 하나. 블록끼리 이어 보내지 않음. 보낼 글을 모아 번역기를 **한 번(batch)** 부름.
  - 목록 항목, 각주 단락(첫 단락은 표시 기호를 붙여서)은 블록 안의 단위(`Translated.units`).
  - `sentence_mapping`이면 단락을 문장으로도 보내 비교, 다르면 단락 통째 결과(E-2 기본값, `PARA_ONLY_MAPPING`).
  - **수식 구간:** IR 글 안 `\(…\)`이 든 블록만 `[translate] math_mode`로(12-17 M1·M2). 수식 구간 든 글의 돈 `$`는 `\$`로 보냄.
    번역기가 모르는 LaTeX 명령(`last_unsupported`)은 `MATH_UNREAD`(12-17 U2).
  - **원본 쪽에서 나뉜 낱말(E-1 기본값):** UEB §10.13에 따라 조각마다 점역해 이어 붙이고 자리를 찾음(12-17 W1).
    못 찾으면 수식 밖 빈칸에 놓고 `CUT_UNSURE`(W2). 나뉜 것은 `PAGE_SPLIT_WORD`.
  - 긴 낱말 나누기에 쓸 (보낸 글, 점자) 쌍 `sources`와 원고 소프트 하이픈 음절 `syllables`(12-17 N6)를 함께 냄.
- **근거:** R01-002(점자 모양 보존), UEB §10.13, E-1·E-2 기본값, Nemeth 수식 switch 지시자.
- **설정:** `[translate] math_mode` = `nemeth`(기본, (안)) | `ueb_technical`.
- **알림:** `PARA_ONLY_MAPPING`, `PAGE_SPLIT_WORD`, `CUT_UNSURE`, `MATH_UNREAD`. 번역기 오류는 `engine_errors`.
- **시험:** `tests/unit/test_dict_translator.py`, `test_translator_output.py`, `test_page_split_word.py`, `test_math_page_split.py`,
  `test_unsupported_latex.py`, `test_ueb_api.py`(가짜 서버), `tests/integration/test_ueb_local.py` 등 `ueb_local`, `test_ueb_api_live.py`(`ueb_api`, 키 필요).
- **한계:** 실제 ueb-api 호출은 키 대기(0-6). ueb-api 쪽 요청 5건(`보내기/ueb-api_요청_20261222.md`, 예: unbecoming 아랫조각 ⠆, 화학식 `C6H12O6`의 ⠰ 빠짐).

### 2.4 줄 만들기와 긴 낱말 나누기

- **목적:** 점자 글을 그 줄에 쓸 수 있는 칸 수에 맞춰 한 줄씩 잘라 냄. 줄 만들기는 쪽을 모릅니다(쪽 채우기가 칸 수를 줌).
- **입력/출력:** `make_line(text, start_col, width, *, hyphen_break=False, divide=None, full_width=None, cont_address=False, centered=False) -> Line`
  (`Line`: 줄 내용과 남은 글, 나눈 기록 `Split`). `rejoin`은 나눈 줄을 원래 점자로 되돌림(보존 검사용).
- **모듈:** `layout/lines.py`.
- **줄 바꿀 자리 (R01-088·089, 2-1):**
  - 빈칸 뒤, 빗금 `⠸⠌` 뒤(UEB §7.4.1). `hyphen_break`가 켜졌을 때만 하이픈 `⠤` 뒤. 줄표 `⠠⠤`에서는 바꾸지 않음.
  - **컴퓨터 주소**(`//`·`www.`·`@`·역빗금이 든 낱말)가 줄보다 길면 `/ @ \ _ -` 뒤에서 나누고 줄 끝에 줄 이음 `⠐`(GTM 2014 17.2, 12-17 U1).
  - **Nemeth 수식 구간**(`⠸⠩ … ⠸⠱`): 한 줄에 들어가면 통째로 옮기고, 넘치면 여는 지시자 뒤·비교 기호 앞에서만(Nemeth 4.8.2·26.2 a, 12-17 M4·N4·H·F3).
- **긴 낱말 나누기 (`make_divider(translator, candidates, *, sources)`, 2-2):** 점자를 칸 수로 자르지 않고 **원문을 나눠 조각마다 다시 점역**합니다.
  1. 나눌 자리 후보: 음절 사전(`format_ir(hyphenation=…)`, 하이픈 사전 C-7 미정이라 지금은 시험 데이터) + 원고 소프트 하이픈 + 원문 하이픈.
  2. 윗조각 + `⠤`가 칸에 들어가는 가장 뒤 자리를 고름. 문장부호·대문자 붙은 낱말도 찾음(12-17 L2).
  3. 아랫조각에 낱말 첫머리 약자(⠆⠒⠲⠤)가 새로 생기면 그 자리를 버림(L3).
  4. 조각이 단독 낱말 약자(한 칸)와 같은 꼴이 되는 자리는 버림.
  5. **원문 하이픈 자리**는 통째 점자를 그 `⠤` 뒤에서 자름 — 나누기 전 점자 꼴 그대로(UEB §10.13.2, 12-22 F1). 조각이 grade 1 표시 `⠰`만 더한 꼴이면 그것을 씀.
  6. **대문자 낱말·구간**: 윗조각은 낱말 전체의 대문자 표시를 쓰고, 아랫조각에는 새 대문자 표시를 넣지 않으며, 구간 끝 `⠠⠄`는 지킴(UEB §8.4.4·§8.5.3, 12-22 F2).
  7. 그래도 못 나누면 여러 칸 기호(`⠨⠞`, 대문자·숫자 표시)를 가르지 않는 자리에서 강제 분할하고 줄 끝 `⠤`(12-17 L1).
- **근거:** R01-088·089·090, UEB §10.13·§10.13.2·§8.4.4·§8.5.3·§7.4.1, GTM 2014 17.2, Nemeth 4.8·26.2.
- **설정:** `[page] hyphen_break`(기본 꺼짐, R01-089). 꺼져 있어도 줄보다 긴 하이픈 복합어는 하이픈 뒤에서 나눔(12-17 L4).
- **알림:** `FORCED_SPLIT`(강제 분할, 수식 26.2 b~e, 주소 글자 사이, 하이픈 자리를 못 찾음, §10.13.2 단서) — 줄 만들기가 남긴 설명을 쪽 채우기(`placing`)가 알림으로 냄.
- **시험:** `tests/unit/test_lines.py`, `test_long_words.py`, `test_long_word_split.py`, `test_word_division_print.py`, `test_math_address_lines.py`,
  `test_math_lines_centered.py`, `tests/integration/test_hyphen_form_local.py`(UEB §10.13.2 예 16개), `test_caps_divided_local.py`(§8.4.4).
- **한계와 남은 질문:**
  - 하이픈 사전(C-7) 미정 — 사전 종류는 라이선스 확인 뒤 사용자가 고름.
  - §10.13.2 단서(조각이 아래 칸 기호뿐) 해석은 전문가 질문(`expert_questions.md` 3절). 지금은 다시 점역 + `FORCED_SPLIT`.
  - 긴 숫자 나누기(2-3, §6.10)는 Could, 없음. G7(`hyphen_break` 켜면 com 약자 `⠤` 뒤에서 바꿈)은 Could로 남음.

### 2.5 쪽 번호 문자열

- **목적:** 원본 쪽 번호와 점자 쪽 번호를 점자로.
- **모듈:** `layout/numbers.py`.

| 함수 | 하는 일 | 근거 |
|---|---|---|
| `print_label(first, last=None, cont=0)` | 원본 쪽 번호. 결합(25-29)·마주 보는 쪽(44-45), 이어지는 점자 쪽은 앞에 a, b … z, aa … (grade 1 표시 없이) | R01-111~119 |
| `cont_letters(cont)` | 이어지는 쪽 글자 | R01-112 |
| `omitted_hyphen`, `word_letter` | 문자·숫자 조합: 인쇄 하이픈은 빼고, 번호 앞 낱말은 대문자 한 글자(Reference 1 → R1) | R01-124·125 |
| `braille_label(n, prefix="")` | 점자 쪽 번호. 본문 1부터. `t`·`p` 접두는 넣어 두되 1차에서 쓰지 않음 | R01-136~143 |
| `number(n)` | 숫자 하나(권 번호 등) | – |

- **알림:** `PAGE_LABEL_CHANGED`(R01-124·125로 표기를 바꿈 — 전사자 주에 적을 것, 12-21 사용자 결정). 로마·아라비아 결합(`xii`–`1`)은 IR에서 막음(G6).
- **시험:** `tests/unit/test_numbers.py`, `test_page_labels.py`, 골든 Example 1-12·1-13.
- **한계:** Example 1-13 r5 해석은 Q1.

### 2.6 쪽 채우기

- **목적:** 블록을 25줄 쪽에 차례로 놓음. 줄마다 쓸 칸 수를 정해 줄 만들기를 부르고, 빈 줄·쪽 바뀜 표시·각주·권 끝 문구를 넣습니다.
- **입력/출력:** `build_blocks(doc, tr, cfg, alerts) -> list[Item]`(블록 · 원본 쪽 표시 · 빈 줄) → `fill(items, cfg, title, running_head, alerts, divide, end_statement_braille) -> FillResult`(쪽, 줄마다 기록 `Placement`, 줄 종류 태그).
- **모듈:** `layout/paginator/` 패키지(한 단위). 순서는 2차 기획서 4.5.

| 파일 | 맡은 규칙 | 근거 |
|---|---|---|
| `items.py` | IR + 점역 → 블록 목록. 표·그림·중첩 목록 알림, 쪽 번호 표기 바꿈 | R01-005·012, R08, R01-124·125 |
| `state.py` | 쪽 열기, 번호 정하기, 줄마다 쓸 칸 수(1줄·25줄의 번호 자리), 줄 하나 놓기 | R01-092~094·143 |
| `placing.py` | 가운데 줄과 보통 블록 줄(시작 칸-이월 칸), `FORCED_SPLIT` 알림 | R01-067·071·088, R04-022·023 |
| `balance.py` | 긴 가운데 제목을 고른 길이의 줄로 | R04-023, Example 4-8 |
| `blanks.py` | 블록 사이 빈 줄(설정 우선순위), 쪽 끝 빈 줄 이월, 새 목록, 빈 줄 문맥 전환 | R01-158, R08-011, R01-084 |
| `body.py` | 제목 붙들기 — 제목 뒤 같은 쪽에 본문 한 줄 이상 | R04-016·017·052 |
| `page_breaks.py` | 쪽 바뀜 표시와 앞뒤 빈 줄, 번호 없는 쪽, 본문 없는 원본 쪽 합치기 | R01-095~110·117·119, RC-082~088 |
| `footnotes.py` | 원본 쪽 끝 7칸 구분선 뒤 각주, 둘째 단락 5-3, 열린 수식 사이 각주 | R16-012~015·021·029, RC-081 |
| `ending.py` | 권 끝 문구 세 갈래(23줄 전 / 24줄 / 25줄) | R01-042~049 |
| `symbols.py` | 엔진이 만드는 점자: 쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구 | R01-042~049·095, R16-013, §1.5 |
| `records.py` · `filler.py` | 출력 묶음과 입구(`fill`) | – |

- **블록 서식 (설정 `[blocks.*]`):**

| 블록 | 시작-이월 | 앞 빈 줄 | 뒤 빈 줄 |
|---|---|---|---|
| 들여쓴 단락 | 3-1 | 없음 | 없음 |
| 블록 단락 | 1-1 | 있음 | 없음 |
| 단순 목록 | 1-3 | 목록 앞 | 목록 뒤 |
| 각주 | 1-3, 둘째 단락부터 5-3 | – | – |
| 가운데 제목 / cell-5 / cell-7 | 가운데 / 5-5 / 7-7 | 있음 | 있음 / 없음 / 없음 |
| 서명 줄 · 문맥 전환 · 종결선 · 권 끝 문구 | 가운데 | 표 참고 | 표 참고 |

- **빈 줄 정하는 순서:** ① `[blank_lines] none` 조합(10쌍)은 두지 않음 ② 그 밖에는 하나라도 요구하면 하나 ③ running head 바로 뒤는 없음
  ④ 쪽 첫머리 빈 줄은 쪽 끝 빈 줄 이월(R01-158)일 때만.
- **쪽 바뀜 표시:** 왼쪽부터 `⠤`를 잇고 오른쪽 끝에 새 원본 쪽 번호. 표시 줄 + 본문 한 줄이 들어갈 자리가 없으면 다음 점자 쪽에서 시작.
  앞뒤 빈 줄이 둘 다 필요하면 뒤에만 하나. 번호 없는 원본 쪽은 줄 전체 `⠤`.
- **설정:** `[page]` 전부, `[blocks.*]`, `[blank_lines]`, `[headings] levels`, `[volume] end_statement`·`number`.
- **알림:** `TABLE_SKIPPED`, `TABLE_REFORMATTED`, `IMAGE_SKIPPED`, `NESTED_LIST`, `BLOCK_TO_INDENTED`, `PAGE_COUNT_MISMATCH`, `PAGE_LABEL_CHANGED`, `FOOTNOTE_PLACED`(각주를 놓은 곳 모두), `FORCED_SPLIT`.
- **시험:** `tests/unit/test_paginator.py`, `test_pages.py`, `test_blocks.py`, `test_review_fixes.py`(G1~G8), `test_switch_for_notes.py`(R16-029),
  `test_rule_coverage.py`·`test_rule_coverage_a.py`, `test_revisions_2024.py`, 골든 25개(`tests/test_golden.py`), `tests/test_skeleton.py`(1-8 흐름).
- **한계와 남은 질문:**
  - 점자 쪽 첫머리의 본문 없는 원본 쪽 + 번호 없는 쪽이면 앞 번호가 알림 없이 사라짐 — Q9 답 대기, 재현 시험 xfail strict(전수 검사 B).
  - 줄보다 긴 낱말의 아랫조각이 25·1줄에만 안 들어갈 때 두 줄을 비움 — Q10.
  - 쪽보다 긴 제목은 R04-016을 지킬 수 없음 — H1(엔진 그대로, lint가 알림).
  - 이어진 제목 뒤 따로 선 가운데 제목 앞 빈 줄 — Q6(골든 Example 4-2는 xfail, 견본 Sample 4-1은 다시 놓아 보기에서 다름).
  - "End of Volume"과 "The End" 중 무엇을 낼지 — E-3(설정으로 둘 다).
  - 한 목록이 원본 쪽을 넘어 이어질 때 빈 줄 — [확인 필요].

### 2.7 쪽 틀

- **목적:** 채운 쪽에 번호 줄을 얹어 25줄 쪽으로.
- **입력/출력:** `frame.apply(page, cfg, running_head=None, alerts=None) -> list[str]`, `running_head_line(rh, label, cfg)`.
- **모듈:** `layout/frame.py`.
- **동작:** 원본 쪽 번호는 1줄 오른쪽 끝, 점자 쪽 번호는 25줄 오른쪽 끝, 앞에 빈칸 `min_blank_before_number`(3) 이상.
  running head를 켜면 본문 1쪽 빼고 1줄 가운데(본문은 2줄부터).
- **근거:** R01-051·052, R01-070, R01-092~094, R01-136~143.
- **설정:** `[page] running_head`(기본 끔), `min_blank_before_number`.
- **알림:** `RUNNING_HEAD_TOO_LONG`(한 줄을 넘음).
- **시험:** `tests/unit/test_pages.py`, `test_paginator.py`, 골든 Example 1-12·1-13.

### 2.8 검사 — lint와 점자 보존

- **목적:** 엔진이 낸 쪽이 서식 규칙을 지켰는지, 번역기가 준 점자가 한 칸도 바뀌지 않았는지 매번 스스로 검사합니다.
- **모듈:** `check/lint.py`(`check`, `check_headings`, `check_line_ends`), `check/preserve.py`(`check`).
- **lint 항목:** 줄 길이 ≤ 그 줄에 쓸 수 있는 칸 수, 쪽 ≤ 줄 수, 점자가 아닌 글자, 번호 자리, 쪽 바뀜 표시가 줄 끝까지(R01-096), 제목 홀로 남음(R04-016),
  cell-5 제목 바로 뒤 가운데 제목(R04-029)·cell-7 제목 바로 뒤 제목(R04-038)(`check_headings`), 줄 끝 자리(빈칸·빗금·하이픈 뒤·나눈 꼴 `⠤` 밖에서 끊기면 위반, `check_line_ends`, 12-17 L+).
- **보존 검사:** 블록별 점자를 모두 이은 것 = 완성된 쪽에서 서식 요소(쪽 번호, running head, 쪽 바뀜 표시 줄, 각주 구분선, 권 끝 문구, 들여쓰기 빈칸, 줄바꿈)를 걷어 내고
  나눈 꼴을 `rejoin`으로 되돌려 이은 것. 각주는 각주끼리. 한 칸이라도 다르면 `preserve_problems`.
- **근거:** 3차 계획서 6.3, 2차 기획서 5.4.
- **출력:** `Result.lint`(위반 문장 목록), `Result.preserve_problems`, `Result.preserve_ok`.
- **시험:** `tests/unit/test_checks.py`, 모든 골든·원고 시험에서 `lint == []`·`preserve_ok`를 단언.

### 2.9 검증용 기록과 걷어내기 (동결, O1~O5)

> 12-22 사용자 결정: 수식·왕복 검증·골든 비교 갈래·대시보드·`HEADING_AS_PARA`는 **새 기능 없이 그대로** 두고, 기존 시험이 깨질 때만 고칩니다.

| 모듈 | 하는 일 | 쓰는 곳 |
|---|---|---|
| `check/trace.py` | 결과 칸 → 블록 점자 위치 → 원문 낱말·문장 대응, 엔진 요소 구별 | `format_ir(trace=True)` → 확인 대시보드 |
| `check/unformat.py` | 25줄 쪽에서 설정만 읽어 서식을 걷어 내고 블록·원본 쪽 경계를 되찾음(엔진과 독립) | 왕복 검증, 다시 놓아 보기 |
| `check/roundtrip.py` | 걷어낸 결과와 원래 IR·점자를 비교(① 점자 ② 구조 ③ 글) | `scripts/roundtrip.py` |

- 엔진의 서식 동작은 이 모듈들을 쓰지 않습니다(`format_ir`는 `trace=True`일 때만 `trace`를 부름).
- **시험:** `tests/unit/test_trace.py`, `test_unformat.py`, `test_roundtrip.py`, `test_dashboard_data.py`, `test_dashboard_app.py`.
- `HEADING_AS_PARA`는 알림 코드로만 정의되어 있고 지금 내는 곳이 없습니다(동결).

### 2.10 설정

- **모듈:** `common/config.py` — `load(path=None, overrides=None) -> Config`, `Config.block(kind) -> BlockFormat`. 파일은 `config/standard.toml`(`tomllib`).
- **원칙:** 규칙 값(칸 수, 줄 수, 시작-이월 칸, 빈 줄)은 코드에 박지 않음. 키마다 규칙 번호 주석.
- **덮어쓰기:** `format_ir(..., overrides={"page": {"cells_per_line": 32}})`. 모르는 키·모양이 다른 값은 비슷한 키를 함께 알려 주는 `ConfigError`.
- **검증:** 칸·줄 수 하한, 블록 시작 칸이 줄 안에 들어가는지, `math_mode`·`volume.end_statement` 값, `min_blank_before_number ≥ 0` — 어기면 `ConfigError`.
  `format_ir`가 설정을 읽을 때 나면 **예외로 그대로** 나감(잘못된 설정은 호출하는 쪽 잘못, `test_api_errors.py`).
- **시험:** `tests/unit/test_config.py`.

### 2.11 BRF 출력

- **모듈:** `common/brf.py` — `to_brf(uni)`, `to_unicode(brf)`, NABASCII 표 하나.
- **동작:** 엔진 끝(`api.to_brf_text`)에서 한 번만 바꿈. 줄 끝 CRLF, 쪽 끝 폼 피드(FF). 6점 밖 글자는 그 전에 번역기 점검에서 `TranslatorError`로 막힘(V3).
- **시험:** `tests/unit/test_brf.py`.

### 2.12 알림

- **모듈:** `common/alerts.py` — `Alert(code, where, rules, message)`, `Alerts`. 정해진 코드 밖이면 만들 때 `ValueError`.

| 무리 | 코드 | 내는 곳 |
|---|---|---|
| findings (규칙대로 했지만 확인할 곳) | `FORCED_SPLIT` | paginator/placing (줄 만들기 설명) |
| | `CUT_UNSURE`, `PARA_ONLY_MAPPING`, `PAGE_SPLIT_WORD` | translate/ueb |
| | `NESTED_LIST`, `IMAGE_SKIPPED`, `PAGE_LABEL_CHANGED` | paginator/items |
| | `TABLE_REFORMATTED` | paginator/tables |
| | `FOOTNOTE_PLACED` | paginator/footnotes |
| | `HEADING_AS_PARA` | (내는 곳 없음, 동결) |
| asks (사람이 정할 질문) | `TABLE_SKIPPED`, `BLOCK_TO_INDENTED` | paginator/items |
| | `PAGE_COUNT_MISMATCH` | reader/pdfpages, paginator/items |
| | `RUNNING_HEAD_TOO_LONG` | layout/frame |
| | `MATH_UNREAD` | reader/document, translate/ueb |
| engine_errors | IR 오류, 설정 오류, 번역기 오류, 빈 본문 | api |

- 2차 기획서 2.3의 12종 + `MATH_UNREAD`(12-17 사용자 결정) + `PAGE_LABEL_CHANGED`(12-21 사용자 결정). 새 코드는 사용자에게 묻고 `decisions.md`에.
- **시험:** `tests/unit/test_alerts.py`, `test_api_errors.py`.

### 2.13 공개 API

```python
from en_braille_formats import api
ir_data = api.parse_file("원고.docx", pdf="인쇄.pdf")      # 원고 읽기 알림은 ir_data["alerts"]
result = api.format_ir(ir_data, translator)          # translator: 2.3의 세 구현 중 하나
result.brf, result.findings, result.asks, result.engine_errors, result.lint, result.preserve_ok
```

- `format_ir(data, translator, cfg=None, *, overrides=None, sentence_mapping=False, divide=None, end_statement=True, hyphenation=None, trace=False) -> Result`
- **`Result` 필드:** `brf`, `pages`(유니코드 줄), `findings`, `asks`, `engine_errors`, `version`, `lint`, `preserve_problems`, `translator_version`, `trace`; 속성 `preserve_ok`.
- **순서:** 설정 읽기(`load`) → 번역기 감싸기 → `ir.validate` → 빈 본문 확인 → 리더 알림 받기 → `translator.version()` → `translate_blocks` → `build_blocks` → 놓을 블록 없음 확인 → `make_divider` → `fill` → `frame.apply` → `preserve.check` → `lint` → (`trace`) → `to_brf_text`.
- **오류 (G8):**
  - **예외로 나감:** 잘못된 IR(`IRError`), 잘못된 설정(`ConfigError`) — 호출하는 쪽이 고칠 것.
  - **`engine_errors`에 담김:** 본문이 비었거나 그림·표뿐, 번역기 실패(`TranslationMissing`·`TranslatorError`), 쪽 채우기·쪽 틀에서 놓을 수 없음(`ValueError` — 너무 긴 원본 쪽 번호 P3, 번호 앞 빈칸 부족 등).
- **시험:** `tests/unit/test_api.py`, `test_api_errors.py`, `tests/test_boundary.py`(층 경계).

---

## 3. 시험 체계

| 종류 | 위치 | 번역기 | 실행 |
|---|---|---|---|
| 단위 | `tests/unit/` | 없음·사전·가짜 | 기본 `uv run pytest` |
| 골든 | `tests/golden/*.toml`(정답 25개) + `tests/test_golden.py` | 사전 | 기본 |
| 층 경계 | `tests/test_boundary.py` | – | 기본 |
| 흐름·책 | `tests/test_skeleton.py`, `tests/test_book.py` | 사전 | 기본 |
| 로컬 엔진 연결 | `tests/integration/*_local.py` 등 | `LocalUebTranslator` | `uv run --group ueb-local pytest -m ueb_local` |
| 실제 ueb-api | `tests/integration/test_ueb_api_live.py` | `UebApiTranslator` | `-m ueb_api`(키 필요) |

- 시험마다 `@pytest.mark.rule("R01-079")`로 근거 규칙 표시 → 「시험으로 확인된 규칙 수 / 221」 집계(`tests/conftest.py`).
- 골든 `verified = true`는 작성자가 원본 PDF와 대조한 것(25/25, 12-21). 정답을 엔진 결과에 맞춰 고치지 않습니다.
- 알려진 차이는 xfail: 골든 Q2(Example 1-4)·Q6(Example 4-2)은 정답 파일의 `skip`으로 xfail(strict 아님), 전수 검사 B(Q9)와 `ueb_local`의 unbecoming(ueb-api 요청)은 xfail strict.
- 커밋 전 훅 `scripts/pre-commit`(`uv run pytest -q`). 숫자는 README 「6. 시험」.

## 4. 개발 도구 (`scripts/`, 엔진 밖)

| 스크립트 | 하는 일 |
|---|---|
| `stats.py [--write]` | 시험·규칙·골든 숫자 → README 표 |
| `rule_coverage.py` | 시험 없는 활용 규칙과 A·B·C 표 대조 |
| `golden_passing.py`, `golden_sheet.py`, `golden_brf.py` | 골든 통과 목록, 대조 시트, 공식 BRF 대조 |
| `fuzz_layout.py`, `fuzz_math.py` | 무작위 원고로 lint·보존·불변식 검사 |
| `roundtrip.py`, `louis_back.py` | 왕복(역변환) 검증, liblouis 두 번째 역번역기 |
| `relayout.py` + `relayout_catalog.toml` | 공식 BRF 예시를 걷어내 다시 놓아 비교 |
| `make_manuscript.py`·`.ps1`, `render_manuscript.py` | 시험 원고 DOCX·PDF 만들기 |
| `dashboard_data.py` (+ `dashboard/`, Vite) | 확인 대시보드 데이터와 화면 |
| `metrics_chart.py` | 성능 지표 그래프 |

결과물은 `out/`(커밋하지 않음). 검증 도구는 동결(2.9).

## 5. 범위 밖과 남은 질문

- **1차 Won't:** 표(단순 표는 12-24부터 놓음, 2차 범위 규칙으로 셈), 중첩 목록, 표제지, 서체, 분권, 양면, 그림 설명, 웹페이지 리더 — 알림만.
- **2차 범위 후보:** 범위 밖 16개 장(05~07·09~15·17~22)의 규칙 판단은 끝났고(12-21), 엔진 범위에 넣을지는 비워 둠.
- **남은 질문 (엔진 기본값으로 진행):** E-1~E-3, Q1~Q10, H1·H2, §10.13.2 단서 — 모두 `docs/expert_questions.md`.
- **외부 대기:** `extract` 태그(0-4·0-5), ueb-api 키(0-6·4-3 실제 호출), ueb-api 쪽 요청 5건.

## 표 (12-24 `/expand-scope 표` 1단계, 11장 — 2차 범위 규칙으로 따로 셈)

| 항목 | 동작 | 근거 |
|---|---|---|
| 범위 | 병합 칸·표 속 표·그림이 없는 2행·2열 이상 표. 그 밖은 `TABLE_SKIPPED` | 사용자 결정 12-24 |
| 입력 | IR `table.rows`(칸 글, 칸 안 단락은 `\n`), `header_rows`(None = 표시 없음 → 첫 행을 열 제목으로 보고 `TABLE_REFORMATTED`) | 사용자 결정 ④ |
| 점역 | 칸 안 단락 하나가 점역 단위 하나. 전사자 주 문장·목록형 열 제목(「제목:」)은 쪽 채우기 전에 따로 점역 | engine.md 블록 단위 |
| 칸 표 | 첫 열 1칸, 열 사이 2칸, 열 너비 = 가장 넓은 항목, 열 제목 아래 구분선 `⠐⠒…`(제목 없는 열은 없음), 열 제목은 아래로 맞춤·2줄 안, 칸 글 이월 +2칸·2줄 안, 모든 칸은 행 제목이 끝나는 줄에서 | R11-004~007·037~043·057·067·068·070 |
| 줄 너비 맞추기 | 넓은 열부터 한 칸씩 좁힘(같으면 오른쪽 열), 낱말을 나누거나 3줄이 되면 그 열은 더 좁히지 않음. 그래도 넘으면 목록형. 칸 안 단락이 여럿이면 목록형, 열 제목이 여러 행이면 `TABLE_SKIPPED` | Claude 제안 → 12-24 사용자 결정: 유지 |
| 빈 칸 | 열 너비 전체 안내점 + 표 앞 전사자 주(설정 문장, 7-5) | R11-082·083, 사용자 결정 ③ |
| 목록형 | 표 앞 전사자 주(7-5)와 빈 줄, 행마다 앞 빈 줄, 「첫 열 제목: 행 제목」 5-5, 항목 하나인 열 「제목: 항목」 1-3, 여럿이면 제목 1-5·항목 3-5, 빈 항목 `⠐⠐⠐`, `TABLE_REFORMATTED` | R11-176~190 |
| 쪽 | 표 앞뒤 빈 줄(상자 선 없음), 한 쪽에 들어가면 쪽을 넘겨 한 쪽에, 행은 쪽 사이에서 나누지 않고 이어지는 쪽에 열 제목·구분선 반복(running head 뒤 빈 줄), 목록형 한 행은 한 쪽에 | R11-009·011·018·019·049·050·061·188 |
| 보류 | 안내점(빈 칸 말고), 표 제목·캡션·출처, 숫자 정렬, 줄임·열쇠, 다른 대체 서식(줄 표·쌓은 열 등), 열 제목이 여러 행인 표(`TABLE_SKIPPED`) | 계획 보고 12-24 |
| 점자 보존 | 표는 칸·줄 조각(`TableBlock.pieces`)과 줄 안 칸 위치(`Placement.col`)로 비교 | 계획서 6.3 |

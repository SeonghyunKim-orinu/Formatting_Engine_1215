# 결정 기록

결정이 바뀌거나 질문에 답이 오면 날짜와 근거를 함께 적습니다 (1차 피드백 G).

| 날짜 | 항목 | 결정 | 근거 |
|---|---|---|---|
| 2026-12-14 | 규정 범위 | BANA Braille Formats Section 1·4 고정 (부록 B·C, 08장 단순 목록·16장 각주 일부) | 산문 조판 목표, 1차 피드백 A-1 |
| 2026-12-14 | 시험 원고 | 4단계 전에 기존 txt로 DOCX·HWPX와 인쇄 PDF 제작 | – |
| 2026-12-14 | 일정 | 마감 없음, 단계가 끝날 때마다 공유 | – |
| 2026-12-15 | 개발 방식 | 로컬에서 먼저 완성·확인 후 저장소로 이식. 버전 태그는 이식 때 결정 | – |
| 2026-12-15 | 기술 스택 | Python 3.14(uv), pytest, 설정 TOML, 지원 하한 3.11 | PC 기존 설정, 한글 엔진 |
| 2026-12-15 | ueb-api | 운영 :8151 기본, 실행마다 /version 기록 | 노션 API 서버 관리 |
| 2026-12-15 | 검증 | 점자 보존 검사 추가, 역번역 대조는 파이프라인 단계로 | 3차 계획서 6.3 |
| 2026-12-15 | 사내 주소 | `.env.example`에는 ueb-api 주소를 자리표시로만 적고, 실제 주소는 `.env`에만 둠 | 원격(GitHub)에 사내 서버 주소를 올리지 않음 (작업 규칙) |
| 2026-12-15 | `.gitignore` | GitHub Best Practices 07절 항목 + `.env.*`·도구 캐시·`.claude/settings.local.json` 제외 | 노션 GitHub Best Practices, 엔진 규칙 |
| 2026-12-15 | 브랜치 병합 | 할 일마다 `feature/…` 브랜치에서 커밋하고 `develop`에 `--no-ff`로 로컬 병합. 원격 푸시는 사용자가 직접 | 사용자 결정, 계획서 2.2 (PR은 6단계부터) |
| 2026-12-15 | 커밋 전 시험 | `scripts/pre-commit`(`uv run pytest -q`)을 `.git/hooks/`로 복사해 씀 | ROADMAP 0-8 |
| 2026-12-15 | pytest 표시 | `rule(id)`·`ueb_api` 등록, 기본 실행은 `-m 'not ueb_api' --strict-markers` | ROADMAP 「뼈대에서 고칠 점」 6, 사용자 확인 |
| 2026-12-15 | 층 경계 시험 | 패키지의 모든 모듈이 `LAYER`에 등록됐는지 확인하는 시험 추가 | ROADMAP 「뼈대에서 고칠 점」 1, 사용자 확인 |
| 2026-12-15 | 골든 정답 형식 | 예시 하나 = TOML 파일 하나(`tests/golden/`). `kind`는 `numbers`(쪽 번호 문자열)·`layout`(줄 번호 + 줄 내용). 원문 BRF와 유니코드 정답을 함께 두고 형식 시험이 둘의 일치를 확인. 미검수는 `verified = false` → 엔진 비교 시험은 `xfail` | `.claude/rules/testing.md`, 2차 기획서 5.2. 설정과 같은 TOML·`tomllib` |
| 2026-12-15 | Example 1-12·1-13 대조 | PDF 01장 1-16쪽의 점자 글꼴 텍스트 층과 쪽 그림을 통합본 858·871줄과 대조, 차이 없음. 1-13 마지막 줄(`R1-aR6`) 해석은 검수 질문 Q1(`docs/golden_review.md`) | 할 일 1-5a |
| 2026-12-15 | 설정 확정 (1-1) | 블록 서식 표에 문맥 전환·종결선·서명 줄·권 끝 문구를 더하고, 각주 둘째 단락 `next_para_first = 5`, 빈 줄 「없음」 조합 `[blank_lines] none`, 제목 수준 대응표 `[headings]`를 둠 | 2차 기획서 4.3, ROADMAP 「뼈대에서 고칠 점」 2·3 |
| 2026-12-15 | 권 끝 문구 기본값 | `volume.end_statement = "end_of_volume"`, 설정으로 `"the_end"` 선택 가능. **E-3은 정하지 않음 — 기본값으로만 진행** | 2차 기획서 6.3 E-3 |
| 2026-12-15 | IR 필드 (1-2) | C-3 (안)대로 진행: `para.style·cont·join`, `page.n·kind·implied`, `heading.level`, `break.kind·symbol`. 더한 것: `page.last`(결합·마주 보는 쪽의 끝 번호), `image` 노드(C-9), 각주 여러 단락은 `text` 안 줄바꿈. 확인 답이 없어 **(안)으로 진행** | 2차 기획서 2.2·6.2 C-3 |
| 2026-12-15 | `numbers` 약속 (1-3) | `print_label(first, last=None, cont=0)`, `braille_label(n, prefix)`, `cont_letters`, `omitted_hyphen`. 인쇄 하이픈은 빼고 그 자리에서 숫자 표시를 다시 붙임. 결합 번호의 이어지는 쪽에 실제 쪽만 쓸지(R01-116, Sample 1-3 `a#e`)와 전체를 쓸지(R01-121 마주 보는 쪽)는 paginator가 `page.kind`로 정해 넘김 | 3차 계획서 4.2 (안), Example 1-12·1-13 |
| 2026-12-15 | BRF 문자표 | 층 0에 `brf.py`(NABASCII 64자, 출력은 대문자) 추가. 0-5에서 한글 엔진 문자표를 가져오면 바꿀지 정함 | 샘플 BRF가 대문자 |
| 2026-12-15 | 규칙 수 집계 | `tests/conftest.py`가 통과한 시험의 `rule` 표시를 세어 「시험으로 확인된 규칙: N / 219」를 출력. 검수 전 정답(XPASS)으로만 맞은 규칙은 따로 셈 | ROADMAP 주간 공유 |
| 2026-12-15 | 번역기 약속 (1-4) | `Translator.translate(texts) -> list[str]`(입력마다 따로, 유니코드 점자, 빈칸 U+2800). 사전 번역기 `DictTranslator`(없으면 `TranslationMissing`, 단락은 문장 점자를 U+2800으로 이음)와 `UebApiTranslator`가 같은 약속을 따름 | 3차 계획서 4.2 `translate_blocks` (안)을 블록 단위 처리(ueb.translate_blocks)와 번역기 약속으로 나눔 |
| 2026-12-15 | ueb-api 연결부 [확인 필요] | batch 필드 `texts`, 응답 `results[i].output`, 인증 머리글 `Authorization: Bearer <키>`는 **추정**. 0-6에서 실제 호출로 확인 후 고침 | 3차 계획서 3.1 |
| 2026-12-15 | 알림 모듈 | 층 0 `alerts.py`. 2차 기획서 2.3의 12종 밖 코드는 만들 수 없게 막음 | 엔진 규칙 「알림」 |
| 2026-12-15 | 샘플 CSV 위치 | 동화책 정렬 CSV는 저장소에 복사하지 않고 `../data`에서 읽음. 없으면 그 시험만 건너뜀 | 원고를 원격 저장소에 올리지 않음 |
| 2026-12-15 | 줄 만들기 약속 (1-6) | `lines.make_line(text, start_col, width) -> Line(text, rest, joiner, split)`. `width`는 그 줄에 쓸 수 있는 칸 수(1칸부터), 시작 칸 앞 빈칸을 포함. `joiner`·`split`은 점자 보존 검사(3-7)가 되돌릴 때 씀 | 3차 계획서 4.2 (안) 확정 |
| 2026-12-15 | 끝까지 흐름 (1-8) | `api.format_ir(IR, translator)` → ①`ueb.translate_blocks` ②`paginator.build_blocks` ③④`paginator.fill`(줄마다 `make_line`) ⑤`frame.apply` ⑥`preserve.check`·`lint.check` → BRF(NABASCII 대문자, CRLF, 쪽 끝 FF). 쪽 바뀜 표시 뒤 다음 점자 쪽은 새 원본 쪽의 이어지는 쪽(a) | 3차 계획서 4.2, 2차 기획서 4.5 |
| 2026-12-15 | 쪽 첫머리 빈 줄 (1-7 예비) | 쪽 첫머리에는 블록의 「앞 빈 줄」을 두지 않고, 앞 블록의 「뒤 빈 줄」이 24·25줄에 걸릴 때만 다음 쪽 맨 위에 둠 | R01-158, Sample 1-1(목록이 25줄에서 끝난 뒤 1줄 빈 줄), Sample 1-3(1줄에 제목). 1-7에서 정답으로 확인 |
| 2026-12-15 | Section 1 정답 (1-5b) | Example 1-3·1-4·1-5·1-7·1-8·1-9·1-10, Sample 1-1(쪽 첫머리·가운데)·1-3·1-4를 layout 정답으로. PDF 점자 글꼴의 x 좌표로 칸을 되살려 대조(통합본은 들여쓰기·여백이 빠짐). 검수는 1차 완료 뒤 (사용자 결정) | 2차 기획서 5.3 |
| 2026-12-15 | 가운데 정렬 계산 | 앞 빈칸 = (줄 최대 칸 수 − 글 길이) ÷ 2(나머지 버림), 최소 3칸, 쪽 번호 앞 3칸이 모자라면 왼쪽으로. Example 1-3·1-6·1-7, Sample 1-2·1-3·1-5와 일치. Example 1-4만 1칸 다름 → 검수 질문 Q2 | PDF 대조 |
| 2026-12-15 | running head 설정 | `page.running_head`를 켜기/끄기(기본 끔, RB-004)로 바꾸고 글은 IR `meta.running_head`(없으면 `meta.title`)에서 가져옴 | R01-070·074 |
| 2026-12-15 | 이어진 제목 | 가운데 제목 둘이 이어지면 사이에 빈 줄 없음(`blank_lines.none`에 추가) | R04-009, Sample 1-3 |
| 2026-12-15 | 쪽 첫머리 빈 줄 (1-7 확정) | 쪽 첫머리(1줄, running head가 있으면 2줄)에는 뒤 블록의 「앞 빈 줄」을 두지 않음. 앞 블록의 「뒤 빈 줄」이 24·25줄에 걸리면 다음 쪽 맨 위에 둠(23줄에서 끝나면 24줄에). 근거 예시: Sample 1-1 쪽 첫머리(목록이 25줄에서 끝남 → 다음 쪽 1줄 빈 줄, 2줄부터 본문), Sample 1-3(1줄에 가운데 제목, 앞 빈 줄 없음), R04-006 | R01-158, UPDATE-2024 #5. 시험 `tests/unit/test_paginator.py` |
| 2026-12-15 | 줄 바꿀 자리 (2-1) | 빈칸, 빗금 `⠸⠌` 뒤(하이픈 없이), `hyphen_break`를 켰을 때만 하이픈 `⠤` 뒤(줄표 `⠠⠤`·`⠤⠤` 제외). 가장 뒤 자리를 고름. 사전 번역기에서는 하이픈 복합어 점자를 그대로 나눔 — ueb-api에서는 `divide_at_hyphen` 결과로 바꿀 자리(4-3) | R01-088·089, UEB §7.4.1, 피드백 B-5 |
| 2026-12-15 | 긴 낱말 (2-2) | `lines.make_divider(translator, candidates)`: 원문 낱말 → 음절 후보(시험 데이터), 뒤에서 앞으로 원문을 나눠 조각마다 재점역, 윗조각 끝 `⠤`, 조각이 한 칸 낱말 축약이 되면 그 자리를 버림, 모두 실패하면 강제 분할(`FORCED_SPLIT`). `format_ir(hyphenation=…)`로 넘김. 하이픈 사전 종류(C-7)는 **미정 — 라이선스 확인 후 사용자 결정** | 2차 기획서 4.2, ROADMAP 2-2 |
| 2026-12-15 | 2-3 긴 숫자 | Could 등급이고 `_vendor`(0-5, 태그 대기)가 필요해 건너뜀 | ROADMAP 등급표 |
| 2026-12-15 | 4-4 시험 원고 대체 | 시험 원고(DOCX·HWPX+PDF)와 `parse_file`(0-4 대기)이 없어, 동화책 정렬 CSV(실제 ueb 점역)로 IR을 만들어 한 권 끝까지 시험(`tests/test_book.py`). 쪽 지도 `tests/data/book_pages.toml`에는 쪽 → 문장 번호만 담고 글은 담지 않음. 인쇄면에 쪽 번호가 없어 **indd 쪽 번호(PDF 쪽 − 1)를 시험용 원본 쪽 번호로** 씀 — 엔진 동작이 아니라 시험 데이터의 대체. indd 23·25쪽은 글이 윤곽선이라 위치를 확인 못 해 앞 쪽에 붙임. 이 책에는 원본 쪽 사이에서 나뉜 문장이 없음(ROADMAP의 「7→8쪽 문장 중간 쪽 바뀜」은 PDF에서 확인되지 않음) | 3차 계획서 4-4, ROADMAP 4단계 |
| 2026-12-15 | ueb-api 연결 시험 | 기본 실행은 이 컴퓨터 안의 가짜 서버로 요청 모양만 확인(`tests/unit/test_ueb_api.py`). 실제 서버 시험은 `tests/integration/`(`-m ueb_api`), `.env`에 주소가 없으면 건너뜀. batch 경로·`texts` 필드·`Authorization: Bearer`는 **0-6 확인 전 가정** | 3차 계획서 4-3·4-5 |
| 2026-12-15 | 가운데 제목 균형 (5-2) | 한 줄보다 긴 가운데 제목은 줄 만들기와 같은 줄 수 안에서 가장 긴 줄이 가장 짧도록 빈칸 자리를 고름(같으면 앞줄이 긴 쪽). 「논리적인 자리」는 판단하지 않음 — 검수 질문 Q8. 서명 줄·권 끝 문구에는 쓰지 않음 | R04-023, Example 4-8 |
| 2026-12-15 | running head 뒤 빈 줄 (1-7 보충) | 1-7의 「쪽 첫머리에는 앞 빈 줄을 두지 않음」은 running head가 없을 때만. running head가 있으면 그 뒤에 오는 블록이 앞 빈 줄을 요구할 때 2줄을 비움(제목은 3줄) | R04-007, R01-072 |
| 2026-12-15 | 쪽 번호 줄에만 못 들어가는 낱말 | 1줄·25줄처럼 쪽 번호 자리 때문에 짧은 줄에 낱말이 들어가지 않으면, 한 줄(최대 칸 수)에는 들어가는 낱말은 나누지 않고 그 줄을 비운 채 다음 줄에 놓음. 한 줄보다 긴 낱말만 나눈 꼴·강제 분할(2-2). `make_line(full_width=…)` | R01-088 |
| 2026-12-15 | 제목 검사 (5-3) | `lint.check_headings`: cell-5 뒤 가운데 제목(R04-029), cell-7 뒤 제목(R04-038), 제목 뒤 같은 쪽 본문(R04-016). 위반은 `Result.lint`에 | 3차 계획서 5-3 |
| 2026-12-15 | `HEADING_AS_PARA` (5-4) | 엔진은 처음부터 제목을 가운데·cell-5·cell-7로 배치해 이 알림을 낸 적이 없음. 2차 기획서 2.3의 알림 코드 12종 표는 약속이라 `alerts.py` 목록에는 남겨 둠 | 3차 계획서 5-4 |
| 2026-12-15 | 골든 rules 번호 바로잡음 | Example 1-4는 R01-046(24줄에서 끝나면 25줄)·RC-049, Example 1-5는 R01-047(25줄 같은 줄). 처음에 하나씩 앞 번호로 적었음 | rule/01 노트 |
| 2026-12-15 | ueb-api 약속 확인 (0-6 일부) | 키 없이 서버 코드(`01_공유 자료/ueb_nameth_rbmt`, 태그 v5.10.1-beta, `api/server.py`·`api/auth.py`)로 확인: batch `POST /api/convert/batch` `{"texts", "grade"}` → `results[i].output`·`success`, 키 머리글 `X-API-Key`(Bearer도 받음), batch는 `batch` 스코프 키 필요(인수인계 문서). 연결부를 `X-API-Key`로 바꾸고 실패 항목(`success: false`)을 오류로 처리. **실제 서버 호출·운영 서버 버전은 키를 받은 뒤 확인** | 3차 계획서 0-6·4-3 |
| 2026-12-15 | 로컬 번역기 `LocalUebTranslator` | 같은 엔진 라이브러리 `ueb_braille`을 이 컴퓨터에서 직접 부르는 번역기. 의존성 그룹 `ueb-local`(editable 경로, 기본 설치에서 뺌 — `default-groups = ["dev"]`). 일반 설치는 패키지 데이터(`emoji_labels.json`)가 빠져 import가 실패하므로 editable만 씀. 시험은 `-m ueb_local`로 따로(기본 실행·커밋 훅에서 빠짐). 단위·골든 시험은 계속 사전 번역기. **경로 의존성은 이식(6단계) 때 다시 정함** — 다른 컴퓨터·CI에는 이 경로가 없음 | 첫 과제(01)의 같은 방식, 엔진 규칙 「번역기는 약속 하나로 주입」 |
| 2026-12-15 | 동화책 CSV와 엔진 | 정렬 CSV 119문장이 엔진 v5.10.1-beta 출력과 모두 같음 → CSV 점자는 이 엔진 출력. 사전 없이 엔진으로 한 권을 BRF까지 냄(`tests/integration/test_ueb_local.py`) | 1차 완료 기준 3 (대체) |
| 2026-12-15 | 4-5 나눈 꼴 (엔진 v5.10.1-beta) | meningitis `⠍⠢⠤`/`⠔⠛⠊⠞⠊⠎` UEB 예시와 같음. **unbecoming 아랫조각을 엔진이 `⠆⠉⠕⠍⠬`(be 축약)로 냄, UEB 예시는 `⠃⠑⠉⠕⠍⠬`** — 계획서 4-5대로 ueb-api 쪽 요청 대상. 시험은 xfail(strict)로 표시 | 3차 계획서 4-5, 시험 목록 4단계 |
| 2026-12-15 | 골든 원문 열쇠 바로잡음 | 엔진 대조로 입력 IR의 원문 영어 오기 발견, 점자·기대 줄은 그대로: Example 1-8 「THE OLD WOMAN FOLLOWED THEM」, Sample 1-1 「1 … words that convey」·「2 …」, Sample 1-3 「Unit One」. 이제 골든 사전 31개가 엔진과 모두 같음 | 엔진 대조 |

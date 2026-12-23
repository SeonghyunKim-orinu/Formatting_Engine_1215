# 서식 엔진 연동 설계서 (초안)

> 상태: **초안 — 결정 전.** 이 문서는 설계만 담습니다. 이 저장소 코드, ueb-api 저장소(`orinu-ai/ueb_nameth_rbmt`), 서버, 키는 바꾸지 않았습니다.
> 바꿔야 할 곳은 모두 「제안」으로 적었고, 정할 것은 6절 「열린 질문」에 모았습니다.
>
> 기준: 서식 엔진 `develop` `fdcd51a`(2026-12-22), ueb-api 서버 코드 로컬 사본 태그 `v5.10.1-beta`(`api/server.py`, 읽기만 함).
> ueb-api 배포 절차(dev `:8152` → 태그 → prod `:8151`)와 스코프 운영은 노션 「API 서버 관리」 문서가 기준입니다. 이 초안은 그 문서를 대조하지 않았습니다(열린 질문 Q-12).

읽는 사람: 서식 엔진 작성자, 인계받을 개발자, ueb-api·교정 플랫폼 담당 팀.

## 0. 한눈에

| 질문 | 이 초안의 답 |
|---|---|
| 서식 엔진이 하는 일 | DOCX(+인쇄 PDF) → IR → ueb-api 점역 → 25줄 쪽 → BRF + 알림(`findings`·`asks`·`engine_errors`) |
| 밖에서 부를 최소 표면 | `parse_file`(원고 → IR)과 `format_ir`(IR → `Result`) 두 함수, 번역기 약속 하나, 설정 덮어쓰기 dict |
| 연동 방식 후보 | ⓐ ueb-api에 엔드포인트 추가 · ⓑ 서식 엔진을 따로 서비스로 · ⓒ 교정 플랫폼이 라이브러리로 직접 사용 (2절) |
| 정하지 않은 것 | 어느 방식으로 할지, extract 태그, 스코프 이름, 크기·시간 한도, 원문 위치 형식 등 (6절) |

## 1. 지금의 경계

### 1.1 공개 함수 (`src/en_braille_formats/api.py`)

| 함수 | 입력 | 출력 | 실패 |
|---|---|---|---|
| `parse_file(path, pdf=None, *, html_entities=False)` | DOCX 경로, 인쇄 PDF 경로(선택) | IR dict. 원고를 읽다 생긴 알림은 dict의 `"alerts"` 키에 담음 | extract가 없으면 `ExtractUnavailable`. PDF가 없거나 깨지면 원인을 말하는 `ValueError`(12-17 R2) |
| `format_ir(data, translator, cfg=None, *, overrides=None, end_statement=True, hyphenation=None, trace=False, …)` | IR(dict 또는 `ir.Document`), 번역기, 설정 덮어쓰기 | `Result`(1.2) | 잘못된 IR은 `IRError`, 잘못된 설정은 `ConfigError` — **예외로 나옴**. 그 밖의 실패(번역기 실패, 배치 불가)는 예외 없이 `Result.engine_errors` |

- PDF가 없으면 Word가 마지막 저장 때 남긴 쪽 흔적을 씁니다. 문단 중간의 쪽 바뀜은 찾지 못합니다.
- `format_ir`의 나머지 키워드(`sentence_mapping`, `divide`)는 시험·실험용입니다. 밖에 열 필요는 없습니다.
- IR 모양은 2차 기획서 2.2를 따릅니다. 교정 플랫폼이 원고를 직접 IR로 만들 수 있다면 `parse_file`을 거치지 않아도 됩니다.

### 1.2 결과 `Result`

| 필드 | 뜻 | 밖으로 낼 것인가(제안) |
|---|---|---|
| `brf` | BRF 글(NABASCII 대문자, 줄 끝 CRLF, 쪽 끝 FF) | 냄 |
| `pages` | 쪽마다 유니코드 점자 줄 목록 | 냄(교정 화면용) |
| `findings` | 규칙대로 했지만 사람이 확인할 곳. 9종(`FORCED_SPLIT`, `CUT_UNSURE`, `PARA_ONLY_MAPPING`, `PAGE_SPLIT_WORD`, `HEADING_AS_PARA`, `NESTED_LIST`, `FOOTNOTE_PLACED`, `IMAGE_SKIPPED`, `PAGE_LABEL_CHANGED`) | 냄 |
| `asks` | 사람이 정할 질문. 5종(`TABLE_SKIPPED`, `PAGE_COUNT_MISMATCH`, `BLOCK_TO_INDENTED`, `RUNNING_HEAD_TOO_LONG`, `MATH_UNREAD`) | 냄 |
| `engine_errors` | 결과를 만들지 못한 이유(글 목록). 있으면 `brf`·`pages`가 비어 있음 | 냄 |
| `version` | 서식 엔진 버전(지금 `0.1.0.dev0` 고정, 이식 때 방식 결정) | 냄 |
| `translator_version` | 번역기의 `version()` 응답(ueb-api면 `/version`) | 냄 |
| `lint`, `preserve_problems`(`preserve_ok`) | 엔진 자체 검사: 규칙 위반 목록, 점자 보존 검사 문제 | 냄 — 비어 있지 않으면 엔진 결함 신호(6절 Q-7) |
| `trace` | `trace=True`일 때만: 결과 칸 → 블록 점자 → 원문 낱말 대응 | 교정 화면 위치 계산에만(4절) |

알림 하나는 `Alert(code, where, rules, message)`입니다(`common/alerts.py`). `where`는 지금 사람이 읽는 글입니다.

| `where` 모양 | 뜻 | 예 |
|---|---|---|
| `블록 i` | IR `body`의 i번째 노드(0부터) | `TABLE_SKIPPED`, `MATH_UNREAD`, `FOOTNOTE_PLACED` 등 대부분 |
| `쪽 p 줄 l` | 점자 쪽 p의 l번째 줄(1부터) | `FORCED_SPLIT`, `RUNNING_HEAD_TOO_LONG` |
| `원본 쪽 n` | 인쇄 쪽 번호 n | `PAGE_COUNT_MISMATCH` |
| `문서 전체` | 위치 없음 | `BLOCK_TO_INDENTED` |

### 1.3 번역기 약속 (`translate/translators.py`)

```python
class Translator(Protocol):
    def translate(self, texts: Sequence[str]) -> list[str]: ...   # 입력마다 유니코드 점자
# 고를 수 있는 것: version() → dict, last_unsupported (읽지 못한 LaTeX 명령, MATH_UNREAD에 씀),
#                  translate(texts, math_mode=...) (수식 구간이 든 블록에만)
```

| 구현 | 점역하는 곳 | 쓰는 때 |
|---|---|---|
| `DictTranslator` | 사전(지침 예시·정렬 CSV) | 단위·골든 시험 |
| `LocalUebTranslator` | 같은 프로세스 안의 `ueb_braille` 라이브러리(`UEBConverter.text_to_braille`) | 1차 점역(키 없이), `-m ueb_local` 시험 |
| `UebApiTranslator` | ueb-api HTTP. `POST /api/convert/batch`(`batch` 스코프). `math_mode`가 있으면 `/api/convert`로 한 글씩(`ueb` 스코프) | 이식 후 |

번역기를 부르는 곳은 세 군데입니다.
- 블록 점역: 한 번에 모아서 부릅니다.
- 버전 확인: 한 번 부릅니다.
- 줄보다 긴 낱말 나누기: **조각마다 다시 부릅니다.**

HTTP 번역기라면 긴 낱말 하나에 요청이 여러 번 더 갑니다(2절 비교에 반영).

### 1.4 설정 (`config/standard.toml`, `overrides`)

밖에서 바꿀 만한 키만 적습니다. 블록 서식 표(`[blocks.*]`)와 빈 줄 조합은 규칙 값이라 밖에 열지 않는 것을 제안합니다.

| 키 | 기본 | 근거 |
|---|---|---|
| `page.cells_per_line` / `page.lines_per_page` | 40 / 25 | R01-051·052 |
| `page.running_head` | `false` | R01-070 |
| `page.hyphen_break` | `false` | R01-089 |
| `translate.math_mode` | `nemeth` ((안), 12-17 사용자 결정) | — |
| `volume.end_statement` / `volume.number` | `end_of_volume` / 1 | R01-042~049, 남은 질문 E-3 |

`overrides`는 `{"page": {"cells_per_line": 32}}` 모양입니다. 값이 잘못되면 `ConfigError`가 납니다.
불변식 시험(`tests/test_invariants.py`)이 20·24·32·40칸 × 8·12·25줄 × running head 끔·켬 24가지를 늘 확인하므로, 밖에서 허용할 범위의 후보로 쓸 수 있습니다.

### 1.5 의존성

| 의존 | 지금 | 서버에 올릴 때 걸리는 점 |
|---|---|---|
| `pypdf` | `pyproject.toml` 의존성 | 없음 |
| extract(한글 서식 엔진의 DOCX 읽기) | 로컬 사본을 `EN_BF_EXTRACT_PATH`로 불러 씀 | **태그가 고정되지 않음(0-4 대기, 박은서 님).** 배포 전 해결 필요 |
| `ueb_braille`(+`wordfreq`) | `LocalUebTranslator`만, `UEB_BRAILLE_PATH`로 | ⓐ에서는 서버에 이미 있음 |

### 1.6 밖에서 부를 최소 표면 (제안)

엔진 코드는 바꾸지 않고, 연동하는 쪽이 아래 세 가지를 부르면 됩니다.

1. `ir = parse_file(docx, pdf)` — 원고 → IR. 플랫폼이 IR을 직접 만들면 건너뜁니다.
2. `res = format_ir(ir, translator, overrides=…, trace=True)`
3. `res`를 JSON으로 바꾸기 — **지금은 함수가 없습니다.** 제안: 3절 응답 모양으로 바꾸는 `Result.to_dict()`(또는 `api.result_json`)를 엔진에 더합니다. 연동하는 쪽마다 따로 만들면 모양이 어긋납니다.

## 2. 연동 방식 비교

| 기준 | ⓐ ueb-api에 엔드포인트 추가 | ⓑ 서식 엔진을 따로 서비스로 | ⓒ 교정 플랫폼이 라이브러리로 |
|---|---|---|---|
| 모양 | ueb-api에 `POST /api/format`. 서버 안에서 `parse_file` → `format_ir` | 서식 엔진 전용 HTTP 서버. 점역은 ueb-api를 HTTP로 부름 | 플랫폼 백엔드가 `en_braille_formats`를 import |
| 번역기 호출 | **같은 프로세스 안**(`LocalUebTranslator` 같은 어댑터로 `converter`를 바로 부름). 네트워크 왕복 없음 | HTTP. batch 한 번 + 긴 낱말 조각마다 + 수식 블록 한 글씩 | 플랫폼이 고름: ueb-api HTTP 또는 같은 프로세스의 `ueb_braille` |
| 키·스코프 | ueb-api 키 하나. **새 경로를 스코프 그룹에 넣어야 함** — 서버는 모든 경로가 분류되었는지 스스로 확인(`SCOPE_GROUPS`·`UNSCOPED_PATHS`, `server.py:139`·`155`). 새 그룹(예: `format`)인지, 기존 `ueb`인지 결정 필요 | 서식 서비스 자신의 인증 + ueb-api `batch`·`ueb` 스코프 키(서비스 계정) | ueb-api를 HTTP로 쓰면 `batch`·`ueb` 스코프 키. 라이브러리로 쓰면 키 없음 |
| 배포 절차 | ueb-api의 기존 절차(dev → 태그 → prod)를 그대로 씀. 대신 서식 엔진을 고칠 때마다 ueb-api를 다시 배포 | 새 서비스의 배포·감시·포트를 새로 마련 | 플랫폼 배포에 묶임. 엔진 버전은 플랫폼 의존성으로 고정 |
| 의존성 | ueb-api에 `pypdf`·extract·서식 엔진이 들어감. 지금 서버는 **JSON만 받음**(파일 업로드 경로 없음) → multipart 처리, 크기 한도 새로 | 서식 서비스에만. ueb-api는 그대로 | 플랫폼에 `pypdf`·extract·서식 엔진 |
| 번역기 버전 맞춤 | 서버의 `ueb_braille`과 늘 같음(같은 배포) | ueb-api를 따로 배포하면 어긋날 수 있음 → 응답의 `translator_version`으로 확인 | HTTP면 ⓑ와 같음. 라이브러리면 플랫폼이 고정 |
| 장애 격리 | 서식 처리(문서 읽기·쪽 채우기)가 점역 서버의 자원을 함께 씀 | 따로 | 플랫폼 프로세스 안 |
| 한글 서식 엔진과 합칠 때 | ueb-api는 영어 점역 서버라 한글 엔진과 맞지 않을 수 있음 | 서식 서비스 하나에 영어·한글 엔진을 둘 수 있음 | 플랫폼이 두 라이브러리를 씀 |
| 지금 바로 할 수 있는가 | 아님: extract 태그, 스코프 결정, ueb-api 저장소 변경 | 아님: 서버 자리·키 | 플랫폼 팀의 구조에 달림 |

Claude 의견(결정 아님): 번역기 왕복이 없고 키·배포 절차가 이미 있는 **ⓐ가 1차 연동으로는 가장 짧습니다.** 다만 다음 두 가지 때문에 ⓑ도 남겨 둡니다.
- 서식 엔진을 고칠 때마다 점역 서버를 다시 배포해야 합니다.
- 한글 서식 엔진과 나중에 합치기로 했습니다(12-15 사수 피드백).

플랫폼 팀이 이미 Python 백엔드에서 문서를 다룬다면 ⓒ가 가장 가볍습니다. 고르는 것은 사용자·플랫폼 팀의 몫입니다(Q-1).

## 3. 요청·응답 초안

ⓐ를 기준으로 적었습니다. ⓑ도 같은 모양을 쓸 수 있습니다. ⓒ에서는 아래 JSON이 `to_dict()`의 반환값이 됩니다.

### 3.1 요청

`POST /api/format` — `multipart/form-data`

| 부분 | 필수 | 내용 |
|---|---|---|
| `docx` | 예 | 원고 DOCX |
| `pdf` | 아니오 | 인쇄 PDF. 없으면 Word 쪽 흔적만 씀(쪽 경계 정확도가 떨어짐 — 응답 `notes`에 적음) |
| `options` | 아니오 | JSON. 아래 표 |

| `options` 키 | 기본 | 뜻 |
|---|---|---|
| `page` | `{}` | `cells_per_line`, `lines_per_page`, `running_head`, `hyphen_break` 덮어쓰기(1.4) |
| `translate.math_mode` | `nemeth` | `nemeth` 또는 `ueb_technical` |
| `volume` | `{}` | `end_statement`, `number` |
| `end_statement` | `true` | 권 끝 문구를 넣을지 |
| `html_entities` | `false` | 글의 HTML 엔티티를 풀지(12-17 I2) |
| `include` | `["brf", "pages", "alerts"]` | 응답에 담을 것. `trace`를 넣으면 교정 화면용 위치(4절)를 더함 |

IR을 이미 가진 호출자를 위한 변형(제안): `POST /api/format/ir` — `application/json` `{"ir": {...}, "options": {...}}`.

### 3.2 응답 (200)

```json
{
  "ok": true,
  "engine": {"name": "en_braille_formats", "version": "0.1.0.dev0"},
  "translator": {"...": "/version 응답 그대로"},
  "config": {"cells_per_line": 40, "lines_per_page": 25, "running_head": false},
  "brf": "…CRLF…FF…",
  "pages": [["⠀⠀…", "…"], ["…"]],
  "findings": [{"code": "FOOTNOTE_PLACED", "where": "블록 12", "rules": ["R16-012"], "message": "…",
                "location": {"block": 12, "braille": [{"page": 3, "line": 18, "from": 1, "to": 40}]}}],
  "asks": [],
  "engine_errors": [],
  "checks": {"lint": [], "preserve_ok": true},
  "notes": ["인쇄 PDF 없음: 문단 중간 쪽 바뀜은 찾지 못함"]
}
```

- `ok`는 `engine_errors`가 비었는지입니다. 엔진이 결과를 만들지 못해도 요청 자체가 올바르면 **200 + `ok: false`** 를 제안합니다. 이유는 알림(`asks` 등)을 함께 돌려줘야 하기 때문입니다(Q-6).
- `location`은 4절. `trace`를 넣지 않으면 `block`만 담습니다.
- 지금 `Result`에 없는 것은 `config`(실제 쓴 설정)와 `notes`입니다. `to_dict()`에서 만듭니다(제안).

### 3.3 오류

| 상태 | 언제 | 본문 |
|---|---|---|
| 400 | multipart가 아님, `options` JSON이 깨짐 | `{"ok": false, "error": "…"}` |
| 401 | 키 없음·틀림(ueb-api의 `X-API-Key` 규칙 그대로) | ueb-api 기존 모양 |
| 403 | 키에 서식 스코프가 없음 | ueb-api 기존 모양(`available` 스코프 목록) |
| 413 | 파일이 한도보다 큼(3.4) | `{"ok": false, "error": "…", "limit": …}` |
| 415 | DOCX·PDF가 아님 | 〃 |
| 422 | 원고를 읽을 수 없음(깨진 DOCX·PDF), `IRError`, `ConfigError`(허용하지 않는 설정 값) | `{"ok": false, "error": "…", "kind": "IRError"}` — 엔진 메시지를 그대로 담음 |
| 429 | ueb-api 요청 수 제한(서버 기존 `rate_limit`) | ueb-api 기존 모양 |
| 503 | extract를 찾지 못함(`ExtractUnavailable`) 등 서버 설정 문제 | `{"ok": false, "error": "…"}` |
| 200 + `ok: false` | 번역기 실패·배치 불가 → `engine_errors` | 3.2 모양 |

### 3.4 크기·시간 한도 — 모두 (안)

참고로 잰 값이 있습니다. 4단계 시험 원고(DOCX 26 KB + PDF 125 KB, IR 노드 59개, 점자 9쪽)를 이 컴퓨터에서 처리한 시간입니다(같은 프로세스 번역기, 12-23).
- 읽기 0.30초
- 번역기 준비 0.64초(서버에서는 한 번만)
- 서식 0.31초

| 한도 | (안) | 이유 |
|---|---|---|
| DOCX + PDF 합계 | 20 MB | 인쇄 PDF는 그림이 있으면 큼. 플랫폼 실제 문서로 정함(Q-8) |
| 요청 시간 | 60초 | `UebApiTranslator` 기본 제한과 같음. ⓑ는 HTTP 왕복으로 더 길 수 있음 |
| 점자 쪽 수 | 한도 없음, 응답에 쪽 수 | 분권(1차 Won't)이 없으므로 긴 원고는 한 권으로 나옴 |

## 4. 교정 화면 연결

교정사가 알림을 보고 바로 그 자리로 갈 수 있어야 합니다. 위치는 세 층입니다.

| 층 | 지금 있는 것 | 응답에 넣을 모양(제안) |
|---|---|---|
| 블록 | `where = "블록 i"`(IR `body` 순서, 0부터) | `location.block: i` |
| 점자 쪽·줄·칸 | `where = "쪽 p 줄 l"`(일부 알림). 블록 알림은 `trace`로 계산 가능: `Trace.units[].node`(IR body 번호)와 `cells`(쪽·줄·칸, 1부터) | `location.braille: [{page, line, from, to}]`. 블록이 여러 줄·쪽에 걸치면 여러 개 |
| 원문(DOCX) | **없음.** `parse_file`이 IR 노드와 DOCX 단락의 대응을 남기지 않음 | `location.source: {paragraph: k}` 또는 `{part: "footnote", n: …}` — 리더에 원문 위치 기록을 더해야 함(제안, Q-9) |

- `원본 쪽 n`(`PAGE_COUNT_MISMATCH`)은 블록이 아니라 쪽에 대한 알림입니다. `location.print_page: "n"`으로 두고, 그 쪽이 시작되는 점자 쪽·줄을 함께 줍니다.
- `문서 전체`는 `location: null`.
- 알림 코드마다 화면 문구와 처리 방법(무시·수정·전사자 주)은 교정 플랫폼이 정합니다. 엔진은 `code`·`rules`·`message`만 줍니다.
- `trace` 계산은 결과를 바꾸지 않습니다(읽기 전용, 12-18 결정). 다만 확인 대시보드(O4)와 함께 동결 대상인 `check/trace.py`를 씁니다. 위치 계산을 엔진에 더하는 것은 동결을 풀 일이라 사용자 결정이 필요합니다(Q-10).

## 5. 버전과 시험

### 5.1 버전 표시

- 응답마다 `engine.version`(서식 엔진)과 `translator`(ueb-api `/version`, 또는 같은 프로세스 `ueb_braille.__version__`)를 둘 다 담습니다. 지금 `Result.version`·`translator_version`이 그대로 이 값입니다.
- 서식 엔진 버전은 이식 전까지 `0.1.0.dev0`으로 고정입니다. 이식 때 버전 방식과 태그 형식을 정합니다(Q-11).
- 같은 원고·같은 설정·같은 두 버전이면 같은 BRF가 나옵니다(전역 상태 없음). 캐시 열쇠로 쓸 수 있습니다.

### 5.2 배포 전 확인 목록

지금 숫자는 README 「6. 시험」(`scripts/stats.py`)을 봅니다.

| 확인 | 명령 | 합격 |
|---|---|---|
| 기본 시험(골든·불변식 seed 200 포함) | `uv run pytest` | 실패 0 |
| 로컬 엔진 시험 | `uv run --group ueb-local pytest -m ueb_local` | 실패 0 |
| 불변식 seed 2,000 | `uv run pytest -m slow tests/test_invariants.py` | 실패 0 |
| 무작위 원고 | `uv run python scripts/fuzz_layout.py 1500` | 예외·보존 실패·R04-016 0 |
| 시험 원고 BRF | 배포 전 버전과 비교 | 같음, 다르면 줄과 이유 |
| 실제 ueb-api 연결 | `uv run pytest -m ueb_api`(키 필요) | 실패 0 |

### 5.3 번역기 버전이 바뀔 때

ueb-api(`ueb_braille`)가 새 버전이 되면 서식 결과가 바뀔 수 있습니다. 점자 글자가 바뀌면 줄 길이가 바뀌기 때문입니다.

1. `-m ueb_local`(로컬 엔진 시험: 골든 사전 대조, 동화책 한 권, 4-5 나눈 꼴)을 새 버전으로 돌립니다.
2. 골든 25개는 사전 번역기라 영향이 없습니다. 대신 `scripts/golden_brf.py`(공식 BRF 대조)와 시험 원고 BRF 비교를 다시 봅니다.
3. ueb-api 쪽에 넣은 요청(unbecoming 아랫조각, Đ·đ, batch `unsupported_latex` 등)이 바뀌었는지 확인합니다.
4. 다른 점은 `docs/decisions.md`에 버전과 함께 적습니다.

## 6. 열린 질문

| # | 질문 | 정할 사람 | 이 초안의 기본 |
|---|---|---|---|
| Q-1 | 연동 방식 ⓐ·ⓑ·ⓒ 중 무엇으로 | 사용자·플랫폼 팀·ueb-api 담당 | 없음(2절 의견만) |
| Q-2 | extract 태그 고정(0-4)과 서버 설치 방법 | 박은서 님 | 대기 |
| Q-3 | ⓐ라면 새 경로의 스코프 그룹: 새 `format` 그룹인가, `ueb`에 넣는가 | ueb-api 담당 | 새 그룹(점역과 따로 셀 수 있음) |
| Q-4 | ⓐ라면 ueb-api 저장소에 누가 넣는가, 서식 엔진은 어떻게 의존성으로 거는가(태그 고정 git 의존성 등) | 사용자·ueb-api 담당 | 태그 고정 |
| Q-5 | 밖에 열 설정 범위(칸·줄 수 범위, 블록 서식 표는 닫기) | 사용자 | 1.4의 키만, 불변식 시험의 범위 안 |
| Q-6 | `engine_errors`일 때 HTTP 상태: 200 + `ok: false`인가 422인가 | 플랫폼 팀 | 200 + `ok: false` |
| Q-7 | `lint`·보존 검사가 비어 있지 않은 결과를 그대로 줄지, 막을지 | 사용자 | 주고 `checks`로 표시 |
| Q-8 | 파일 크기·시간 한도 | 플랫폼 팀(실제 문서로) | 3.4 (안) |
| Q-9 | 원문 위치(DOCX 단락 번호 등)를 리더가 남기게 할지, 그 모양 | 교정 플랫폼 팀·사용자 | 단락 번호 |
| Q-10 | 교정 화면 위치를 위해 `trace`(동결 대상 O4와 함께 씀)를 쓰는 것 | 사용자 | 결정 전 |
| Q-11 | 서식 엔진 버전 방식과 태그(6단계 이식) | 사용자 | 이식 때 |
| Q-12 | 노션 「API 서버 관리」의 배포 절차·스코프 운영과 이 초안 대조 | 사용자(문서 제공) | 대조 전 |
| Q-13 | 올린 원고와 결과를 서버에 남길지(보관·삭제 정책) | 플랫폼 팀 | 남기지 않음 |
| Q-14 | `math_mode` 블록이 많을 때 batch가 `math_mode`를 받지 않아 한 글씩 감(ⓑ·ⓒ HTTP) — ueb-api batch에 `math_mode`·`unsupported_latex`를 더할지 | ueb-api 담당 | ueb-api 요청 목록에 있음 |
| Q-15 | 한글 서식 엔진과 합칠 때 같은 엔드포인트를 쓸지(`/api/format?lang=`) | 사용자·박은서 님 | 나중에 |
| Q-16 | 남은 해석 질문(E-1~E-3, Q1~Q10)의 답이 오기 전 결과를 운영에 낼지 | 사용자 | 엔진 기본값으로 내고 알림으로 표시 |

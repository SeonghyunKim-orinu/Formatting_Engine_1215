# 서식 엔진 연동 설계서 (초안)

> 상태: **초안 — 결정 전.** 이 문서는 설계만 담습니다. 이 저장소 코드, ueb-api 저장소(`orinu-ai/ueb_nameth_rbmt`), 서버, 키는 바꾸지 않았습니다.
> 바꿔야 할 곳은 모두 「제안」으로 적었고, 정할 것은 6절 「열린 질문」에 모았습니다.
>
> **12-24 갱신:** 엔진을 `braille_formats` 저장소 `en/`으로 옮기고 공개 API를 ko 와 같은 모양(`parse_file(바이트, 이름)`, `format_ir` → dict)으로 바꿨습니다. 1절은 바뀐 경계로 고쳤고, 2절 이후 설계 비교는 그대로입니다.
>
> **12-29 갱신:** 플랫폼이 한글 엔진(`ko`)을 붙인 방식을 1.0절에 적었습니다 — 별도 HTTP 서비스가 아니라 **백엔드 안 라이브러리로 `format_ir` 하나를 부르고(2절 ⓒ), 입력 IR은 플랫폼이 편집한 블록으로 만듭니다.** 그래서 en 의 기본안을 ⓒ로 바꾸고(2절), ⓒ로 붙일 때 플랫폼·엔진이 할 일을 2.1절에 모았습니다. 3절(HTTP 요청·응답)은 ⓐ·ⓑ를 고를 때만 씁니다. 1.2절 결과 열쇠·알림 코드와 5.1절 버전도 지금 코드에 맞췄습니다.
>
> 기준: 서식 엔진 `feat/en-boxes-rest` `baf5821`(2026-12-29), 플랫폼 쪽은 플랫폼 팀의 시스템 문서(2026-12-21)를 한국어로 옮겨 정리한 조직 문서 「조판 엔진·플랫폼 시스템 아키텍처」(엔진 기준 develop `73d315a`) — **플랫폼 코드와는 대조하지 않았습니다(Q-17).** ueb-api 서버 코드 로컬 사본 태그 `v5.10.1-beta`(`api/server.py`, 읽기만 함).
> ueb-api 배포 절차(dev → 태그 → prod)와 스코프 운영은 노션 「API 서버 관리」 문서가 기준입니다. 이 초안은 그 문서를 대조하지 않았습니다(열린 질문 Q-12).

읽는 사람: 서식 엔진 작성자, 인계받을 개발자, ueb-api·교정 플랫폼 담당 팀.

## 0. 한눈에

| 질문 | 이 초안의 답 |
|---|---|
| 서식 엔진이 하는 일 | DOCX(+인쇄 PDF) → IR → ueb-api 점역 → 25줄 쪽 → BRF + 알림(`findings`·`asks`·`engine_errors`) |
| 밖에서 부를 최소 표면 | `parse_file`(원고 바이트 → IR)과 `format_ir`(IR → dict) 두 함수 — ko_braille_formats 와 같은 계약. 번역기 하나, 설정 덮어쓰기 dict |
| 한글 엔진은 어떻게 붙었나 | 플랫폼 백엔드(FastAPI)가 `ko`를 라이브러리로 설치해 `format_ir` 하나만 부름. 입력 IR은 플랫폼 편집 블록에서 만듦(`parse_file` 안 씀). 영어 문서는 지금 플랫폼 자체 조판으로 감 (1.0절) |
| 연동 방식 후보 | ⓐ ueb-api에 엔드포인트 추가 · ⓑ 서식 엔진을 따로 서비스로 · ⓒ 교정 플랫폼이 라이브러리로 직접 사용 (2절). **기본안 ⓒ — ko 와 같은 자리** |
| ⓒ로 붙일 때 할 일 | 플랫폼: 영어 문서 조건, 편집 블록 → en IR 변환, ueb-api 번역기 만들기, 결과(BRF·알림) 쓰기. 엔진: 바꿀 것 없음 (2.1절) |
| 정하지 않은 것 | 어느 방식으로 할지, 블록 → IR 변환을 누가 맡을지, 영어 문서 조건, 버전 고정, 원문 위치 형식 등 (6절) |

## 1. 지금의 경계

### 1.0 플랫폼이 한글 엔진을 붙인 방식 (12-29, 근거는 머리말 「기준」)

| 항목 | 한글 엔진(`ko`)의 지금 | en 에 주는 뜻 |
|---|---|---|
| 자리 | 플랫폼 백엔드(FastAPI) 안 라이브러리. 별도 서비스가 아님 | en 도 같은 자리에 설치하면 됨(2절 ⓒ) |
| 호출 | 백엔드는 조판 함수 `format_ir` 하나만 부름 | en `format_ir(doc, translator, overrides)`가 같은 이름·반환 열쇠(1.1·1.2) |
| 입력 IR | 플랫폼이 편집한 블록으로 만듦. 엔진의 원고 읽기(`parse_file`)는 쓰지 않음(플랫폼 자체 추출) | 플랫폼이 블록 → en IR 을 만들어야 함. 대응은 2.1절 표. en `parse_file`은 플랫폼에는 필요 없음 |
| 쓰는 조건 | 서버 설정 `PUBLISHING_GUIDELINE_ENABLED`(기본 꺼짐) + 사용자 「출판 지침 따르기」 + 한국어 문서(한글 절반 이상). 그 밖(영어 문서 포함)은 플랫폼 자체 조판 | 영어 문서를 en 으로 보내는 조건을 플랫폼이 더해야 함(Q-18) |
| 엔진이 없을 때 | 내보내기 오류로 멈춤(자체 조판으로 대신하지 않음) | 같은 규칙이면 en 설치가 영어 내보내기의 전제가 됨(Q-18) |
| 점역 | 조판 중 조각마다 한국어 게이트웨이에 `POST /convert`(묶음 없음) | en 은 블록을 모아 ueb-api `POST /api/convert/batch` 한 번 + 긴 낱말 조각(1.3). 같은 프로세스의 `ueb_braille`도 됨 |
| 결과 쓰기 | 점자 쪽은 엔진 것, BRF 는 플랫폼 자체 인코더. 판단 질문은 경고로만 보이고 답을 다시 보내지 않음 | en 은 다시 보내는 판단 질문이 없음(asks 는 사람이 볼 곳). `brf`·`pages` 어느 쪽을 써도 같은 점자 |
| 아직 보내지 않는 정보 | 표지·차례, 분권, 각주, 글상자(평문으로 감), 문서 종류 등 | en 의 각주(`footnote`) · 상자(`box`) · 표(`table.rows`) · 쪽(`page`)은 플랫폼 블록에 있으면 보내야 서식이 맞음(2.1절) |
| 판 | 플랫폼이 쓰는 판 `ko/v0.7.1`, 엔진 최신 `ko/v0.8.0` | en 은 아직 `en/v*` 태그가 없음 — 처음 붙일 때 태그를 만들고 그 판으로 고정(5.1, Q-11) |

### 1.1 공개 함수 (`en_braille_formats/__init__.py`, 구현은 `pipeline.py`)

ko_braille_formats 와 이름·인자·반환 열쇠·실패 규약이 같습니다(`tests/test_public_api.py`).

| 함수 | 입력 | 출력 | 실패 |
|---|---|---|---|
| `parse_file(blob, name, max_unzipped=500MB, *, pdf=None, html_entities=False)` | 원고 바이트와 파일 이름, 인쇄 PDF 바이트(선택, 영어만) | `{"ir": IR dict, "warnings": [...]}`. 원고를 읽다 생긴 알림은 IR의 `"alerts"` 키에 담김 | docx 가 아니면 `UnsupportedFormat`, 깨진 파일·압축 푼 크기 초과는 `ParseError` (둘 다 extract 의 `ParseError` 계열) |
| `format_ir(doc, translator=None, overrides=None)` | IR dict, 번역기(없으면 `default_gateway()` = `.env`의 ueb-api, `callable(text)`도 받음), 설정 덮어쓰기 | dict(1.2). `doc`은 바꾸지 않음 | 잘못된 IR은 `IRError`(`ValueError`), 잘못된 설정은 `ConfigError`, 번역기 장애는 `TranslatorError` |
| `make_brf(doc, translate, out_path=None)` | IR dict, 번역기 | BRF 글(주면 파일로도) | `format_ir`와 같음 |

- PDF가 없으면 Word가 마지막 저장 때 남긴 쪽 흔적을 씁니다. 문단 중간의 쪽 바뀜은 찾지 못합니다.
- 시험·평가용 개발 입구는 `pipeline.read(경로, pdf)`(→ IR)와 `pipeline.run(IR, 번역기, cfg, *, end_statement, hyphenation, trace, …)`(→ `Result`)입니다. 밖에 열지 않습니다.
- IR 모양은 2차 기획서 2.2를 따릅니다. 교정 플랫폼이 원고를 직접 IR로 만들 수 있다면 `parse_file`을 거치지 않아도 됩니다.

### 1.2 결과 (`format_ir` dict = `run`의 `Result` 필드)

`format_ir`는 아래 필드를 JSON 으로 바로 보낼 수 있는 dict 로 돌려줍니다(알림은 `{code, where, rules, message}` dict, `trace`는 `run`에만). 열쇠 중 `ir`·`pages`·`brf`·`asks`·`findings`·`engine_errors`·`version`은 ko 와 같습니다.

| 필드 | 뜻 | 밖으로 낼 것인가(제안) |
|---|---|---|
| `brf` | BRF 글(NABASCII 대문자, 줄 끝 CRLF, 쪽 끝 FF) | 냄 |
| `pages` | 쪽마다 유니코드 점자 줄 목록 | 냄(교정 화면용) |
| `ir` | 받은 IR 그대로(깊은 복사) — ko 와 같은 열쇠. en 은 다시 보낼 답이 없어 엔진 기록을 붙이지 않음 | 플랫폼이 쓸 일 없음 |
| `findings` | 규칙대로 했지만 사람이 확인할 곳. 10종(`FORCED_SPLIT`, `CUT_UNSURE`, `PARA_ONLY_MAPPING`, `PAGE_SPLIT_WORD`, `HEADING_AS_PARA`, `NESTED_LIST`, `FOOTNOTE_PLACED`, `IMAGE_SKIPPED`, `PAGE_LABEL_CHANGED`, `TABLE_REFORMATTED`) | 냄 |
| `asks` | 사람이 정할 질문. 6종(`TABLE_SKIPPED`, `PAGE_COUNT_MISMATCH`, `BLOCK_TO_INDENTED`, `RUNNING_HEAD_TOO_LONG`, `MATH_UNREAD`, `PRIVATE_USE_CHAR`) | 냄 |
| `engine_errors` | 결과를 만들지 못한 이유(글 목록). 있으면 `brf`·`pages`가 비어 있음 | 냄 |
| `version` | 서식 엔진 버전 = git 태그 `en/vX.Y.Z`(setuptools-scm, ko 의 `ko/v*`와 같은 방식) | 냄 |
| `translator_version` | 번역기의 `version()` 응답(ueb-api면 `/version`) | 냄 |
| `lint`, `preserve_problems`(`preserve_ok`) | 엔진 자체 검사: 규칙 위반 목록, 점자 보존 검사 문제 | 냄 — 비어 있지 않으면 엔진 결함 신호(6절 Q-7) |
| `trace` | `trace=True`일 때만: 결과 칸 → 블록 점자 → 원문 낱말 대응 | 교정 화면 위치 계산에만(4절) |
| `transcriber_notes`, `special_symbols` | ueb-api 점역자 주 알림(자리 붙임)과 기호 목록 — 설정 `transcriber_notes.mode`가 `report`·`engine`이고 ueb-api가 그 기능을 갖췄을 때만 (12-29, 지금 ueb-api develop에만) | 기호 목록 쪽은 엔진이 아직 만들지 않으므로 플랫폼이 이 목록으로 보일 수 있음 |

알림 하나는 `Alert(code, where, rules, message)`입니다(`alerts.py`). `where`는 지금 사람이 읽는 글입니다.

| `where` 모양 | 뜻 | 예 |
|---|---|---|
| `블록 i` | IR `body`의 i번째 노드(0부터) | `TABLE_SKIPPED`, `MATH_UNREAD`, `FOOTNOTE_PLACED` 등 대부분 |
| `쪽 p 줄 l` | 점자 쪽 p의 l번째 줄(1부터) | `FORCED_SPLIT`, `RUNNING_HEAD_TOO_LONG` |
| `원본 쪽 n` | 인쇄 쪽 번호 n | `PAGE_COUNT_MISMATCH` |
| `문서 전체` | 위치 없음 | `BLOCK_TO_INDENTED` |
| `표제` · `running head` | IR `meta`의 그 글 | `PRIVATE_USE_CHAR` |

### 1.3 번역기 약속 (`translate.py`)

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
| `UebApiTranslator` (= 공개 이름 `GatewayTranslator`, ko 와 같은 이름) | ueb-api HTTP. `POST /api/convert/batch`(`batch` 스코프). `math_mode`가 있으면 `/api/convert`로 한 글씩(`ueb` 스코프). `default_gateway()`는 `.env`의 `UEB_API_URL`·`UEB_API_KEY` | 플랫폼(ⓒ)·ⓑ |
| `CallableTranslator` | `callable(text)` → 점자 글(또는 `{"braille_text": …}` dict) — ko 의 callable 계약. `format_ir`가 함수를 받으면 자동으로 감쌈 | 플랫폼이 자기 점역 서비스 호출 함수를 그대로 넘길 때 |

번역기를 부르는 곳은 세 군데입니다.
- 블록 점역: 한 번에 모아서 부릅니다.
- 버전 확인: 한 번 부릅니다.
- 줄보다 긴 낱말 나누기: **조각마다 다시 부릅니다.**

HTTP 번역기라면 긴 낱말 하나에 요청이 여러 번 더 갑니다(2절 비교에 반영).

### 1.4 설정 (`en_braille_formats/data/standard.toml`, `overrides`)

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
| `pypdfium2` | `pyproject.toml` 의존성 (extract · ko와 같음) | 없음 |
| extract(한글 서식 엔진의 DOCX 읽기) | 같은 저장소의 `extract/`를 패키지로 설치해 씀(`pip install -e extract -e en`) | 같은 저장소라 따로 태그를 맞출 필요는 줄었음. 서버 설치 방법은 ko 와 함께 정함(Q-2) |
| `ueb_braille`(+`wordfreq`) | `LocalUebTranslator`만, `UEB_BRAILLE_PATH`로 | ⓐ에서는 서버에 이미 있음 |

### 1.6 밖에서 부를 최소 표면 (제안)

엔진 코드는 바꾸지 않고, 연동하는 쪽이 아래 세 가지를 부르면 됩니다.

1. `ir = parse_file(docx_bytes, name, pdf=pdf_bytes)["ir"]` — 원고 → IR. 플랫폼이 IR을 직접 만들면 건너뜁니다.
2. `out = format_ir(ir, translator, overrides=…)` (교정 화면 위치가 필요하면 개발 입구 `pipeline.run(…, trace=True)`)
3. ~~`res`를 JSON으로 바꾸기~~ — **12-24 해결:** 공개 `format_ir`가 dict 를 돌려줍니다. 아래는 그 전의 제안입니다. 제안: 3절 응답 모양으로 바꾸는 `Result.to_dict()`(또는 `api.result_json`)를 엔진에 더합니다. 연동하는 쪽마다 따로 만들면 모양이 어긋납니다.

## 2. 연동 방식 비교

| 기준 | ⓐ ueb-api에 엔드포인트 추가 | ⓑ 서식 엔진을 따로 서비스로 | ⓒ 교정 플랫폼이 라이브러리로 |
|---|---|---|---|
| 모양 | ueb-api에 `POST /api/format`. 서버 안에서 `parse_file` → `format_ir` | 서식 엔진 전용 HTTP 서버. 점역은 ueb-api를 HTTP로 부름 | 플랫폼 백엔드가 `en_braille_formats`를 import |
| 번역기 호출 | **같은 프로세스 안**(`LocalUebTranslator` 같은 어댑터로 `converter`를 바로 부름). 네트워크 왕복 없음 | HTTP. batch 한 번 + 긴 낱말 조각마다 + 수식 블록 한 글씩 | 플랫폼이 고름: ueb-api HTTP 또는 같은 프로세스의 `ueb_braille` |
| 키·스코프 | ueb-api 키 하나. **새 경로를 스코프 그룹에 넣어야 함** — 서버는 모든 경로가 분류되었는지 스스로 확인(`SCOPE_GROUPS`·`UNSCOPED_PATHS`, `server.py:139`·`155`). 새 그룹(예: `format`)인지, 기존 `ueb`인지 결정 필요 | 서식 서비스 자신의 인증 + ueb-api `batch`·`ueb` 스코프 키(서비스 계정) | ueb-api를 HTTP로 쓰면 `batch`·`ueb` 스코프 키. 라이브러리로 쓰면 키 없음 |
| 배포 절차 | ueb-api의 기존 절차(dev → 태그 → prod)를 그대로 씀. 대신 서식 엔진을 고칠 때마다 ueb-api를 다시 배포 | 새 서비스의 배포·감시·포트를 새로 마련 | 플랫폼 배포에 묶임. 엔진 버전은 플랫폼 의존성으로 고정 |
| 의존성 | ueb-api에 `pypdfium2`·extract·서식 엔진이 들어감. 지금 서버는 **JSON만 받음**(파일 업로드 경로 없음) → multipart 처리, 크기 한도 새로 | 서식 서비스에만. ueb-api는 그대로 | 플랫폼에 서식 엔진(+ extract). 플랫폼이 IR 을 직접 만들면 원고 읽기(`pypdfium2`·DOCX)는 쓰지 않지만, 패키지 의존으로는 함께 설치됨 — 이미 ko 때문에 플랫폼에 있음 |
| 번역기 버전 맞춤 | 서버의 `ueb_braille`과 늘 같음(같은 배포) | ueb-api를 따로 배포하면 어긋날 수 있음 → 응답의 `translator_version`으로 확인 | HTTP면 ⓑ와 같음. 라이브러리면 플랫폼이 고정 |
| 장애 격리 | 서식 처리(문서 읽기·쪽 채우기)가 점역 서버의 자원을 함께 씀 | 따로 | 플랫폼 프로세스 안 |
| 한글 서식 엔진과 합칠 때 | ueb-api는 영어 점역 서버라 한글 엔진과 맞지 않을 수 있음 | 서식 서비스 하나에 영어·한글 엔진을 둘 수 있음 | 플랫폼이 두 라이브러리를 씀 |
| 지금 바로 할 수 있는가 | 아님: extract 태그, 스코프 결정, ueb-api 저장소 변경 | 아님: 서버 자리·키 | **가장 가까움**: 한글 엔진이 이미 이 방식으로 붙어 있음(1.0절). 플랫폼 쪽 변경(2.1절)만 남음 |

작성자 의견(결정 아님, 12-29 바꿈): 플랫폼이 한글 엔진을 **ⓒ로 이미 붙였으므로(1.0절) en 도 ⓒ가 가장 짧습니다.** 호출 지점(`format_ir`)·설치 방식(같은 저장소의 `pip install -e extract -e en`)·판 고정 방식이 ko 와 같고, 「한글 서식 엔진과 나중에 합친다」(12-15 피드백)도 같은 백엔드 안에서 언어로 가르면 됩니다.
- 12-24까지의 의견(ⓐ가 가장 짧음)은 플랫폼 구조를 모를 때의 것입니다. ⓐ는 ueb-api 저장소·배포를 바꿔야 하고, 플랫폼이 HTTP로 부를 새 경로도 필요합니다.
- ⓒ의 약점: 번역기를 HTTP(ueb-api)로 쓰면 긴 낱말 조각마다 요청이 더 갑니다(1.3, W30 뒤 400자 서열 하나에 0.42초). 같은 프로세스의 `ueb_braille`을 쓰면 없어지지만, 플랫폼 백엔드에 점역 엔진을 함께 설치해야 합니다(Q-19).

고르는 것은 사용자·플랫폼 팀의 몫입니다(Q-1).

### 2.1 ⓒ로 붙일 때 할 일 (12-29)

**플랫폼 쪽**

1. **영어 문서 조건**: 지금 「한국어 문서일 때만 `ko`」인 분기에 「영어 문서면 `en`」을 더합니다. 기준(언어 판정 방법, 같은 설정·사용자 선택을 쓸지)은 Q-18.
2. **편집 블록 → en IR**: ko 에 넘기던 블록 → IR 변환과 같은 자리에서 en IR(`docs/contract/ir_contract.md`)을 만듭니다. 대응은 아래 표.
3. **번역기**: `GatewayTranslator(url, api_key=…)`(ueb-api) 또는 플랫폼이 이미 쓰는 점역 서비스 호출 함수를 `callable(text)`로 넘깁니다. 번역기 장애는 `TranslatorError`로 멈춥니다(ko 와 같은 실패 규약).
4. **결과 쓰기**: `out["brf"]`(또는 `out["pages"]`)를 내보내기에 씁니다. `asks`·`findings`·`engine_errors`는 경고로 보입니다. `engine_errors`가 있으면 `brf`가 빈 글입니다.
5. **판 고정**: 백엔드 의존성에 en 판을 고정합니다(ko 와 같은 방식, Q-11).

| 플랫폼 블록(예) | en IR 노드 | 비고 |
|---|---|---|
| 제목(단계 있음) | `heading` `{text, level}` | `level`은 문서 안 제목 단계 1·2·3…(넷 이상이면 엔진이 아래 단계부터 cell-7·cell-5·가운데로, R04-004). 플랫폼의 「문서 안 순위로 단계 정하기」와 맞출지 함께 볼 것 |
| 문단 | `para` `{text, style}` | 첫 줄 들여쓰기가 있으면 `indented`(3-1), 없으면 `blocked`(1-1) |
| 목록 | `list` `{items: [{text, level}]}` | 2단계 이상은 1단계로 내고 `NESTED_LIST` |
| 각주 | `footnote` `{mark, text}` | 그 문단 바로 뒤. ko 에는 지금 보내지 않는 정보 |
| 표 | `table` `{rows, header_rows}` | 병합 칸이 있으면 `rows` 없이 → `TABLE_SKIPPED` |
| 글상자·음영 상자 | `box` `{children, title, caption, color, note}` | ko 에는 지금 평문으로 감 — en 은 상자선·딸린 제목·색을 놓음(7장) |
| 장면 전환 | `break` `{kind: "context", symbol}` | |
| 인쇄 쪽 경계 | `page` `{n, kind, last}` | 없으면 원본 쪽 번호와 쪽 바뀜 표시가 나오지 않음 |
| 그림 | `image` | 놓지 않고 `IMAGE_SKIPPED` |
| 수식 | 글 안 `\(…\)` | `translate.math_mode`(기본 `nemeth`) |

**엔진 쪽**: 바꿀 것이 없습니다. `format_ir`가 ko 와 같은 이름·반환 열쇠(`ir`·`pages`·`brf`·`asks`·`findings`·`engine_errors`·`version`)를 이미 냅니다(`tests/test_public_api.py`). 플랫폼이 원하면 블록 → IR 변환 예시(지금 en IR 예시 `docs/contract/ir_example.json`)를 함께 맞춥니다.

## 3. 요청·응답 초안

ⓐ를 기준으로 적었습니다. ⓑ도 같은 모양을 쓸 수 있습니다. **기본안 ⓒ에서는 이 절이 필요 없습니다** — 플랫폼이 `format_ir`의 반환 dict(1.2)를 바로 씁니다(12-29).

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
- 지금 `format_ir` dict 에 없는 것은 `config`(실제 쓴 설정)와 `notes`입니다(제안).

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
- `trace` 계산은 결과를 바꾸지 않습니다(읽기 전용, 12-18 결정). 다만 확인 대시보드(O4)와 함께 동결 대상인 `review/trace.py`를 씁니다. 위치 계산을 엔진에 더하는 것은 동결을 풀 일이라 사용자 결정이 필요합니다(Q-10).

## 5. 버전과 시험

### 5.1 버전 표시

- 응답마다 `engine.version`(서식 엔진)과 `translator`(ueb-api `/version`, 또는 같은 프로세스 `ueb_braille.__version__`)를 둘 다 담습니다. 지금 `Result.version`·`translator_version`이 그대로 이 값입니다.
- 서식 엔진 버전은 git 태그 `en/vX.Y.Z`에서 setuptools-scm 으로 만듭니다(ko 의 `ko/v*`와 같은 방식, `pyproject.toml`). 12-29 현재 `en/v*` 태그가 없어 버전이 대체값(`0.0.0+unknown` 또는 `…dev…`)입니다 — 플랫폼에 처음 붙일 때 첫 태그를 만들고 그 판으로 고정합니다(Q-11).
- 같은 원고·같은 설정·같은 두 버전이면 같은 BRF가 나옵니다(전역 상태 없음). 캐시 열쇠로 쓸 수 있습니다.

### 5.2 배포 전 확인 목록

지금 숫자는 README 「시험」(`eval/stats.py`)을 봅니다.

| 확인 | 명령 | 합격 |
|---|---|---|
| 기본 시험(골든·불변식 seed 200 포함) | `python -m pytest` | 실패 0 |
| 로컬 엔진 시험 | `pip install -e "en[ueb-local]"` 뒤 `python -m pytest -m ueb_local` | 실패 0 |
| 불변식 seed 2,000 | `python -m pytest -m slow tests/test_invariants.py` | 실패 0 |
| 무작위 원고 | `python tools/fuzz_layout.py 1500` | 예외·보존 실패·R04-016 0 |
| 시험 원고 BRF | 배포 전 버전과 비교 | 같음, 다르면 줄과 이유 |
| 실제 ueb-api 연결 | `python -m pytest -m ueb_api`(키 필요) | 실패 0 |

### 5.3 번역기 버전이 바뀔 때

ueb-api(`ueb_braille`)가 새 버전이 되면 서식 결과가 바뀔 수 있습니다. 점자 글자가 바뀌면 줄 길이가 바뀌기 때문입니다.

1. `-m ueb_local`(로컬 엔진 시험: 골든 사전 대조, 동화책 한 권, 4-5 나눈 꼴)을 새 버전으로 돌립니다.
2. 골든 25개는 사전 번역기라 영향이 없습니다. 대신 `eval/golden_brf.py`(공식 BRF 대조)와 시험 원고 BRF 비교를 다시 봅니다.
3. ueb-api 쪽에 넣은 요청(unbecoming 아랫조각, Đ·đ, batch `unsupported_latex` 등)이 바뀌었는지 확인합니다.
4. 다른 점은 `docs/history.md`에 버전과 함께 적습니다.

## 6. 열린 질문

| # | 질문 | 정할 사람 | 이 초안의 기본 |
|---|---|---|---|
| Q-1 | 연동 방식 ⓐ·ⓑ·ⓒ 중 무엇으로 | 사용자·플랫폼 팀·ueb-api 담당 | **ⓒ — ko 와 같은 자리**(12-29, 2절 의견) |
| Q-2 | extract 서버 설치 방법 (12-24 같은 저장소로 이전 — 태그 고정 문제는 줄었음) | extract 담당 | ko 와 같이(플랫폼에 이미 설치됨) |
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
| Q-15 | 한글 서식 엔진과 합칠 때 같은 엔드포인트를 쓸지(`/api/format?lang=`) | 사용자·extract 담당 | 나중에 |
| Q-16 | 남은 해석 질문(E-1~E-3, Q1~Q13, H1·H2 — `expert_questions.md`)의 답이 오기 전 결과를 운영에 낼지 | 사용자 | 엔진 기본값으로 내고 알림으로 표시 |
| Q-17 | 1.0절(플랫폼이 ko 를 붙인 방식)을 플랫폼 코드·담당자와 대조 — 근거가 번역·요약 문서라서 | 사용자·플랫폼 팀 | 대조 전 |
| Q-18 | 영어 문서를 en 으로 보내는 조건(언어 판정, ko 와 같은 서버 설정·사용자 선택을 쓸지, en 이 없을 때 오류로 멈출지 자체 조판으로 갈지) | 플랫폼 팀·사용자 | ko 와 같은 조건 + 영어 문서 |
| Q-19 | 플랫폼 블록 → en IR 변환을 누가 만들지, 번역기를 ueb-api HTTP 로 할지 같은 프로세스의 `ueb_braille`로 할지 | 플랫폼 팀·사용자 | 변환은 플랫폼(ko 와 같은 자리), 번역기는 ueb-api HTTP |

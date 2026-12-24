# en_braille_formats

영어 점자 **서식 엔진**입니다. ueb-api가 점역한 점자를 BANA *Braille Formats 2016* Section 1·4에 따라
한 쪽 25줄, 한 줄 최대 칸 수(기본 40) 안에 배치해 BRF로 냅니다. 점역(글자 → 점자) 자체는 하지 않습니다.

- 설계: `../docs/proposal/2차_제출본/영어 점자 서식 엔진 2차 기획서.md`
- 개발 계획: `../docs/proposal/3차_작업본/영어 점자 서식 엔진 3차 개발 계획서.md`
- 규칙 판단: `../rule/판단_현황.md`

## 무엇을 만들었나 (2026-12-15)

**인쇄용 원고 한 권(DOCX)과 그 인쇄 PDF를 넣으면, BANA 서식에 맞춘 점자 책 파일(BRF)과 사람이 확인할 곳의 목록이 나옵니다.**

```text
원고.docx ─┐
           ├─ parse_file ─▶ IR(블록 + 원본 쪽 경계) ─ format_ir ─▶ BRF + findings · asks · engine_errors
인쇄.pdf ──┘                                       │
                     ① 점역(번역기)  ② 블록 목록  ③ 쪽 채우기 ⇄ ④ 줄 만들기  ⑤ 쪽 틀  ⑥ 검사(lint · 점자 보존)
```

### 1. 원고 읽기 — `parse_file` (할 일 4-1·4-2)

| 하는 일 | 방법 |
|---|---|
| 원고 → 블록 | DOCX를 한글 엔진의 `extract`로 읽어 제목(개요 수준)·단락(들여쓴/블록)·단순 목록·각주·문맥 전환(`* * *`)·종결 등으로 나눔 |
| 범위 밖 내용 | 그림, 병합 칸·표 속 표가 든 표는 배치하지 않고 `IMAGE_SKIPPED`·`TABLE_SKIPPED`로 알림. 단순 표는 칸 표나 목록형으로 놓음(12-24, 11장) |
| 원본 쪽 경계 | 인쇄 PDF(pypdf)의 쪽마다 글을 원고 글과 맞춰, 쪽이 어디서 바뀌는지 찾음. 머리말·꼬리말·쪽 번호는 걸러 냄 |
| 문단 중간 쪽 바뀜 | 단락을 그 자리에서 나눠 이어지는 단락(`cont`)으로 표시 |
| 맞추지 못한 쪽 | 빠진 쪽으로 두어 결합 번호(예: 2-3)가 되게 하고 `PAGE_COUNT_MISMATCH`로 물음 |

PDF 없이 `parse_file(원고)`만 주면 DOCX에 기록된 쪽 수를 씁니다.

### 2. 점자 쪽 만들기 — `format_ir` (할 일 1-1 ~ 3-7, 5-1 ~ 5-4)

| 단계 | 하는 일 | 주요 규칙 |
|---|---|---|
| 점역 | 블록 하나를 점역 단위 하나로 번역기에 보냄. 번역기는 약속 하나(`Translator`)로 바꿔 끼움 | R01-002 |
| 줄 만들기 | 그 줄에 쓸 수 있는 칸 수 안에서 빈칸·빗금 뒤에서만 줄을 바꿈. 긴 낱말은 원문을 나눠 다시 점역 | R01-088·089 |
| 블록 서식 | 단락 3-1·1-1, 단순 목록 1-3, 각주 1-3(둘째 단락 5-3), 가운데 제목·cell-5·cell-7 제목, 문맥 전환, 종결선 | 2차 기획서 4.3 |
| 빈 줄 | 블록 종류 조합에 따라 빈 줄 하나 / 없음 (`config/standard.toml`의 우선순위) | R01-081, R04-009 외 |
| 쪽 채우기 | 25줄을 채우고, 제목이 쪽 끝에 홀로 남지 않게 다음 쪽으로 넘김 | R04-016 |
| 쪽 틀 | 1줄 오른쪽 원본 쪽 번호(a·b 접두, 결합 번호), 25줄 오른쪽 점자 쪽 번호, 쪽 바뀜 표시(`⠤` 줄), 번호 없는 쪽, 서명 줄, running head(기본 끔) | R01-092~126 |
| 각주 | 원본 쪽 끝에 구분선 `⠐⠒⠒⠒⠒⠒⠒`과 함께 둠 (`FOOTNOTE_PLACED`) | R16-012~015 |
| 권 끝 문구 | 끝난 줄 위치에 따라 빈 줄 뒤 / 25줄 / 같은 줄. 자리가 없으면 마지막 줄(과 그 위 제목)을 다음 쪽으로 | R01-042~049 |
| 검사 | `lint`(줄 길이·쪽 줄 수·제목 홀로 남음 등)와 **점자 보존 검사**(엔진이 남긴 줄 기록으로 쪽에서 점자를 되살리면 번역기가 준 점자와 한 칸도 다르지 않은지 — 기록 없이 쪽만 보는 독립 확인은 왕복 검증 ①) | 계획서 6.3 |
| BRF | 출력 직전에만 유니코드 점자 → NABASCII. 줄 끝 CRLF, 쪽 끝 FF | – |

엔진 안에서는 처음부터 끝까지 유니코드 점자를 씁니다. 엔진이 직접 만드는 점자는 쪽 번호·쪽 바뀜 표시·각주 구분선·권 끝 문구·나눈 꼴의 `⠤`뿐입니다.

### 3. 결과에 담기는 것 — `api.Result`

| 항목 | 뜻 |
|---|---|
| `brf`, `pages` | BRF 문자열과 쪽별 줄(유니코드 점자) |
| `findings` | 규칙대로 했지만 사람이 확인할 곳 (예: `FOOTNOTE_PLACED`) |
| `asks` | 사람이 정할 질문 (예: `TABLE_SKIPPED`, `PAGE_COUNT_MISMATCH`) |
| `engine_errors` | 번역기 오류, 놓을 글이 없는 원고 등 |
| `lint`, `preserve_ok` | 서식 검사 결과, 점자 보존 검사 통과 여부 |
| `translator_version` | 쓴 번역기와 버전 |
| `trace` | `format_ir(…, trace=True)`일 때만: 결과 칸 → 블록 점자 → 원문 낱말·문장 추적 기록(`check/trace.py`, 확인 대시보드용). 기본 `None`, 켜도 BRF·쪽·알림은 그대로 |

알림 코드는 2차 기획서 2.3의 12종과 `MATH_UNREAD`(12-17 사용자 결정, 원고 수식을 다 읽지 못함), `PAGE_LABEL_CHANGED`(12-21 사용자 결정, 쪽 번호 표기를 바꿈 — 앞 낱말을 대문자 한 글자로·인쇄 하이픈 뺌, 전사자 주에 적을 것)만 씁니다.

### 4. 번역기 세 가지

모두 `translators` 모듈에 있고, 같은 약속(`Translator.translate(texts)`)을 따릅니다.
번역기가 `last_unsupported`(직전 입력마다 ueb가 읽지 못한 LaTeX 명령)를 알려 주면 엔진이 `MATH_UNREAD`로 묻습니다 — 로컬 엔진은 알려 주고, ueb-api는 batch 응답에 그 필드가 없어 아직 모릅니다.

| 번역기 | 쓰는 곳 |
|---|---|
| `DictTranslator` | 단위·골든 시험. 지침 예시와 동화책 정렬 CSV를 사전으로 씀. 사전에 없으면 오류 |
| `LocalUebTranslator` | 1차 개발용. 이 컴퓨터의 ueb 엔진(`UEB_BRAILLE_PATH`)으로 실제 점역, 키 필요 없음 |
| `UebApiTranslator` | 실제 ueb-api(`UEB_API_URL`·`UEB_API_KEY`). 12-24 dev 서버로 확인, 운영 서버는 이식(6단계) 때 |

### 5. 실제로 돌려 본 결과

시험 원고는 `data/sample`의 CNN 기사로 만들었습니다. 제목·단락·문맥 전환·단순 목록·각주 2개·표·문단 중간 쪽 바뀜이 들어 있고, Letter 5쪽입니다.

- 원고 → IR: 블록 53개, 원본 쪽 경계 4곳(문단 중간 1곳 포함), 각주 쪽이 정답(`tests/data/manuscript_expect.json`)과 같습니다.
- 한 권 → BRF: 점자 10쪽. findings `FOOTNOTE_PLACED`·`TABLE_REFORMATTED`(표에 열 제목 행 표시가 없어 첫 행을 열 제목으로 봄), asks 0, lint 0, 점자 보존 검사 통과. 표는 칸 표로 놓임(12-24).
- 동화책 「보이지 않아도 괜찮아」: 인쇄 PDF로 찾은 쪽 경계가 85문장 모두 쪽 지도와 같습니다. 「Roxy!」 한 문장은 PDF에서 글로 뽑히지 않지만, 앞 쪽 끝에 맞추기(12-23 W40)로 맞는 쪽에 놓입니다.
- 무작위 원고 1,500개(`scripts/fuzz_layout.py`): 예외 0, 점자 보존 실패 0. 이 검사는 예외·lint·보존만 보고 배치가 맞는지는 보지 않습니다(배치는 단위·골든 시험).
- 수식 섞인 무작위 원고 300개(`scripts/fuzz_math.py`, 로컬 ueb): 문제 0 (12-17 8차 고친 뒤).

시험 원고 첫 점자 쪽 앞부분(BRF)입니다. 1줄 오른쪽이 원본 쪽 번호, 2~3줄은 서명 줄의 나머지, 5줄부터는 가운데 제목입니다.

```text
 1 |     ,:AT TO "K Z ,S]BIA 9VE/IGATES   #A|
 2 |        D1DLY BLA/S T DE/ROY$ AN        |
 3 |           EXPLOSIVES FACTORY           |
 4 |                                        |
 5 |          ,:AT TO "K Z ,S]BIA           |
```

### 6. 시험

<!-- stats:start -->
기준: `d0f0e5d+dirty`, 2026-12-24 — `uv run python scripts/stats.py --write`로 갱신(손으로 고치지 않음)

| 시험 | 수 |
|---|---|
| 기본 `uv run pytest` (네트워크 없음) | 통과 1146, xfail 6, 건너뜀 2 |
| 로컬 엔진 `-m ueb_local` | 통과 96, xfail 1 |
| 시험으로 확인된 규칙 | 167 / 221 |
| 2차 범위 규칙(11장 표, 1차 분모 밖) | 36 / 223 |
| 시험 없는 활용 규칙 분류 (`docs/rule_coverage.md`) | A(지금 시험) 0 · B(1차 범위 밖) 36 · C(사람 판단·원칙·번역기 몫) 18 |
| 골든 정답 작성자 대조 | `verified = true` 25 / 26 |
<!-- stats:end -->

- 위 표가 시험 숫자의 **한 곳**입니다. 다른 문서(완료 점검표·ROADMAP)는 이 표를 가리키고, 결정 기록·변경 기록의 숫자는 그 날의 기록입니다(12-22).
- 골든 정답 25개는 BANA 지침 예시이며, 12-21 작성자가 원본 PDF와 대조해 모두 확정했습니다(`verified = true`).
- 시험마다 근거 규칙을 `@pytest.mark.rule("R01-112")`처럼 표시하고, 모듈이 아래 층만 import하는지 층 경계 시험으로 확인합니다.

## 시작하기 (로컬)

패키지는 전역에 설치하지 않고 프로젝트의 가상환경(`.venv`) 안에만 둡니다. 명령은 모두 `uv run …`으로 실행합니다.

```bash
uv sync                 # .venv 생성, uv.lock대로 설치 (Python 3.14, .python-version)
cp .env.example .env    # 필요한 값을 채움 (커밋하지 않음)
uv run pytest           # 시험
```

`.env`에 넣는 값:

| 키 | 쓰는 곳 |
|---|---|
| `UEB_BRAILLE_PATH` | 로컬 ueb 엔진 폴더(`ueb_nameth_rbmt`). `LocalUebTranslator`와 `-m ueb_local` 시험. 없으면 그 시험은 건너뜀 |
| `UEB_API_URL`, `UEB_API_KEY` | 실제 ueb-api (`-m ueb_api` 시험) |
| `EN_BF_EXTRACT_PATH` | 한글 엔진 `extract` 폴더(태그 설치 전, 0-4). 비우면 작업 공간의 `../docs/reference/한글 점자 서식 엔진/…` 로컬 사본. 없으면 원고(DOCX) 시험은 건너뜀 |
| `EN_BF_DATA_PATH` | 작업 공간 자료 폴더(동화책 CSV·PDF, `sample/manuscript/` 시험 원고). 비우면 저장소 옆 `../data`. 없으면 그 자료를 쓰는 시험은 건너뜀 |
| `LIBLOUIS_PATH` | liblouis 공식 배포판 폴더(`bin/liblouis.dll`, `share/liblouis/tables/`, 예: `liblouis-3.40.0-win64.zip`을 푼 곳). 왕복 검증 ③의 두 번째 역번역기(`scripts/louis_back.py`, LGPL — 저장소에 넣지 않음). 없으면 그 비교와 시험 하나를 건너뜀 |

- 세 경로는 `.env`나 환경 변수 어느 쪽으로 줘도 됩니다(환경 변수가 먼저).
- **새로 받은 저장소**(작업 공간 밖)에서는 세 경로를 작업 공간의 폴더로 적으면 작업 공간과 같은 시험이 돕니다. 적지 않아도 실패 없이 자료 시험만 건너뜁니다(CI, 6-6).
- 패키지를 더할 때는 `uv add 이름`(시험·도구는 `uv add --dev 이름`)을 씁니다. 그 뒤 `uv export --format requirements-txt > requirements.txt`로 고정 버전 목록을 갱신해 함께 커밋합니다.
- uv 없이 쓸 때: `python -m venv .venv` → 가상환경 활성화 → `pip install -r requirements.txt`.
- 커밋 전 시험 훅은 `scripts/pre-commit`을 `.git/hooks/`에 복사해 씁니다(CONTRIBUTING 참고).

## 써 보기

```python
from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.translate import translators

data = api.parse_file("원고.docx", "인쇄.pdf")      # IR (dict)
# 글에 HTML 엔티티(&amp; 등)가 있는 원고면 parse_file(…, html_entities=True). 직접 만든 IR은 ir.clean_text(글, html_entities=True)
res = api.format_ir(data, translators.LocalUebTranslator(), config.load())
open("책.brf", "wb").write(res.brf.encode("ascii"))
print(res.findings, res.asks, res.lint, res.preserve_ok)
```

| 명령 | 만드는 것 |
|---|---|
| `uv run --group ueb-local python scripts/render_manuscript.py [원고.docx 인쇄.pdf 이름]` | `out/<이름>.brf`, `out/<이름>_보기.txt`(쪽마다 줄 번호·BRF·유니코드, 끝에 알림과 검사 결과), `out/<이름>.ir.json`. 인자가 없으면 시험 원고 |
| `uv run python scripts/make_manuscript.py` | 시험 원고 DOCX·PDF와 정답을 `../data/sample/manuscript/`에 만듦 (Word 필요) |
| `uv run python scripts/golden_passing.py [--write]` | 골든 통과 목록(`tests/golden/passing.txt`)에 새로 통과한 골든을 더함 |
| `uv run python scripts/golden_sheet.py` | `out/golden_대조.md`: 골든마다 원본 PDF 쪽 링크, 정답 줄(칸 눈금), 지금 엔진 결과 |
| `uv run python scripts/relayout.py` | `out/relayout_대조.md`: 공식 BRF 예시·견본(01·04·08·16장, 견본은 목록에 적은 쪽 범위를 조각으로)을 `check.unformat`으로 걷어내 엔진으로 다시 놓고 같은 줄인지(범위 판정 `scripts/relayout_catalog.toml`) |
| `uv run --group ueb-local python scripts/roundtrip.py [무작위 수]` | `out/roundtrip_대조.md`: 왕복 검증 — 엔진이 놓은 쪽을 `check.unformat.unformat_pages`로 걷어내 ① 블록 점자 ② 블록 종류·원본 쪽 경계를 엔진 블록과 견줌(`check.roundtrip`), ③ 원문 ↔ 역번역 낱말 일치(로컬 엔진이 있을 때, `LIBLOUIS_PATH`가 있으면 liblouis로 한 번 더 — ueb 역번역기 착오를 자동으로 가름). 합격선: ①② 차이 0, ③ 원인 목록. 시험 원고·동화책·골든·무작위 원고(기본 300) |
| `uv run --group ueb-local --with matplotlib python scripts/metrics_chart.py [무작위 수]` | `out/metrics/지표_YYYYMMDD.png`: 성능 지표 그래프 — 규칙 수 추이·규칙 내역·골든 대조·왕복 검증 ①·③ 다른 낱말의 원인 |
| `uv run python scripts/golden_brf.py` | `out/golden_brf_대조.md`: 골든 줄을 BANA 공식 BRF(01·04장, 자료 폴더)의 예시와 칸 단위로 대조(보조 증인, `docs/golden_basis.md`) |
| `uv run python scripts/fuzz_layout.py 1500` | 무작위 원고로 예외·lint·점자 보존 위반을 셈 |
| `uv run --group ueb-local python scripts/dashboard_data.py [--docx 원고.docx --pdf 인쇄.pdf] [--text 글.txt]` | `dashboard/public/data.json`: 확인 대시보드 데이터 (아래 「대시보드」) |
| `uv run --group ueb-local python scripts/fuzz_math.py 300` | 수식 섞인 무작위 원고(로컬 ueb, 5분쯤)로 예외·lint·보존·수식 지시자 짝·비교 기호 줄 끝을 셈. 문제가 있으면 종료 코드 1, `--show 시드`로 원고 하나 보기 |

### 대시보드

화면은 `dashboard/`의 Vite 앱이고(Node.js 20.19 이상, 처음 한 번 `npm install`), 데이터는 파이썬이 만듭니다.

```text
cd dashboard
npm install          # 처음 한 번 (vite만 받음)
npm run data         # = uv run --group ueb-local python scripts/dashboard_data.py → public/data.json
npm run dev          # http://127.0.0.1:5500/ (엔진을 고친 뒤에는 npm run data만 다시, 화면은 새로 고침)
npm run build        # dist/ (data.json 포함) — npm run preview로 같은 주소에서 확인
npm test             # 대응 계산(src/js/mapping.js) 시험 — node 내장 시험, 패키지 더 받지 않음
```

| 자리 | 역할 |
|---|---|
| `dashboard/index.html` | 화면 골격(HTML)만. 스타일·인라인 스크립트 없음, 진입점 `src/main.js` 하나 |
| `dashboard/src/styles/` | 디자인: `base`(색·칸 크기 토큰, 공용 부품) · `layout`(화면 배치) · `source`(원문·UEB) · `sheet`(지면) · `verify`(검증 패널) · `tooltip` |
| `dashboard/src/js/` | 동작: `state`(화면 상태 하나·브라우저 저장소) · `format`(DOM 도우미·점자 보기) · `docs`(문서 고르기) · `source`(원문·UEB, 대응 색인) · `sheet`(지면·쪽 넘기기) · `highlight`(낱말 강조·말풍선) · `verify`(검증 패널) · `review`(사람 판정 저장·내보내기) · `events`(이벤트 연결) |
| `dashboard/public/data.json` | `scripts/dashboard_data.py`가 만드는 데이터(커밋하지 않음). 화면은 이것을 받아 보이기만 하고 계산하지 않음 |

`node_modules/`·`dist/`·`public/data.json`은 커밋하지 않습니다(`dashboard/.gitignore`). 구조 시험은 `tests/unit/test_dashboard_app.py`
(요소 id·모듈 import·디자인 파일 불러오기·data.json 모양).
문서는 골든 정답(IR이 있는 18개, 골든 사전 — 골든 시험과 같은 조건), 시험 원고(DOCX + PDF, 로컬 엔진), 동화책(정렬 CSV 사전),
그리고 `--docx`/`--pdf`, `--text`(빈 줄로 단락)로 준 원고입니다. 로컬 엔진(`UEB_BRAILLE_PATH`)이 없으면 골든·동화책만 만듭니다.

화면은 좌측 위 **원문**(블록마다 종류 표시와 글), 좌측 아래 **UEB 점역**(번역기가 준 블록별 점자, 서식 전), 우측 **서식 엔진 결과**
(칸 눈금이 있는 40칸 × 25줄 지면, 줄 종류 색 띠와 범례)입니다. 어느 영역이든 낱말·점자 위에 커서를 올리면(원문 낱말은 키보드 포커스로도)
세 곳의 같은 낱말이 함께 강조되고 말풍선에 「블록 · 문장 · 낱말: 원문 → 점자 · 결과 쪽 줄 칸」이 나옵니다. 낱말이 다른 쪽에 있으면
「n쪽 → 이동」 링크가, 쪽 번호·쪽 바뀜 표시·각주 구분선·권 끝 문구·서명 줄·줄 끝 ⠤ 위에서는 「엔진 요소」가 나옵니다. 원문 낱말 수와
점자 묶음 수가 다른 블록은 억지로 맞추지 않고 블록 전체만 흐리게 강조합니다(사유 표시). 쪽은 이전/다음 버튼, ←/→ 키, 쪽 번호 칸으로 넘깁니다.
위 띠에서 문서·보기(유니코드/BRF)를 고르고 대응률(낱말 단위로 대응된 점자 칸 / 엔진 요소를 뺀 점자 칸)을 봅니다.

**줄 · 문장 대응**(12-21): 낱말에 커서를 올리면 낱말(진한 노랑)과 함께 **같은 문장**의 나머지 낱말이 세 곳 모두 하늘색으로 칠해지고,
우측 줄 번호에 그 문장이 차지한 점자 줄이 표시되며 말풍선에 「문장 k → 점자 2쪽 4~7줄」이 나옵니다(다른 쪽으로 이어지면 이동 링크).
우측 **줄 번호**에 커서를 올리면(Tab으로도) 그 점자 줄과, 그 줄을 이루는 원문 낱말·UEB 점자가 초록으로 칠해지고 원문이 그 자리로 움직이며
말풍선에 「점자 p쪽 l줄 ↔ 블록 · 문장: 첫 낱말 … 끝 낱말」과 그 줄의 엔진 요소(쪽 번호·쪽 바뀜 표시 등)가 나옵니다. 나눈 꼴로 두 줄에 걸친 낱말은
두 줄 모두에 나옵니다. 원문·UEB의 **블록 이름표**(예: 「3 들여쓴 단락」)에 커서를 올리면 그 블록 전체와 그 블록의 점자 줄이 칠해집니다.
대응은 `data.json`의 칸 기록만으로 화면에서 찾습니다(`src/js/mapping.js`, 파이썬 데이터는 그대로). Esc로 지웁니다.

**골든 문서는 원고가 아니라 「예시 조각 대조」로 보입니다.** 골든 IR의 영어는 BANA 예시(점자만 있음)의 정답 점자를 사전에서 찾는 열쇠이고,
`[앞 채움 …]`·`[비교하지 않음]`·`[뒤 본문]` 단락은 예시 줄을 PDF와 같은 줄에 두거나 엔진 규칙을 피하려고 넣은 시험 장치입니다.
그래서 좌측 위 맨 앞에 예시 이름·PDF 쪽·`verified` 상태·정답 파일 설명(`ir_note`)을 보이고, 시험 장치 블록은 회색으로(앞 채움 점자는
`⠭⠭⠭… (앞 채움 N칸)`으로 줄여), 좌측 아래 제목은 「정답 사전 점자」로, 우측 지면은 대조하는 줄만 또렷하게 그립니다. 대응률은 예시 블록만으로 셉니다.

우측 아래 **「검증」 패널**(2단계)에는 탭이 셋 있습니다. 「검사 결과」는 findings·asks·lint·점자 보존·engine_errors·골든 대조를 목록으로 보이고,
누르면 그 쪽으로 가서 줄과 칸을 표시합니다. 「골든 대조」(골든 문서만)는 정답 줄마다 같음/다름을 보이고, 위의 「엔진 | 정답」으로 지면을 바꿔 보며
다른 칸은 빨갛게 칠합니다. 「판정」은 쪽마다(골든은 예시마다) 맞음/틀림/질문과 메모를 받아 이 브라우저에 저장하고, `review_YYYYMMDD.json`과
점역 전문가 질문 후보 `questions_YYYYMMDD.md`로 내보냅니다. 검사와 대조는 모두 파이썬이 계산하고(골든 대조는 골든 시험과 같은 방법이며 같은지 시험함),
페이지는 보이기만 합니다. 내보낸 파일은 정답을 바꾸지 않으며, `verified`는 사람이 그 파일을 보고 정답 파일에서 직접 바꿉니다.

## 폴더

| 폴더 | 내용 |
|---|---|
| `config/` | 지면 설정, 블록 서식 표, 빈 줄 우선순위 (`standard.toml`) |
| `src/en_braille_formats/` | 엔진 코드. 역할별 폴더 (아래 표) |
| `src/en_braille_formats/_vendor/` | 한글 엔진에서 복사할 코드 자리. 지금은 비어 있음(0-5, 태그 대기). 출처는 `SOURCE.md` |
| `scripts/` | 원고 만들기·조판 보기·골든 대조표·무작위 검사·커밋 전 훅 |
| `tests/unit/` | 모듈 단위 시험 |
| `tests/integration/` | 원고 → BRF 시험, ueb 연결 시험(표시로 따로 실행) |
| `tests/golden/` | 지침 예시 정답 25개 (원본 PDF와 대조해 확정) |
| `tests/data/` | 시험 원고 정답, 동화책 쪽 지도 |
| `docs/` | 결정 기록(`decisions.md`), 변경 기록, 골든 대조 기록과 남은 질문(`golden_review.md`), 코드 읽기(`engine_walkthrough.md`) |

엔진 코드는 **역할**별 폴더에 있고, 모듈마다 **층**(의존 순서)이 있습니다. 모듈은 자기보다 아래 층만 import합니다(`tests/test_boundary.py`).
폴더와 층은 다른 기준입니다 — 한 폴더 안에도 층이 다른 모듈이 있습니다.

```text
src/en_braille_formats/
├─ api.py              층 5  공개 입구: parse_file, format_ir
├─ common/             공통 기반
│  ├─ brf.py           층 0  유니코드 점자 ↔ BRF 문자표
│  ├─ alerts.py        층 0  알림 13종
│  └─ config.py        층 0  standard.toml 읽기
├─ model/              원고 모델
│  └─ ir.py            층 1  IR 노드와 검증기
├─ translate/          점역
│  ├─ translators.py   층 1  번역기 약속과 구현 3가지
│  └─ ueb.py           층 2  IR을 블록 단위로 점역
├─ layout/             서식
│  ├─ numbers.py       층 1  쪽 번호 점자
│  ├─ lines.py         층 2  줄 만들기
│  ├─ paginator/       층 3  쪽 채우기 (규칙 영역별 파일, 아래)
│  └─ frame.py         층 3  쪽 틀
├─ reader/             원고 읽기
│  ├─ document.py      층 4  DOCX → IR
│  └─ pdfpages.py      층 4  인쇄 PDF로 원본 쪽 경계
├─ check/              결과 검사
│  ├─ lint.py          층 4  서식 검사
│  └─ preserve.py      층 4  점자 보존 검사
└─ _vendor/            층 0  (비어 있음)
```

`layout/paginator/`는 한 단위(층 3)로, 안의 파일끼리는 서로 import합니다. 쪽 채우는 클래스는 상태(`state.py`)와 기능별 믹스인을 합친 것입니다.

| 파일 | 담은 것 |
|---|---|
| `symbols.py` | 엔진이 직접 만드는 점자 (쪽 바뀜 표시, 각주 구분선, 종결선, 권 끝 문구) |
| `items.py` · `records.py` | 입력(블록 목록 `build_blocks`) · 출력(쪽, 점자 보존 기록) |
| `state.py` | 상태, 쪽 열기 · 번호 · 줄마다 쓸 칸 수 · 줄 하나 놓기 |
| `placing.py` · `balance.py` | 가운데 줄 · 보통 블록 줄, 긴 가운데 제목 고르게 나누기 |
| `blanks.py` · `body.py` | 블록 사이 빈 줄 · 블록 하나 놓기와 제목 붙들기 |
| `page_breaks.py` · `footnotes.py` · `ending.py` | 원본 쪽 바뀜 · 각주 · 권 끝 문구 |
| `filler.py` | 믹스인을 합친 일꾼과 `fill()` |

## 모듈 동작 그림과 예시

### 그림

원고 한 권이 BRF가 되기까지 모듈을 지나는 순서입니다.

![엔진 흐름: 원고 → reader → model → translate → layout → check → api → BRF](docs/images/engine_flow.svg)

폴더(역할)와 층(의존 순서)의 관계입니다. 화살표는 import 방향이며 늘 아래 층을 향합니다.

![폴더 × 층 표: 층 5 api부터 층 0 common까지](docs/images/layers.svg)

쪽 채우기(`layout/paginator/`)의 안쪽입니다. 왼쪽은 `fill()`이 항목을 어느 파일로 보내는지, 오른쪽은 일꾼 클래스의 짜임입니다.

![paginator 안쪽: fill 흐름과 _Filler 믹스인 짜임](docs/images/paginator.svg)

### 예시로 따라가기

아래는 작은 원고 하나를 모듈마다 통과시킨 **실제 실행 결과**입니다(번역기는 `LocalUebTranslator`).
보기 쉽도록 지면을 **24칸 × 12줄**로 줄였고(`config.load(overrides=…)`), 점자는 BRF 글자로 적었습니다.
엔진 안에서는 모두 유니코드 점자(`⠠⠑…`)이고 BRF로는 출력 직전에 한 번만 바꿉니다.

```python
IR = {"meta": {"title": "Bird Count"}, "body": [
  {"type": "page", "n": "12"},                                   # 원본 12쪽 시작
  {"type": "heading", "level": 2, "text": "Winter Birds"},
  {"type": "para", "text": "Every winter, people count the birds in the park."},
  {"type": "footnote", "mark": "*", "text": "Data from 2025."},
  {"type": "para", "text": "Volunteers walk slowly"},           # 문단 중간에서
  {"type": "page", "n": "13"},                                   # 원본 쪽이 바뀜
  {"type": "para", "text": "and write down every bird they see.", "cont": True, "join": "space"},
  {"type": "list", "items": [{"text": "robin"}, {"text": "crow"}]},
  {"type": "table"}]}                                            # 1차 범위 밖
```

#### 층 0 · `common/` — 모두가 쓰는 바탕

| 모듈 | 하는 일 | 예 |
|---|---|---|
| `brf.py` | 유니코드 점자 ↔ BRF 문자표(NABASCII) | `to_unicode("#AB")` → `⠼⠁⠃`, `to_brf("⠼⠁⠃")` → `#AB` |
| `config.py` | `standard.toml`을 읽어 블록 서식·빈 줄 규칙을 묻는 창구 | `heading_kind(2)` → `heading_cell5` · `block("list_item").runover` → `3` · `blank_between("heading_cell5", "para_blocked")` → `False`(cell-5 제목 바로 뒤 블록 단락은 빈 줄 없음) · `blank_between("para_indented", "list_item")` → `True` |
| `alerts.py` | 알림 상자. 모듈마다 같은 `Alerts`에 쌓고 끝에 `findings`·`asks`·`engine_errors`로 나눔 | 이 원고에서 `('asks', 'TABLE_SKIPPED', '블록 8')`, `('findings', 'FOOTNOTE_PLACED', '블록 3', ('R16-012','R16-013'))` |

#### 층 1 · `model/ir.py` — 원고 모델

dict로 된 IR을 검사해 dataclass 노드로 바꿉니다. 잘못된 곳은 **한꺼번에 이유를 모아** 거부합니다.

```text
ir.validate(IR).body  → [Page, Heading, Para, Footnote, Para, Page, Para, List, Table]
ir.validate({"body": [{"type": "para"}, {"type": "poem"}]})
  → IRError: ['body[0]: text가 없습니다', "body[1]: 알 수 없는 type입니다: 'poem'"]
```

#### 층 1 → 2 · `translate/` — 점역

| 모듈 | 하는 일 | 예 |
|---|---|---|
| `translators.py` (층 1) | 번역기 약속(`Translator`)과 구현 셋: 사전 · 로컬 엔진 · ueb-api. 글 목록 → 점자 목록 | `translate(["Every winter, people count the birds."])` → `⠠⠑⠀⠺⠔⠞⠻⠂⠀⠏⠀⠉⠨⠞⠀⠮⠀⠃⠊⠗⠙⠎⠲` |
| `ueb.py` (층 2) | IR의 블록마다 번역기를 불러 점자를 붙임. 블록 하나 = 점역 단위 하나 | 아래 표 |

```text
블록 1 Heading   ,W9T] ,BIRDS
블록 2 Para      ,E W9T]1 P C.T ! BIRDS 9 ! P>K4
블록 3 Footnote  "9,DATA F #BJBE4
블록 4 Para      ,VOLUNTE]S WALK SL[LY
블록 6 Para      & WRITE D[N E BIRD !Y SEE4      ← cont 단락: 쪽 바뀜 뒤 이어지는 부분
블록 7 List      ROB9 / CR[                       ← 항목마다 따로
제목             ,BIRD ,C.T
(블록 8 Table은 점역하지 않고 TABLE_SKIPPED)
```

#### 층 1 · 2 · `layout/numbers.py`, `layout/lines.py` — 번호와 줄

| 모듈 | 하는 일 | 예 |
|---|---|---|
| `numbers.py` | 쪽 번호 점자 문자열 | 원본 12쪽 `#AB` · 이어지는 점자 쪽 `A#AB` · 결합 번호 25–29 `#BE-#BI` · 점자 7쪽 `#G` |
| `lines.py` | **줄 만들기**. 점자·시작 칸·그 줄에 쓸 수 있는 칸 수를 받아 한 줄과 나머지를 돌려줌. 빈칸 뒤에서만 바꿈. 쪽은 모름 | `make_line(블록 2, 3, 24)` → 줄 `␣␣,E W9T]1 P C.T ! BIRDS`, 나머지 `9 ! P>K4`, 이음 `⠀`(빈칸에서 바꿈) |

#### 층 3 · `layout/paginator/`, `layout/frame.py` — 쪽 채우기와 쪽 틀

`build_blocks`가 IR과 점자를 **항목 목록**으로 바꿉니다. 블록마다 서식 이름(시작-이월 칸, 빈 줄)이 정해집니다.

```text
PageMark(12) · heading_cell5 · para_indented · footnote · para_indented · PageMark(13) · para_indented · list_item · list_item
```

`fill`이 항목을 25줄(여기선 12줄) 쪽에 채웁니다. 각주는 쌓아 두었다가 쪽 바뀜 표시 앞에, 목록은 앞뒤 빈 줄과 함께,
권 끝 문구는 마지막에 놓습니다. 그다음 `frame.apply`가 1줄 원본 쪽 번호와 마지막 줄 점자 쪽 번호를 붙입니다.

```text
점자 1쪽 (원본 #AB)                         줄 종류
 1 |       ,BIRD ,C.T    #AB|               title (서명 줄, 가운데) + 원본 쪽 번호
 2 |                        |               blank
 3 |    ,W9T] ,BIRDS        |               heading_cell5 (5칸에서 시작)
 4 |  ,E W9T]1 P C.T ! BIRDS|               para_indented (3칸 시작)
 5 |9 ! P>K4                |               (1칸 이월)
 6 |  ,VOLUNTE]S WALK SL[LY |               para_indented
 7 |"333333                 |               각주 구분선 (쪽 바뀜 표시 앞)
 8 |"9,DATA F #BJBE4        |               footnote
 9 |---------------------#AC|               쪽 바뀜 표시 + 새 원본 쪽 번호
10 |& WRITE D[N E BIRD !Y   |               cont 단락: 이월 칸(1칸)에서 이어짐
11 |SEE4                    |
12 |                      #A|               점자 쪽 번호

점자 2쪽 (원본 A#AC = 13쪽의 이어지는 쪽)
 1 |ROB9                A#AC|               list_item
 2 |CR[                     |
 3 |                        |               목록 뒤 빈 줄
 4 |    @.<,5D ( ,VOLUME    |               권 끝 문구 (가운데)
 5 |         #A@.>          |
12 |                      #B|
```

#### 층 4 · `check/`, `reader/` — 검사와 원고 읽기

| 모듈 | 하는 일 | 예 |
|---|---|---|
| `check/preserve.py` | 점자 보존 검사: 블록 점자를 이은 것 = 완성된 쪽에서 서식 요소를 걷어 내고 이은 것 | 위 결과 → `[]`(차이 없음) |
| `check/trace.py` | 추적(읽기 전용): 줄 기록으로 결과 칸 → 블록 점자 위치 → 원문 낱말·문장, 엔진 요소 가리기. `format_ir(trace=True)` | Bird Count 1쪽 4줄 6~10칸 → 블록 2 · 문장 1 · `winter,` → `⠺⠔⠞⠻⠂` |
| `check/lint.py` | 서식 검사: 줄의 칸 수·쪽의 줄 수·점자 아닌 글자·쪽 번호 자리·쪽 바뀜 표시 모양. 제목 배치는 `check_headings`(R04-016·029·038) | 위 결과 → `[]` |
| `reader/document.py` | DOCX → IR (한글 엔진 `extract` 사용) | `serbia_test_manuscript.docx` → `page 1`, `heading level 1 "What to know as Serbia investigates…"`, `para style indented …` |
| `reader/pdfpages.py` | 인쇄 PDF 글과 맞춰 원본 쪽 경계(`page`, `cont`, `join`)를 IR에 넣음 | 같은 원고의 `.pdf`(5쪽) → `page` 1~5, 문단 중간 쪽 바뀜 1곳은 `cont`, 알림 없음 |

#### 층 5 · `api.py` — 위 전부를 한 번에

```python
r = api.format_ir(IR, LocalUebTranslator(), cfg)
len(r.pages)                   # 2
[a.code for a in r.findings]   # ['FOOTNOTE_PLACED']
[a.code for a in r.asks]       # ['TABLE_SKIPPED']
r.lint, r.preserve_ok          # [], True
r.brf[:40]                     # '       ,BIRD ,C.T    #AB\r\n\r\n    ,W9T] ,BIRDS…'
```

`api.parse_file(docx, pdf)`는 `reader`를 불러 IR(dict)을 돌려주고, `api.format_ir`는 `ir → ueb → paginator → frame → check` 순서로 부릅니다.
어느 번역기를 쓸지는 부르는 쪽이 정합니다(엔진 안에 번역기 분기 없음).

## 아직 안 된 것

| 무엇 | 이유 |
|---|---|
| `extract` 태그 고정 설치(0-4), `_vendor` 복사(0-5) | 한글 저장소 태그 확인 대기. 그 전까지 로컬 사본을 경로로 불러 씀 |
| 운영 ueb-api(:8151) 연결 확인 | dev 서버는 12-24 확인함(`-m ueb_api`). 운영은 이식(6단계) 때 |
| unbecoming 나눈 꼴 | 엔진이 조각 becoming을 `⠆…`로 냄. 12-17부터 그 자리는 버리고 다른 자리에서 나눔 — 지침 꼴(`⠥⠝⠤`/`⠃⠑⠉⠕⠍⠬`)이 되려면 ueb-api 쪽 요청 필요 |
| HWPX 원고 | DOCX만 읽음 |
| 긴 숫자 나누기(2-3), 하이픈 사전(C-7) | Could / 사전 선택 대기 |
| 표·중첩 목록·표제지·서체·분권·그림 설명 | 1차 범위 밖(Won't). 알림만 냄 |

정하지 않고 기본값으로 둔 곳(원고 읽기 기본값, 남은 질문 E-1~E-3, Q1~Q8)은 `docs/decisions.md`와 `docs/golden_review.md`에 있습니다.

버전은 로컬 동안 `0.1.0.dev0`이며, 버전 태그 형식은 저장소로 이식할 때 정합니다.

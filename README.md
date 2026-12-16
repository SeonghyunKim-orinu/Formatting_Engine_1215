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
| 범위 밖 내용 | 표·그림은 배치하지 않고 `TABLE_SKIPPED`·`IMAGE_SKIPPED`로 알림 |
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
| 검사 | `lint`(줄 길이·쪽 줄 수·제목 홀로 남음 등)와 **점자 보존 검사**(서식 요소를 걷어 내면 번역기가 준 점자와 한 칸도 다르지 않은지) | 계획서 6.3 |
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

알림 코드는 2차 기획서 2.3의 12종만 씁니다.

### 4. 번역기 세 가지

모두 `translators` 모듈에 있고, 같은 약속(`Translator.translate(texts)`)을 따릅니다.

| 번역기 | 쓰는 곳 |
|---|---|
| `DictTranslator` | 단위·골든 시험. 지침 예시와 동화책 정렬 CSV를 사전으로 씀. 사전에 없으면 오류 |
| `LocalUebTranslator` | 1차 개발용. 이 컴퓨터의 ueb 엔진(`UEB_BRAILLE_PATH`)으로 실제 점역, 키 필요 없음 |
| `UebApiTranslator` | 실제 ueb-api(`UEB_API_URL`·`UEB_API_KEY`). 이식(6단계) 때 연결 확인 |

### 5. 실제로 돌려 본 결과

시험 원고는 `data/sample`의 CNN 기사로 만들었습니다. 제목·단락·문맥 전환·단순 목록·각주 2개·표·문단 중간 쪽 바뀜이 들어 있고, Letter 5쪽입니다.

- 원고 → IR: 블록 53개, 원본 쪽 경계 4곳(문단 중간 1곳 포함), 각주 쪽이 정답(`tests/data/manuscript_expect.json`)과 같습니다.
- 한 권 → BRF: 점자 9쪽. findings 2(`FOOTNOTE_PLACED`), asks 1(`TABLE_SKIPPED`), lint 0, 점자 보존 검사 통과.
- 동화책 「보이지 않아도 괜찮아」: 인쇄 PDF로 찾은 쪽 경계가 85문장 중 84문장에서 쪽 지도와 같습니다. 「Roxy!」 한 문장은 PDF에서 글로 뽑히지 않습니다.
- 무작위 원고 1,500개(`scripts/fuzz_layout.py`): 예외 0, 점자 보존 실패 0.

시험 원고 첫 점자 쪽 앞부분(BRF)입니다. 1줄 오른쪽이 원본 쪽 번호, 2~3줄은 서명 줄의 나머지, 5줄부터는 가운데 제목입니다.

```text
 1 |     ,:AT TO "K Z ,S]BIA 9VE/IGATES   #A|
 2 |        D1DLY BLA/S T DE/ROY$ AN        |
 3 |           EXPLOSIVES FACTORY           |
 4 |                                        |
 5 |          ,:AT TO "K Z ,S]BIA           |
```

### 6. 시험

| 시험 | 수 |
|---|---|
| 기본 `uv run pytest` (네트워크 없음) | 270 통과. 이 밖에 대조 전 정답으로 통과(XPASS) 35, xfail 2 |
| 로컬 엔진 `-m ueb_local` | 36 통과, xfail 1(unbecoming 나눈 꼴) |
| 시험으로 확인된 규칙 | 99 / 219. 대조 전 정답으로만 맞은 규칙 15개는 따로 셈 |

- 골든 정답 20개는 BANA 지침 예시이며 아직 **작성자 대조 전**(`verified = false`)입니다.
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

- 한글 엔진 `extract` 위치는 `.env`가 아니라 **환경 변수** `EN_BF_EXTRACT_PATH`로 바꿉니다. 비우면 `../docs/reference/한글 점자 서식 엔진/…`의 로컬 사본을 씁니다.
- 패키지를 더할 때는 `uv add 이름`(시험·도구는 `uv add --dev 이름`)을 씁니다. 그 뒤 `uv export --format requirements-txt > requirements.txt`로 고정 버전 목록을 갱신해 함께 커밋합니다.
- uv 없이 쓸 때: `python -m venv .venv` → 가상환경 활성화 → `pip install -r requirements.txt`.
- 커밋 전 시험 훅은 `scripts/pre-commit`을 `.git/hooks/`에 복사해 씁니다(CONTRIBUTING 참고).

## 써 보기

```python
from en_braille_formats import api, config, translators

data = api.parse_file("원고.docx", "인쇄.pdf")      # IR (dict)
res = api.format_ir(data, translators.LocalUebTranslator(), config.load())
open("책.brf", "wb").write(res.brf.encode("ascii"))
print(res.findings, res.asks, res.lint, res.preserve_ok)
```

| 명령 | 만드는 것 |
|---|---|
| `uv run --group ueb-local python scripts/render_manuscript.py [원고.docx 인쇄.pdf 이름]` | `out/<이름>.brf`, `out/<이름>_보기.txt`(쪽마다 줄 번호·BRF·유니코드, 끝에 알림과 검사 결과), `out/<이름>.ir.json`. 인자가 없으면 시험 원고 |
| `uv run python scripts/make_manuscript.py` | 시험 원고 DOCX·PDF와 정답을 `../data/sample/manuscript/`에 만듦 (Word 필요) |
| `uv run python scripts/golden_sheet.py` | `out/golden_대조.md`: 골든마다 원본 PDF 쪽 링크, 정답 줄(칸 눈금), 지금 엔진 결과 |
| `uv run python scripts/fuzz_layout.py 1500` | 무작위 원고로 예외·lint·점자 보존 위반을 셈 |

## 폴더

| 폴더 | 내용 |
|---|---|
| `config/` | 지면 설정, 블록 서식 표, 빈 줄 우선순위 (`standard.toml`) |
| `src/en_braille_formats/` | 엔진 코드. 층 0~5 (아래 표) |
| `src/en_braille_formats/_vendor/` | 한글 엔진에서 복사할 코드 자리. 지금은 비어 있음(0-5, 태그 대기). 출처는 `SOURCE.md` |
| `scripts/` | 원고 만들기·조판 보기·골든 대조표·무작위 검사·커밋 전 훅 |
| `tests/unit/` | 모듈 단위 시험 |
| `tests/integration/` | 원고 → BRF 시험, ueb 연결 시험(표시로 따로 실행) |
| `tests/golden/` | 지침 예시 정답 20개 (원본 PDF와 대조해 확정) |
| `tests/data/` | 시험 원고 정답, 동화책 쪽 지도 |
| `docs/` | 결정 기록(`decisions.md`), 변경 기록, 골든 대조 기록과 남은 질문(`golden_review.md`) |

| 층 | 모듈 | 하는 일 |
|---|---|---|
| 0 | `config`, `alerts`, `brf`, `_vendor` | 설정, 알림, BRF 문자표 |
| 1 | `ir`, `numbers`, `translators` | IR 노드와 검증기, 쪽 번호 문자열, 번역기 약속과 구현 |
| 2 | `ueb`, `lines` | 블록 단위 점역, 줄 만들기 |
| 3 | `paginator`, `frame` | 쪽 채우기, 쪽 틀 |
| 4 | `document`, `pdfpages`, `lint`, `preserve` | 원고 읽기, 원본 쪽 경계, 검사 |
| 5 | `api` | `parse_file`, `format_ir` |

## 아직 안 된 것

| 무엇 | 이유 |
|---|---|
| `extract` 태그 고정 설치(0-4), `_vendor` 복사(0-5) | 한글 저장소 태그 확인 대기. 그 전까지 로컬 사본을 경로로 불러 씀 |
| 실제 ueb-api 연결 확인(0-6, 4-5) | 키 대기. 로컬 엔진으로 대신 확인함 |
| unbecoming 나눈 꼴 | 아랫조각이 지침과 다름(`⠆` vs `⠃⠑`) → ueb-api 쪽 요청 필요 |
| HWPX 원고 | DOCX만 읽음 |
| 긴 숫자 나누기(2-3), 하이픈 사전(C-7) | Could / 사전 선택 대기 |
| 표·중첩 목록·표제지·서체·분권·그림 설명 | 1차 범위 밖(Won't). 알림만 냄 |

정하지 않고 기본값으로 둔 곳(원고 읽기 기본값, 남은 질문 E-1~E-3, Q1~Q8)은 `docs/decisions.md`와 `docs/golden_review.md`에 있습니다.

버전은 로컬 동안 `0.1.0.dev0`이며, 버전 태그 형식은 저장소로 이식할 때 정합니다.

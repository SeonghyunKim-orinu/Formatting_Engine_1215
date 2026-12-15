# en_braille_formats

영어 점자 **서식 엔진**입니다. ueb-api가 점역한 점자를 BANA *Braille Formats 2016* Section 1·4에 따라
한 쪽 25줄, 한 줄 최대 칸 수(기본 40) 안에 배치해 BRF로 냅니다. 점역 자체는 하지 않습니다.

- 설계: `../docs/proposal/2차_제출본/영어 점자 서식 엔진 2차 기획서.md`
- 개발 계획: `../docs/proposal/3차_작업본/영어 점자 서식 엔진 3차 개발 계획서.md`
- 규칙 판단: `../rule/판단_현황.md`

## 처리 흐름

```text
원고(DOCX·HWPX) + 인쇄 PDF ─ parse_file ─▶ IR ─ format_ir ─▶ BRF · findings · asks
format_ir: ① 점역(ueb-api) ② 블록 목록 ③ 쪽 채우기 ⇄ ④ 줄 만들기 ⑤ 쪽 틀 ⑥ 검사
```

## 시작하기 (로컬)

패키지는 전역에 설치하지 않고 프로젝트의 가상환경(`.venv`) 안에만 둡니다. 명령은 모두 `uv run …`으로 실행합니다.

```bash
uv sync                 # .venv 생성, uv.lock대로 설치 (Python 3.14, .python-version)
cp .env.example .env    # UEB_API_URL·UEB_API_KEY를 채움 (커밋하지 않음)
uv run pytest           # 시험
```

- 패키지를 더할 때: `uv add 이름` (시험·도구는 `uv add --dev 이름`) 뒤에
  `uv export --format requirements-txt > requirements.txt`로 고정 버전 목록을 갱신하고 함께 커밋합니다.
- uv 없이 쓸 때: `python -m venv .venv` → 가상환경 활성화 → `pip install -r requirements.txt`.
- 편집기는 `.venv` 안의 Python을 인터프리터로 고릅니다(VS Code: `Python: Select Interpreter`).

## 폴더

| 폴더 | 내용 |
|---|---|
| `config/` | 지면 설정, 블록 서식 표, 빈 줄 우선순위 (TOML) |
| `src/en_braille_formats/` | 엔진 코드. 층 0~5 (계획서 4.1) |
| `src/en_braille_formats/_vendor/` | 한글 엔진에서 복사한 코드. 출처는 `SOURCE.md` |
| `tests/unit/` | 모듈 단위 시험 |
| `tests/golden/` | 지침 예시 정답 (원본 PDF와 대조해 확정) |
| `tests/data/` | 사전 번역기 사전, 샘플 IR |
| `docs/` | 결정 기록, 변경 기록 |

## 지금 상태

1차 개발(0~5단계) 중 외부 답 없이 할 수 있는 일을 마쳤습니다(2026-12-15). 골든 정답은 **검수 전**(`verified = false`)입니다.

- 되는 것: **원고(DOCX) + 인쇄 PDF → IR**(`api.parse_file`) → 번역기(사전 또는 ueb-api) → 줄 만들기 → 쪽 채우기 → 쪽 틀 → BRF,
  `lint`·점자 보존 검사. 단락·목록·문맥 전환·종결선·각주·제목 3종·쪽 바뀜 표시(문단 중간 포함)·번호 없는 쪽·결합 번호·권 끝 문구·running head(기본 끔).
- `parse_file`은 한글 저장소 `extract`의 로컬 사본을 경로로 불러 씁니다(환경 변수 `EN_BF_EXTRACT_PATH`, 태그 설치는 0-4).
- 기다리는 것: `extract` 태그 고정(0-4), 실제 ueb-api 연결 확인(키 0-6, 4-5), HWPX 원고.
- 시험 원고: `uv run python scripts/make_manuscript.py`(Word 필요)로 `../data/sample/manuscript/`에 DOCX·PDF·정답을 만들고,
  `uv run --group ueb-local python scripts/render_manuscript.py`로 `out/manuscript.brf`·`out/manuscript_보기.txt`를 봅니다.
- 시험: `uv run pytest` (네트워크 없음). 실제 ueb-api 시험은 `uv run pytest -m ueb_api`(`.env` 필요).
- 같은 엔진을 이 컴퓨터에서 키 없이: `.env`에 `UEB_BRAILLE_PATH=<ueb_nameth_rbmt 폴더>`를 적고
  `uv run --group ueb-local pytest -m ueb_local` (코드에서는 `ueb.LocalUebTranslator()`). 패키지 설정에는 경로를 적지 않습니다.
- 골든 정답 대조표: `uv run python scripts/golden_sheet.py` → `out/golden_대조.md` (PDF 쪽 링크, 정답 줄 칸 눈금, 엔진 비교).
- 결정과 남은 질문: `docs/decisions.md`, 골든 검수 질문: `docs/golden_review.md`.

버전은 로컬 동안 `0.1.0.dev0`이며, 버전 태그 형식은 저장소로 이식할 때 정합니다.

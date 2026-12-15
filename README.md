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

```bash
uv sync                 # .venv 생성과 의존성 설치
cp .env.example .env    # UEB_API_KEY 등을 채움 (커밋하지 않음)
uv run pytest
```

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

0단계(로컬 환경 세팅) 시작 전의 뼈대입니다. 모듈 파일은 비어 있고, 할 일은 계획서 5절을 따릅니다.
버전은 로컬 동안 `0.1.0.dev0`이며, 버전 태그 형식은 저장소로 이식할 때 정합니다.

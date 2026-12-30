# 영어 점자 서식 엔진 (en_braille_formats)

BANA Braille Formats 2016을 따르는 영어 점자 서식 엔진입니다. DOCX 원고(+ 인쇄 PDF)를 IR로 읽어 40칸 × 25줄 점자 쪽과 BRF를 만듭니다. 점역(UEB)은 ueb-api가 맡습니다.

2026-12-30부터 이 저장소는 공용 저장소 `braille_formats`의 영어 엔진과 같은 구조입니다. 한국어 엔진(`ko/`)은 넣지 않았습니다.

| 폴더 | 내용 |
|---|---|
| `en/` | 영어 서식 엔진 (`en_braille_formats`) — 코드 · 시험 · 문서. 안내는 [en/README.md](en/README.md), 문서 목록은 [en/docs/README.md](en/docs/README.md) |
| `extract/` | 원고 읽기 층 (`braille_formats_extract`) — ko와 함께 쓰는 공용 코드 그대로 |
| `NOTICE` | 제3자 고지 |

12-28까지의 옛 구조(`src/en_braille_formats`, `scripts/`, `config/`)와 그 기록은 git 기록에 남아 있습니다.

## 시험

```
cd en
python -m pip install -e ../extract -e .[dev]
python -m pytest
```

주소 · 키는 저장소 최상위 `.env`에 적습니다(`.env.example` 참고). 실제 ueb-api · 로컬 ueb를 쓰는 시험은 `-m ueb_api`, `-m ueb_local`로 따로 돌립니다.

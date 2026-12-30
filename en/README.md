# en_braille_formats

영어 점자 **서식 엔진**입니다. ueb-api가 점역한 점자를 BANA *Braille Formats 2016*에 맞춰
25줄 × 40칸 쪽에 배치하고 BRF로 냅니다. 글자를 점자로 바꾸는 일(점역)은 하지 않습니다.

![엔진 전체 흐름](docs/images/overview.svg)

- **입력**: 원고 DOCX + 같은 원고의 인쇄 PDF(원본 쪽 경계용). PDF가 없으면 Word 흔적으로 정하고 `PAGE_COUNT_MISMATCH`로 묻습니다.
- **출력**: `책.brf`, 사람이 확인할 곳(`asks`), 엔진이 바꾼 곳(`findings`), 오류(`engine_errors`).
- **계약**: ko 엔진과 같은 모양 — `parse_file(바이트, 이름)` → `{ir, warnings}`, `format_ir(IR)` → dict.

## 빠른 시작

저장소 최상위(`braille_formats/`)에서, Python 3.10 이상:

```bash
python -m venv venv && venv\Scripts\activate     # Linux·macOS: source venv/bin/activate
pip install -e extract -e "en[dev]"              # 원고 읽기 층(extract)과 함께
cp .env.example .env                             # ueb-api 주소·키 등 (커밋하지 않음)
python -m en_braille_formats.pipeline 원고.docx --pdf 인쇄.pdf   # → reports/원고.brf + .report.json
```

코드에서 쓸 때:

```python
from pathlib import Path
from en_braille_formats import parse_file, format_ir

ir = parse_file(Path("원고.docx").read_bytes(), "원고.docx", pdf=Path("인쇄.pdf").read_bytes())["ir"]
out = format_ir(ir)                              # 번역기: .env 의 ueb-api
Path("책.brf").write_bytes(out["brf"].encode("ascii"))    # BRF는 CRLF·FF가 든 ASCII
```

## 확인 대시보드

원문 · 점역 · 서식 결과를 나란히 놓고, 낱말과 점자 줄의 대응을 따라가며 확인합니다.

![대시보드 — 원문, 정답 점자, 서식 결과 지면](docs/images/dashboard_overview.png)

*왼쪽 위 원문(블록 종류), 왼쪽 아래 점역(서식 전), 오른쪽 40칸 × 25줄 지면. 줄 색은 제목 · 쪽 바뀜 표시 등 줄 종류입니다.*

![대시보드 — 검증 패널](docs/images/dashboard_verify.png)

*아래 「검증」 패널: lint · 점자 보존 · 알림 · 골든 대조. 누르면 그 쪽의 줄과 칸(빨간 칸)을 보여 줍니다.*

```bash
cd en/dashboard
npm install        # 처음 한 번
npm run data       # 엔진 결과 → public/data.json
npm run dev        # http://127.0.0.1:5500/
```

## 시험

```bash
cd en && python tests/run_all.py     # 기본 시험 (네트워크 없음)
python -m pytest -m slow            # 불변식 2,000 seed 등
python -m pytest -m ueb_api         # 실제 ueb-api (.env 필요)
```

<!-- stats:start -->
기준: `7ae8ddc`, 2026-12-29 — `python eval/stats.py --write`로 갱신(손으로 고치지 않음)

| 시험 | 수 |
|---|---|
| 기본 `python -m pytest` (네트워크 없음) | 통과 1543, xfail 3, xpass 1, 건너뜀 3 |
| 로컬 엔진 `-m ueb_local` | 건너뜀(엔진 없음 — `.env`의 UEB_BRAILLE_PATH) |
| 시험으로 확인된 규칙 | 178 / 221 |
| 2차 범위 규칙(11장 표, 1차 분모 밖) | 48 / 223 |
| 2차 범위 규칙(7장 상자, 1차 분모 밖) | 36 / 45 |
| 시험 없는 활용 규칙 분류 (`docs/guideline/guideline_status.md`) | A(지금 시험) 0 · B(1차 범위 밖) 25 · C(사람 판단·원칙·번역기 몫) 18 |
| 골든 정답 작성자 대조 | `verified = true` 25 / 27 |
<!-- stats:end -->

숫자는 시험 자료 폴더(`.env`의 `EN_BF_DATA_PATH`)와 `jsonschema`가 있는 환경 기준입니다. 없으면 그 시험은 실패하지 않고 건너뜁니다.

## 지금 상태

| 구분 | 내용 |
|---|---|
| 서식 범위 | Section 1(쪽 · 쪽 번호 · 원본 쪽) · 4(제목) · 8(단순 목록) · 16(각주), 2차: 7(상자, 상자 안 상자 · 딸린 제목 · 캡션 · 색 · 이어짐 주) · 11(표 — 칸 표 · 목록형 · 안내점 · 두 행 열 제목 · 상위 열 제목 · 행 하위 제목 · 빈 행) |
| 원본 쪽 | 인쇄 PDF 대조로 경계 · 번호(로마 숫자 · 건너뜀 · 암시 번호 포함) |
| 지면 | 12~40칸 · 줄 수 설정 (좁은 지면은 1줄에 원본 쪽 번호만 두고 본문 2줄부터) |
| 알리고 넘기는 것 | 그림(`IMAGE_SKIPPED`), 세로 병합 · 본문 병합 · 표 속 표 · 세 행 이상 열 제목 표(`TABLE_SKIPPED`), PDF 없이 DOCX만 들어온 경우, 사용자 정의 영역 글자(`PRIVATE_USE_CHAR`) |
| 하지 않는 것 (1차 범위 밖) | 표제지 · 차례 · 색인 · 기호 목록 쪽 · 전사자 주 쪽 · 분권, 서체(굵게 · 기울임), 아이콘, 줄 번호, 숫자 자릿값 맞춤(표), 표의 합계선 · 대각선 — 범위와 판단 근거는 [guideline_status.md](docs/guideline/guideline_status.md) |
| 선택 기능 | 점역자 주 알림(`[transcriber_notes] mode`, 기본 off — ueb-api 서버 반영 뒤 사용) |
| 남은 것 | [docs/BACKLOG.md](docs/BACKLOG.md) 한 곳에 — 우선순위 · 사용자 확인 대기 · 외부 답 대기 · 해결 이력 |

## 더 보기

| 문서 | 내용 |
|---|---|
| [docs/how_it_works.md](docs/how_it_works.md) | 지금 동작 방식 — 층 구조, 단계별 동작, 결과 항목, 설정, 번역기 · `.env`, 도구 명령, 고칠 곳 |
| [docs/contract/ir_contract.md](docs/contract/ir_contract.md) | IR 모양 · 알림 코드 |
| [docs/history.md](docs/history.md) | 수정 이력 — 날짜별로 바뀐 것과 까닭 |
| [docs/guideline/guideline_status.md](docs/guideline/guideline_status.md) | BANA 규칙별 처리 현황 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 브랜치 · 커밋 규칙 |
| [NOTICE](../NOTICE) | 제삼자 패키지와 라이선스 — 저장소 최상위 `NOTICE` 의 「C. en/」 (extract · ko 와 한 파일) |

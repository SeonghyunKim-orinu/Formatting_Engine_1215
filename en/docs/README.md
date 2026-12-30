# docs/ 색인과 관리 규약

ko/docs/README.md 와 같은 꼴입니다. 서식 규칙의 근거는 `guideline/` 에 두고, 코드·시험이 그것을 가리킵니다.

## 서식 규칙의 근거 (guideline/)

| 문서 | 역할 | 갱신 규칙 |
|---|---|---|
| `guideline/guideline_2016_text.md` | **지침 원문 대조본** (git 에 올리지 않음(BANA 저작물, `en/.gitignore`) — 작업 공간의 원문 폴더에서 이 이름으로 복사해 둔다) — BANA *Braille Formats 2016* 통합본(2020 부록·2024 정오표·업데이트·2026 개정 반영, 원래 이름 `Braille Formats Compile Version.md`). 시험·코드의 「통합본:줄」·「§」가 이 파일을 가리킨다 | 고치지 않는다. 새 개정이 나오면 통째로 바꾸고 `tests/test_guideline_refs.py` 를 돌린다 |
| `guideline/guideline_2016_README.md` | 통합본 안내 (git 에 올리지 않음, 통합본과 함께 복사) — 원본 PDF 목록, 개정 문서, 개정 태그(`[ERRATA-2024]` 등) 읽는 법 | 통합본과 함께 |
| [guideline/rules/](guideline/rules/README.md) | **규칙 노트 (SSOT)** — 22개 장 + 부록 B·C, 규칙 한 줄에 번호(`R01-090`)·지킴 정도·처리 난이도·조항(§). `[V]`/`[x]` 활용, `[N]` 포기 | 규칙 판단을 바꿀 때. 바꾼 뒤 `python docs/guideline/rules/tally.py` |
| [guideline/rules/판단_현황.md](guideline/rules/판단_현황.md) | 장별 활용·포기 집계, 활용 규칙 목록 (tally.py 가 만든다) | 직접 고치지 않는다 |
| [guideline/guideline_status.md](guideline/guideline_status.md) | **지침 조항 구현 현황표 (ko 와 같은 꼴)** — 활용 규칙마다 상태·구현 위치·시험·비고. 옛 `rule_coverage.md`의 A/B/C 분류를 비고로 옮김 | 시험을 더하거나 규칙 판단을 바꾸면 `python corpus/build_rules.py`. 완료 아닌 행의 상태·비고는 손으로 |
| [../corpus/rules.jsonl](../corpus/rules.jsonl) | **규칙 목록 (ko `corpus/rules.jsonl` 과 같은 꼴)** — 규칙 1,964개 한 줄씩: 조항·규칙 문장·통합본 줄 번호·구현 위치·통과한 시험·활용 여부 | `python corpus/build_rules.py` 가 만듦(손으로 고치지 않음) |
| [golden_basis.md](golden_basis.md) · [golden_review.md](golden_review.md) | 골든 정답(`tests/golden/`)의 근거와 검수 | 골든을 추가·검수할 때 |

`tests/test_guideline_refs.py` 가 지키는 것:
- 시험(`@pytest.mark.rule`)·골든이 확인한다는 규칙은 규칙 노트의 **활용** 규칙이다. 코드·설정·평가·문서의 규칙 번호는 규칙 노트에 있다.
- 활용 규칙 수 = `tests/conftest.py` 의 `RULE_TOTAL`(지금 221). `판단_현황.md` 는 규칙 노트로 다시 만든 것과 같다.
- 규칙 노트의 절 링크(`../guideline_2016_text.md#s4-1`)는 통합본에 있는 자리다.
- 「통합본:줄」은 통합본 줄 수 안이고, 앞에 적은 § 는 그 줄 근처에 있다.
- `corpus/rules.jsonl`·`guideline_status.md`는 지금 입력으로 다시 만든 것과 같고, 현황표의 구현 위치(`파일:함수`)·시험(`tests/파일::함수`)은 실재하며 합계가 맞다(ko `test_guideline_status_refs`와 같은 검사).

## 그 밖의 문서

| 문서 | 역할 |
|---|---|
| [how_it_works.md](how_it_works.md) | **지금 동작 방식** — 층 구조, 단계별 동작, 결과 · 알림, 설정, 번역기 · `.env`, 도구 명령, 고칠 곳, 시험 지도 |
| [history.md](history.md) | **수정 이력** — 날짜별로 바뀐 것과 까닭(결정한 사람, 커밋 해시) |
| [release_notes.md](release_notes.md) | **릴리스 노트 (초안)** — 첫 `en/v*` 태그에 붙일 변경 요약 · 서식 범위 · 알려진 한계 |
| [BACKLOG.md](BACKLOG.md) | **살아있는 단일 백로그** — 우선순위 · 사용자 확인 대기 · 미해결 · 해결 이력 (ko 와 같은 규약) |
| [contract/ir_contract.md](contract/ir_contract.md) | IR 계약 — 필드 · 필드 사이 제약 · 글 속 표지 · 주고받기 (ko 와 같은 자리) |
| [contract/ir_schema.json](contract/ir_schema.json) · [contract/ir_example.json](contract/ir_example.json) | IR JSON 스키마(`python -m en_braille_formats.ir.schema`로 생성) · 전 노드 예시 — IR 데이터클래스를 바꿀 때 (`tests/test_schema.py`) |
| [integration_design.md](integration_design.md) | 플랫폼 연동 설계 (12-24 공개 계약 `parse_file` · `format_ir` 로 갱신, 열린 질문 Q-1~Q-16) |
| [expert_questions.md](expert_questions.md) | 점역 전문가 질문 (답을 기다리는 것은 BACKLOG 「미해결」) |

`docs/_work/`는 끝난 점검 기록과 옛 문서(옛 README 전문 · 코드 줄 단위 설명 · 기능 명세 · 결정 표 · 변경 기록)를 두는 곳으로, ko 와 같이 git 에 올리지 않습니다(`en/.gitignore`). 12-28까지의 내용은 git 기록(`f47d270`)에도 있습니다.

## 규약

- 백로그는 [BACKLOG.md](BACKLOG.md) 한 곳에만 — 다른 문서에 미해결 목록을 만들지 않는다(ko 와 같음).
- 동작을 바꾸면 [how_it_works.md](how_it_works.md)를 고치고 [history.md](history.md) 맨 위에 한 줄을 더한다. 그 밖의 작업 기록 문서는 새로 만들지 않는다(필요하면 `docs/_work/`).
- BRF가 바뀌지 않아야 하는 고침(리팩터링·문서·알림만)은 `python eval/audit.py brf --save` → 고친 뒤 `--diff`로 같은지 확인한다(ko `eval/audit.py` 와 같은 절차).
- 공개 계약은 `en_braille_formats/__init__.py` 의 `parse_file`·`format_ir`(ko 와 같은 모양). 바꾸면 버전(`en/vX.Y.Z`)을 올린다.
- 코드·시험이 경로로 가리키는 문서(guideline/·../corpus/)는 옮기거나 이름을 바꾸면 그 참조도 함께 고친다.
- 지침 원문(통합본)은 BANA 저작물이라 git 에 올리지 않는다(`en/.gitignore`). 통합본이 없으면 그것을 읽는 시험은 건너뛰고, `corpus/build_rules.py`는 멈춘다.

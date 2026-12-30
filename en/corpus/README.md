# BANA Braille Formats 2016 규칙 코퍼스

ko 의 `corpus/`(점자 도서 제작 지침 2025 파싱 코퍼스)와 같은 꼴로 만든 영어 서식 지침 규칙 목록입니다(12-24).
두 엔진이 같은 열쇠로 규칙을 찾고, 구현·시험과 이어 볼 수 있게 하려는 것입니다.

| 파일 | 레코드 단위 | 개수 | 만드는 법 |
|---|---|---|---|
| `rules.jsonl` | 규칙 1개 (규칙 노트 `docs/guideline/rules/NN_*.md`의 한 줄) | 1,964 (활용 221) | `python corpus/build_rules.py` |
| `../docs/guideline/guideline_status.md` | 활용 규칙 1개 = 표 한 행 (상태·구현 위치·시험·비고) | 221 | 같은 명령 (완료 아닌 행의 상태·비고는 손으로) |

## rules.jsonl 필드

ko `rules.jsonl`의 열쇠를 그대로 씁니다. 값이 없는 열쇠도 두어 두 코퍼스를 같은 코드로 읽을 수 있게 했습니다.

| 열쇠 | ko 와 같음 | 영어에서 채우는 값 |
|---|---|---|
| `id` | 같음 | 규칙 노트 번호 `R01-013` (ko 는 `g2025-…`) |
| `doc` | 같음 | `bana_braille_formats_2016` |
| `section` · `citation` | 같음 | 규칙 노트의 절 제목, 조항 `§1.1.11` → chapter 1 · section 1 · item "11" |
| `rule` | 같음 | 규칙 노트의 한국어 규칙 문장 |
| `source_text` | 같음 | **늘 null** — BANA 원문은 싣지 않습니다. 원문은 `provenance.text_line`(통합본 줄)로 찾습니다 |
| `source_page` · `values` · `symbols` · `parent_rule` | 같음 | 아직 비움 (null · {} · []) |
| `examples` | 같음 | 이 규칙을 담은 골든 정답 (`tests/golden/*.toml` 이름) |
| `tags` | 같음 | 〔필수/선택/판단〕〔자동/반자동/수동〕〔20xx 개정〕 |
| `automatable` | 같음 | 자동 true · 수동 false · 반자동 null |
| `impl_ref` | 같음 | 엔진 코드에서 규칙 번호 주석이 든 `파일:함수` (ko 는 태그로 짐작한 값) |
| `verified_by` | 같음 | 이 규칙을 표시하고 **통과한** 시험 `tests/파일::함수` (ko 는 짐작한 값) |
| `provenance` | 같음 | 규칙 노트 파일·줄, 통합본 줄(`text_line` = 「통합본:줄」, 맞추지 못하면 null — 억지로 맞추지 않음), `text_matched` |
| `level` · `decision` · `active` | 영어만 | 지킴 정도, 활용/포기, 엔진 범위 활용 규칙인가 |

## 스키마

`corpus/schema.json` — ko `corpus/schema.json`의 `rules.jsonl` 꼴(같은 `$defs`)에 en 필드(`level`·`decision`·`active`)를 더하고, ID 꼴(`R01-092`·`RC-084`)과 `doc`·`source_text`(늘 null)를 en 에 맞춘 것. 시험 `tests/test_corpus_schema.py`.

## 확인

- `tests/test_guideline_refs.py` — 두 파일이 지금 입력으로 다시 만든 것과 같은지, 현황표의 구현·시험이 실재하는지.
- `python eval/rule_coverage.py` — 시험을 실제로 돌려 현황표의 완료 행과 맞는지.

규칙 문장은 팀이 쓴 한국어 요약입니다. BANA 원문 사본(`docs/guideline/guideline_2016_text.md`)은 git 에 올리지 않습니다(`en/.gitignore`). 다시 만들 때는 작업 공간 원문 폴더에서 복사해 둡니다.

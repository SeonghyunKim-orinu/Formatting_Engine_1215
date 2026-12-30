# IR 계약 — en_braille_formats

ko 의 `docs/contract/ir_contract.md` 와 같은 자리입니다(12-24). 원고를 읽는 쪽(`parse_file`, 또는 플랫폼이 직접 만든 IR)과
서식 엔진(`format_ir`) 사이의 약속입니다.

- JSON 스키마: [ir_schema.json](ir_schema.json) — `python -m en_braille_formats.ir.schema` 가 만듭니다(손으로 고치지 않음).
- 전 노드 예시: [ir_example.json](ir_example.json).
- 검사: `ir.validate` 가 잘못된 곳을 **모두 모아** `IRError`(`ValueError`, `reasons`에 위치와 이유)로 거부합니다. 스키마는 필드 하나의
  형·값 목록만 담고, 아래 「필드 사이 제약」은 `ir.validate`만 봅니다(`tests/test_schema.py`).

## 1. 모양

```json
{"meta": {"language": "en", "title": "…", "running_head": null},
 "body": [ {"type": "page", …}, {"type": "para", …}, … ],
 "alerts": [ {"code": "PAGE_COUNT_MISMATCH", "where": "원본 쪽 16", "rules": ["R01-092"], "message": "…"} ]}
```

| 열쇠 | 누가 채우나 | 뜻 |
|---|---|---|
| `meta` | 원고 읽기 (선택) | `language`(기본 `en`), `title`(서명 줄·running head 바탕, R01-064), `running_head`(R01-070), `technical`(기술 자료인가, 기본 false — 화살표·도형 점역자 주를 둘지, 12-29) |
| `body` | 원고 읽기 (필수) | 노드 목록. 인쇄 순서대로 |
| `alerts` | `parse_file`·`read` (선택) | 원고를 읽다 생긴 알림. `format_ir`가 결과의 `findings`·`asks`로 옮김 |

ko IR 의 `front`·`back`·`engine`(엔진 기록)·`asks` 답하기는 영어 IR 에 아직 없습니다. 모르는 열쇠는 무시합니다.

## 2. 노드

| type | 필드 (굵게 = 필수) | 뜻 · 근거 |
|---|---|---|
| `page` | `n`, `kind`(normal·combined·facing·unnumbered), `last`, `implied` | 원본(인쇄) 쪽의 시작. 쪽 바뀜 표시와 점자 쪽 1·25줄 오른쪽의 인쇄 쪽 번호(R01-095~119) |
| `para` | **`text`**, `style`(indented 3-1 · blocked 1-1), `cont`, `join`(space·none) | 단락(R01-079·080). `cont`는 앞 원본 쪽에서 이어지는 뒷부분(R01-091) |
| `heading` | **`text`**, `level`(1 가운데 · 2 cell-5 · 3 cell-7) | 제목(Section 4). 4 이상은 설정의 가장 깊은 제목 |
| `list` | **`items`**: [{**`text`**, `level`}] | 단순 목록(R08). `level` 2 이상은 1단계로 내고 `NESTED_LIST` |
| `footnote` | **`mark`**, **`text`** | 각주. 단락이 여럿이면 `text` 안 `\n`. 원본 쪽 끝에 구분선과 함께(R16-012~015·021) |
| `break` | **`kind`**(context·termination), `symbol` | 문맥 전환(기호 없으면 빈 줄, R01-084~086) · 종결선(R01-028) |
| `table` | `rows`(행마다 칸 글, 2행·2칸 이상), `header_rows`(0~2), `spans`(복합 표: rows와 같은 모양, 첫 행만 1보다 큰 값 · 가려진 칸 0, header_rows 2일 때만) | 칸 표나 목록형으로 놓음(11장, 12-24 · 12-29: 두 행 열 제목, 상위 열 제목 §11.4.3, 행 하위 제목 §11.5.1 b, 빈 행 §11.5.4). `rows`가 없으면 놓지 않고 `TABLE_SKIPPED`(질문) |
| `image` | (그대로) | 1차 범위 밖 — 놓지 않고 `IMAGE_SKIPPED`(확인할 곳) |
| `box` | **`children`**: [노드…], `title`, `title_level`, `caption`, `color`, `note` | 상자(7장, 12-29). 위·아래 상자선 ⠶·⠛을 쪽 너비로 긋고 그 사이에 자식 노드를 놓음(R07-003·014·015). 상자를 품은 바깥 상자는 ⠿(R07-040). `title`은 딸린 제목(제목 서식 `title_level`, 위 상자선 바로 위에 빈 줄 없이 — R07-009·R04-019), `caption`은 캡션·출처(아래 상자선 바로 아래 5-5), `color`는 상자 색(문서의 상자 색이 다를 때만 여는 상자선 앞 전사자 주 — R07-036~038), `note`는 상자 앞 전사자 주(7-5, §7.4.1 c·d). ko 의 `title_pos`는 받기만 하고 제목은 늘 위에 둠 |

글 값(`text`·`n`·`mark` 등)은 비어 있지 않은 글이어야 합니다. 보이지 않는 글자(폭 없는 빈칸·소프트 하이픈 등)만 있어도 빈 글로 봅니다.
`n`·`last`는 숫자로 줘도 글로 바꿉니다.

## 3. 필드 사이 제약 (`ir.validate`만 봄)

- `page`: `kind`가 unnumbered 가 아니면 `n` 필수, combined·facing 이면 `last` 필수. 로마 숫자와 아라비아 숫자 쪽은 결합하지 않음(R01-115).
- `para.cont`: 순서가 「단락 → (각주…) → `page` → cont 단락」이어야 하고 `join`이 있어야 함. 인쇄 한 쪽 넘는 상자가 본문을 끊으면 「단락 → (`page`) → `box` → `page` → cont 단락」도 되며, 엔진이 이어짐 전사자 주 둘을 넣음(§7.3.6·§3.3.3, R07-022·023).
- 수식 구간 `\(` … `\)`의 짝: 단락은 원본 쪽에서 나뉜 조각을 이은 글로 봅니다(쪽 경계가 수식 안이어도 됨).
- `box`: `children`이 비어 있지 않아야 하고 `page` 말고 내용이 있어야 함. 상자 안 상자는 2단계까지(`ir.BOX_DEPTH`, R07-040).
  자식 맨 앞·맨 뒤의 `page`는 상자 밖(앞·뒤)으로 뺍니다. 안에 놓을 블록이 없으면(그림뿐 등) 상자선을 긋지 않습니다.

## 4. 글 속 표지

| 표지 | 뜻 |
|---|---|
| `\(` … `\)` | 수식(LaTeX) 구간 — 번역기에 그대로 보내고, 설정 `translate.math_mode`(nemeth·ueb_technical)를 따름 |
| `\\(` `\\)` | 원문 글자 `\(` `\)` (수식 아님). 번역기에 보낼 때 되돌림 |
| `\n` (footnote) | 각주 단락 나눔 |
| 소프트 하이픈(U+00AD) | 원고의 음절 나눔 자리 — 긴 낱말을 나눌 때 먼저 씀(§1.10.1) |

## 5. 주고받기

1. `parse_file(바이트, 이름, pdf=…)` → `{"ir", "warnings"}`. 플랫폼이 IR 을 직접 만들면 건너뜁니다.
2. `format_ir(ir, translator)` → `{ir, pages, brf, asks, findings, engine_errors, version, lint, preserve_problems, translator_version, transcriber_notes, special_symbols}`.
   돌려받은 `ir`은 보낸 IR 의 사본입니다(엔진 기록을 더하지 않음 — ko 와 다름).
   ko 와 같은 키는 `ir · pages · brf · asks · findings · engine_errors · version`이고, **en 만 더한 키**는 셋입니다 —
   `lint`(서식 규칙 위반 목록, 엔진 결과의 자기 검사), `preserve_problems`(블록 점자를 한 칸이라도 잃었는지), `translator_version`(점역한 번역기 판), `transcriber_notes`(ueb-api 점역자 주 알림에 `where`·`block`을 붙인 것)·`special_symbols`(기호 목록 — `kind`·`print`·`braille`·`clause`·`requirement`·`count`·`first`) — 설정 `transcriber_notes.mode`가 `off`(기본)이거나 번역기가 알려 주지 않으면 빈 목록 (12-29).
   더한 키라 ko 계약을 깨지 않으며, ko 의 `volumes`(분권)는 en 에 없습니다(분권은 1차 범위 밖).
3. `asks`(사람이 정할 질문)에 답하는 길은 아직 없습니다. 사람이 원고나 IR 을 고쳐 다시 보냅니다.

알림 코드는 `alerts.py`에 정한 16종뿐입니다 — findings: FORCED_SPLIT · CUT_UNSURE · PARA_ONLY_MAPPING · PAGE_SPLIT_WORD ·
HEADING_AS_PARA · NESTED_LIST · FOOTNOTE_PLACED · IMAGE_SKIPPED · PAGE_LABEL_CHANGED · TABLE_REFORMATTED, asks: TABLE_SKIPPED · PAGE_COUNT_MISMATCH ·
BLOCK_TO_INDENTED · RUNNING_HEAD_TOO_LONG · MATH_UNREAD · PRIVATE_USE_CHAR(12-29 W46). 각 알림은 `{code, where, rules, message}`이고 `where`는
`블록 i`(IR body 번호) · `쪽 p 줄 l` · `원본 쪽 n` · `문서 전체` · `표제` · `running head`(meta 글, PRIVATE_USE_CHAR만) 중 하나입니다.

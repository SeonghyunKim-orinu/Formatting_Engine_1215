# 서식 엔진 코드 읽기 — 동작 원리와 구조

이 문서는 `en_braille_formats`의 코드를 **데이터가 흘러가는 순서대로** 한 줄씩 따라가며 설명합니다.
처음 기준은 2026-12-16 `feature/rule-tests`이고, **2026-12-22 `develop`(`e03171c`) 코드에 맞춰 줄 번호와 바뀐 곳을 고쳤습니다.**
줄 번호를 누르면 해당 코드로 갑니다. 코드가 바뀌면 줄 번호가 어긋날 수 있습니다.

- 엔진 코드는 모듈 29개(`__init__.py` 빼고, `layout/paginator/` 12개 포함) 5,357줄과 설정 파일 하나(`config/standard.toml`)입니다.
- 기능별로 입력·출력·근거 규칙·알림·시험을 모은 명세는 [feature_spec.md](feature_spec.md)에 있습니다. 이 문서는 코드를 따라 읽는 길잡이입니다.
- 무엇을 만드는지는 [README](../README.md)에, 왜 그렇게 정했는지는 [decisions.md](decisions.md)에 있습니다.

---

## 0. 한눈에 보기

### 0.1 엔진이 하는 일

```text
원고.docx ─┐                              ① 점역        ② 블록 목록      ③ 쪽 채우기 ⇄ ④ 줄 만들기
           ├ parse_file ▶ IR(dict) ─ format_ir ──────────────────────────────────────────────────────▶
인쇄.pdf ──┘  (document,      │      (ueb)        (paginator.       (paginator.fill ⇄ lines.make_line)
               pdfpages)      │                    build_blocks)
                              │      ⑤ 쪽 틀(frame) ▶ ⑥ 검사(preserve, lint) ▶ BRF 문자열 + 알림
```

엔진은 **점역을 하지 않습니다.** 글자 → 점자는 번역기(ueb-api 또는 그 대역)가 하고, 엔진은 받은 점자를 **줄 · 쪽에 배치**만 합니다.

엔진이 스스로 만드는 점자는 아래뿐입니다.
- 쪽 번호
- 쪽 바뀜 표시(`⠤` 줄)
- 각주 구분선
- 종결선
- 권 끝 문구
- 나눈 꼴의 `⠤`

### 0.2 층 구조 — 아래 층만 import

모듈은 **역할별 폴더**(`common` 공통 기반 · `model` 원고 모델 · `translate` 점역 · `layout` 서식 · `reader` 원고 읽기 · `check` 검사)에 있고(12-16),
모듈마다 **층**(의존 순서)이 따로 있습니다. 폴더는 「무슨 일을 하나」, 층은 「누구를 import해도 되나」입니다.

| 층 | 모듈 | 한 줄 요약 |
|---|---|---|
| 0 | [common/brf.py](../src/en_braille_formats/common/brf.py) | 유니코드 점자 ↔ BRF(ASCII) 문자표 |
| 0 | [common/alerts.py](../src/en_braille_formats/common/alerts.py) | 알림 14종(findings · asks)을 담는 그릇 — 2차 기획서 12종 + `MATH_UNREAD`(12-17) + `PAGE_LABEL_CHANGED`(12-21) |
| 0 | [common/config.py](../src/en_braille_formats/common/config.py) | `standard.toml`을 읽어 칸 수 · 줄 수 · 블록 서식 · 빈 줄 규칙을 돌려줌 |
| 1 | [model/ir.py](../src/en_braille_formats/model/ir.py) | IR(중간 표현) 노드 정의와 검증기 |
| 1 | [layout/numbers.py](../src/en_braille_formats/layout/numbers.py) | 원본 쪽 번호 · 점자 쪽 번호를 점자 글자로 |
| 1 | [translate/translators.py](../src/en_braille_formats/translate/translators.py) | 번역기 약속(Protocol)과 3가지 번역기 |
| 2 | [translate/ueb.py](../src/en_braille_formats/translate/ueb.py) | IR을 블록 단위로 점역 (`translate_blocks`) |
| 2 | [layout/lines.py](../src/en_braille_formats/layout/lines.py) | **줄 만들기** — 점자 글에서 한 줄을 잘라 냄 |
| 3 | [layout/paginator/](../src/en_braille_formats/layout/paginator/) | **쪽 채우기** — 블록을 25줄 쪽에 차례로 놓음 (엔진의 심장) |
| 3 | [layout/frame.py](../src/en_braille_formats/layout/frame.py) | **쪽 틀** — 1줄 · 25줄 오른쪽 끝에 번호, running head |
| 4 | [reader/document.py](../src/en_braille_formats/reader/document.py) | DOCX → IR |
| 4 | [reader/pdfpages.py](../src/en_braille_formats/reader/pdfpages.py) | 인쇄 PDF와 대조해 원본 쪽 경계를 IR에 넣음 |
| 4 | [check/lint.py](../src/en_braille_formats/check/lint.py) | 결과 서식 검사 (칸 수, 쪽 번호 자리, 제목 규칙) |
| 4 | [check/preserve.py](../src/en_braille_formats/check/preserve.py) | **점자 보존 검사** — 번역기 점자를 한 칸도 잃지 않았는지 |
| 4 | [check/trace.py](../src/en_braille_formats/check/trace.py) | 결과 칸 → 원문 낱말 대응 기록 (`format_ir(trace=True)`, 확인 대시보드용, 12-18) |
| 4 | [check/unformat.py](../src/en_braille_formats/check/unformat.py) · [check/roundtrip.py](../src/en_braille_formats/check/roundtrip.py) | 서식 걷어내기와 왕복 비교 (검증 스크립트용, 12-21, **동결**) |
| 5 | [api.py](../src/en_braille_formats/api.py) | 공개 함수 `parse_file`, `format_ir` |

**왜 층을 나누는가:**
- 줄 만들기(`lines`)는 쪽을 모릅니다. 「그 줄에 쓸 수 있는 칸 수」만 받습니다.
- 쪽 채우기(`paginator`)는 번역기를 모릅니다. 점자만 받습니다.
- 그래서 한 곳을 고쳐도 다른 곳이 흔들리지 않습니다.
- 이 규칙은 [tests/test_boundary.py](../tests/test_boundary.py)가 시험으로 지킵니다.

### 0.3 작은 예시로 한 번 따라가기

아래 IR을 사전 번역기로 돌렸을 때 단계마다 실제로 나온 값입니다(점자는 읽기 쉽게 BRF로 적음).

```text
입력 IR body: page 1 · para "One." · heading(2) "Head" · footnote "*Note." · list[Item a, Item b] · page 2 · para(blocked) "Two."

① IR 검증      Page, Para, Heading, Footnote, List, Page, Para
② 점역         {1: ['\E4'], 2: [',HEAD'], 3: ['99,NOTE4'], 4: [',ITEM A', ',ITEM B'], 6: ['\O4']}
③ 블록 목록    PageMark(1) · para_indented · heading_cell5 · footnote · list_item · list_item · PageMark(2) · para_blocked
④ 쪽 채우기    1 para_indented |  \E4|              ← 3칸에서 시작 (들여쓴 단락 3-1)
               2 blank         ||                   ← cell-5 제목 앞 빈 줄
               3 heading_cell5 |    ,HEAD|          ← 5칸
               4 list_item     |,ITEM A|            ← cell-5 제목 → 목록 사이는 「없음」 조합
               5 list_item     |,ITEM B|
               6 blank         ||                   ← 목록 뒤 빈 줄
               7 separator     |"333333|            ← 원본 쪽 1이 끝나기 전에 각주
               8 footnote      |99,NOTE4|
               9 indicator     |-----…-----#B|      ← 쪽 바뀜 표시 + 새 원본 쪽 번호
              10 blank         ||                   ← 블록 단락 앞 빈 줄 (표시 뒤)
              11 para_blocked  |\O4|                ← 1칸
              12 blank         ||
              13 end_statement |   @.<,5D ( ,VOLUME #A@.>|   ← 권 끝 문구
⑤ 쪽 틀        1줄: "  \E4 … #A"  (오른쪽 끝에 원본 쪽 번호)   25줄: "… #A" (점자 쪽 번호)
⑥ 검사         lint [] · 보존 통과 · findings [FOOTNOTE_PLACED]
⑦ BRF          '  \E4     …   #A\r\n\r\n    ,HEAD\r\n…'  (줄 끝 CRLF, 쪽 끝 FF)
```

이 흐름을 아래에서 모듈마다 줄 단위로 풉니다. 읽는 순서는 **0층 → 5층**이고, 마지막에 `api.format_ir`로 다시 모아 봅니다.

---

## 1. 바탕 (층 0)

### 1.1 [common/brf.py](../src/en_braille_formats/common/brf.py) — 점자 문자표

| 줄 | 하는 일 |
|---|---|
| [9](../src/en_braille_formats/common/brf.py#L9) | `NABASCII`: 64글자 문자열. **i번째 글자 = 유니코드 U+2800+i 점자**입니다. U+2800 다음 숫자의 비트가 점 1~6이므로(점1=1, 점2=2, 점3=4 …), 예를 들어 `A`(1번째)는 U+2801 = 점 1입니다 |
| [10-11](../src/en_braille_formats/common/brf.py#L10-L11) | 그 문자열로 양방향 사전 두 개를 만듦 (`_TO_UNI`, `_TO_BRF`) |
| [12](../src/en_braille_formats/common/brf.py#L12) | `BLANK = "⠀"` — 점자 빈칸. **엔진 안의 빈칸은 언제나 이 글자**입니다(보통 빈칸 U+0020 아님) |
| [26-31](../src/en_braille_formats/common/brf.py#L26-L31) | `to_unicode(brf)`: BRF 글을 대문자로 바꿔 한 글자씩 사전에서 찾음. 없는 글자면 `BrfError` |
| [34-45](../src/en_braille_formats/common/brf.py#L34-L45) | `to_brf(uni)`: 반대 방향. 보통 빈칸은 그대로 두고, 점 7·8이 있는 점자처럼 표에 없는 글자는 오류 |

시험 코드에서 `U(",head")`처럼 BRF로 점자를 적는 것은 이 함수 덕분입니다. 엔진 결과를 BRF로 바꾸는 것은 마지막 출력(`api.to_brf_text`)에서 **한 번**뿐입니다.

### 1.2 [common/alerts.py](../src/en_braille_formats/common/alerts.py) — 알림

| 줄 | 하는 일 |
|---|---|
| [7-13](../src/en_braille_formats/common/alerts.py#L7-L13) | 허용된 코드 14종. `FINDINGS` 9종(규칙대로 했지만 확인할 곳), `ASKS` 5종(사람이 정할 질문). `MATH_UNREAD`는 12-17, `PAGE_LABEL_CHANGED`는 12-21 사용자 결정으로 더함 |
| [16-33](../src/en_braille_formats/common/alerts.py#L16-L33) | `Alert` 하나 = 코드 · 위치 · 규칙 번호 · 설명. `group`은 코드로 findings/asks를 가름. `__post_init__`이 **목록에 없는 코드를 만들면 바로 오류** → 새 코드를 몰래 늘릴 수 없음 |
| [36-60](../src/en_braille_formats/common/alerts.py#L36-L60) | `Alerts`: 알림 목록. `add`로 넣고, `findings()`·`asks()`로 나눠 꺼냄. 엔진 전체가 이 그릇 하나를 돌려 씁니다 |

`engine_errors`는 여기 없습니다. 결과를 만들 수 없을 때 `api`가 문자열 목록으로 직접 돌려줍니다.

### 1.3 [common/config.py](../src/en_braille_formats/common/config.py) + [standard.toml](../config/standard.toml) — 설정

규칙 값(40칸, 25줄, 3-1 등)은 코드에 쓰지 않고 이 설정에서만 읽습니다.

**standard.toml의 모양**

| 절 | 내용 |
|---|---|
| `[page]` | `cells_per_line=40`, `lines_per_page=25`, `running_head=false`, `hyphen_break=false`, `min_blank_before_number=3` |
| `[volume]` | 권 끝 문구 종류(`end_of_volume`/`the_end`, 남은 질문 E-3), 권 번호 |
| `[headings] levels` | 원고 제목 수준 1·2·3 → `heading_center`·`heading_cell5`·`heading_cell7` |
| `[blocks.종류]` | 블록마다 `first`(시작 칸) · `runover`(이월 칸) · `align` · `blank_before` · `blank_after` |
| `[blank_lines] none` | **「없음」 조합** — 두 블록이 이 순서로 붙으면, 서식이 빈 줄을 요구해도 두지 않음 |

**config.py**

| 줄 | 하는 일 |
|---|---|
| [15](../src/en_braille_formats/common/config.py#L15) | 기본 설정 파일 위치 = 패키지 세 단계 위(저장소 맨 위)의 `config/standard.toml` |
| [25-36](../src/en_braille_formats/common/config.py#L25-L36) | `BlockFormat`: TOML의 `[blocks.X]` 한 덩어리. 각주만 `next_para_first/runover`(둘째 단락부터 5-3)를 씀 |
| [39-53](../src/en_braille_formats/common/config.py#L39-L53) | `Config`: 설정 한 벌. `frozen=True`라 만든 뒤 바뀌지 않음 |
| [55-60](../src/en_braille_formats/common/config.py#L55-L60) | `block(kind)`: 블록 종류의 서식. 없으면 `ConfigError` |
| [62-66](../src/en_braille_formats/common/config.py#L62-L66) | `blank_between(prev, nxt)`: **빈 줄 결정의 핵심 두 줄.** ① `(prev, nxt)`가 「없음」 조합이면 False ② 아니면 앞 블록의 `blank_after` **또는** 뒤 블록의 `blank_before`가 참이면 빈 줄 하나. 그래서 둘 다 요구해도 빈 줄은 하나 |
| [68-72](../src/en_braille_formats/common/config.py#L68-L72) | `heading_kind(level)`: 원고 제목 수준 → 서식 종류. 표보다 깊은 수준은 마지막 값(cell-7) |
| [75-100](../src/en_braille_formats/common/config.py#L75-L100) | `_check_overrides`: 덮어쓰기가 설정 파일에 있는 키만 쓰는지 확인(블록 서식은 `BlockFormat`이 아는 키 모두). 모르는 키는 가까운 이름을 붙여, 절 ↔ 값 모양이 다르면 `ConfigError` (12-16) |
| [103-111](../src/en_braille_formats/common/config.py#L103-L111) | `_merge`: `overrides` dict를 TOML 위에 깊게 덮어씀 (시험에서 `{"page": {"cells_per_line": 32}}` 등) |
| [114-124](../src/en_braille_formats/common/config.py#L114-L124) | `load`: TOML을 `tomllib`로 읽고, 덮어쓰기를 확인한 뒤 덮어씀 |
| [125-154](../src/en_braille_formats/common/config.py#L125-L154) | **검증**: 「없음」 조합과 제목 수준에 없는 블록 종류, 권 끝 문구 값, 칸 수 ≥1 · 줄 수 ≥2, 시작 · 이월 칸이 1~칸 수 안인지. 잘못되면 시작 전에 멈춤 |
| [155-167](../src/en_braille_formats/common/config.py#L155-L167) | `Config`로 묶어 돌려줌 |

---

## 2. IR — 원고와 엔진 사이의 약속 (층 1)

### 2.1 [model/ir.py](../src/en_braille_formats/model/ir.py)

IR은 `{"meta": {...}, "body": [노드, …]}` 모양의 dict입니다(한글 엔진과 같은 틀). `body`는 **위에서 아래로 읽는 순서**이고, 원본 쪽 경계도 `page` 노드로 그 사이에 끼어 있습니다.

| 줄 | 노드 | 필드 |
|---|---|---|
| [23-27](../src/en_braille_formats/model/ir.py#L23-L27) | `Meta` | language, title(서명 줄·running head), running_head |
| [31-37](../src/en_braille_formats/model/ir.py#L31-L37) | `Page` | n(인쇄 쪽 번호), kind(normal/combined/facing/unnumbered), last(결합 번호 끝), implied |
| [41-46](../src/en_braille_formats/model/ir.py#L41-L46) | `Para` | text, style(indented 3-1 / blocked 1-1), **cont**(앞 원본 쪽에서 이어지는 뒷부분), **join**(space/none — 낱말 사이인가 낱말 안인가) |
| [50-53](../src/en_braille_formats/model/ir.py#L50-L53) | `Heading` | text, level |
| [57-66](../src/en_braille_formats/model/ir.py#L57-L66) | `ListItem`, `List` | 항목 글과 수준 |
| [70-79](../src/en_braille_formats/model/ir.py#L70-L79) | `Footnote` | mark, text. 단락이 여럿이면 `\n`으로 나눔(`paras`) |
| [83-86](../src/en_braille_formats/model/ir.py#L83-L86) | `Break` | context(문맥 전환, 기호 없으면 빈 줄) / termination(종결선) |
| [90-98](../src/en_braille_formats/model/ir.py#L90-L98) | `Table`, `Image` | 내용은 쓰지 않고 알림만 냄 |

**검증기 `validate(data)`** — [344-366](../src/en_braille_formats/model/ir.py#L344-L366)

1. dict인지, meta가 객체인지, body가 목록인지 봅니다.
2. 노드마다 `_node`를 부릅니다([218-279](../src/en_braille_formats/model/ir.py#L218-L279)). 노드 종류별 검사는 이렇습니다.
   - `page`: kind 값이 맞는지, `n`이 있는지(번호 없는 쪽은 빼고), 결합 번호의 `last`가 있는지 봅니다. **로마 숫자와 아라비아 숫자를 결합하면 거부**합니다([231-232](../src/en_braille_formats/model/ir.py#L231-L232), R01-115).
   - `para`: style 값이 맞는지 봅니다. cont 단락에는 join이 있어야 합니다.
   - `list`: 항목이 하나 이상인지, 항목마다 글이 있는지 봅니다.
3. `_check_cont`([295-307](../src/en_braille_formats/model/ir.py#L295-L307))로 cont 단락이 「단락 → page → cont 단락」 순서인지 봅니다. 사이의 각주는 건너뜁니다.
4. 문제를 **멈추지 않고 모두 모은 뒤** `IRError(reasons)`로 한꺼번에 알립니다. 통과하면 불변 객체 `Document`를 돌려줍니다.

`numbering_system`([285-292](../src/en_braille_formats/model/ir.py#L285-L292))은 쪽 번호가 아라비아 · 로마 · 섞임 중 무엇인지 가립니다. 쪽 결합 판단에 씁니다.

`clean_text`([170-184](../src/en_braille_formats/model/ir.py#L170-L184))는 글 정리입니다(12-17 I1·I2): 보이지 않는 글자(폭 없는 빈칸·비결합자·결합자·BOM·소프트 하이픈)를 지우고 U+00A0을 빈칸으로, `html_entities=True`면 먼저 HTML 엔티티를 풉니다. 리더와 `translate/ueb`가 부르고, IR을 직접 만드는 쪽도 쓸 수 있습니다.

---

## 3. 원고 읽기 — `parse_file` 쪽 (층 4)

`format_ir`만 쓰면 IR을 손으로 줘도 됩니다. `parse_file`은 **진짜 원고에서 IR을 만드는 입구**입니다.

### 3.1 [reader/document.py](../src/en_braille_formats/reader/document.py) — DOCX → IR

DOCX 구조는 한글 엔진의 `extract`가 읽고, 이 모듈은 그 결과를 영어 IR로 조립합니다. 다만 extract가 주지 않는 두 가지(첫 줄 들여쓰기, 목록 여부)는 DOCX XML에서 직접 읽습니다.

| 줄 | 하는 일 |
|---|---|
| [29-30](../src/en_braille_formats/reader/document.py#L29-L30) | extract 기본 위치 = 작업 공간의 한글 엔진 사본(`docs/reference/…`, 읽기 전용) |
| [45-63](../src/en_braille_formats/reader/document.py#L45-L63) | `load_extract`: ① 설치된 패키지 ② 환경 변수 `EN_BF_EXTRACT_PATH` ③ 기본 위치 순으로 찾음. 경로를 `sys.path` 앞에 잠깐 넣어 import하고 바로 뺌. `dont_write_bytecode`로 남의 폴더에 `__pycache__`를 만들지 않음 |
| [67-80](../src/en_braille_formats/reader/document.py#L67-L80) | `ParaInfo`(글 열쇠 · 들여쓰기 · 목록 여부), `DocxInfo`(문단 목록, Word 쪽 수, 문서 제목 속성) |
| [83-85](../src/en_braille_formats/reader/document.py#L83-L85) | `norm_key`: 글자 · 숫자만 소문자로. extract 글과 XML 글을 짝지을 때 씀 |
| [97-154](../src/en_braille_formats/reader/document.py#L97-L154) | `read_docx_info`: DOCX(zip)를 열어 ① `styles.xml`에서 스타일별 들여쓰기 · 목록(`basedOn`으로 상속을 따라감, [113-122](../src/en_braille_formats/reader/document.py#L113-L122)) ② `document.xml`의 문단마다 첫 줄 들여쓰기(firstLine − hanging > 0이면 들여쓴 단락)와 `numPr`(목록) ③ `app.xml`의 쪽 수 ④ `core.xml`의 제목 |
| [158-168](../src/en_braille_formats/reader/document.py#L158-L168) | `_clean`: 먼저 `ir.clean_text`로 보이지 않는 글자(U+200B·200C·200D·FEFF·00AD)를 지우고 U+00A0을 빈칸으로, `html_entities`면 HTML 엔티티도 풂(12-17 I1·I2). 그다음 extract가 붙인 표지를 걷음. 본문 주석 표지 `⁎`는 지우고(인쇄 기호 `*`·`†`는 남음), 글 사이 그림 표지는 빈칸으로. 끝에 `_math_spans`로 extract의 수식 `$LaTeX$`를 IR 수식 구간 `\(…\)`로, 글자 `\$`를 `$`로 되돌림(12-17 M3). 수식 변환 경고는 `_math_alerts`가 `MATH_UNREAD`로 |
| [220-229](../src/en_braille_formats/reader/document.py#L220-L229) | `_note_mark`: 각주 첫 조각에서 표시(숫자 1~3자리 또는 기호)와 글을 나눔 |
| [232-249](../src/en_braille_formats/reader/document.py#L232-L249) | `_table_text`: 표의 칸 글만 모음 (배치는 안 하지만 PDF 대조에 글이 필요) |

**`build_ir`** — [252-370](../src/en_braille_formats/reader/document.py#L252-L370): extract의 `items`를 하나씩 IR 노드로 바꿉니다. 작업 상태는 `_IrBuilder`(`add` → 항목 종류별, `add_text` → 글 문단)가 들고 있습니다(12-17 긴 함수 나누기).

| 줄 | extract 항목 | IR |
|---|---|---|
| [292-299](../src/en_braille_formats/reader/document.py#L292-L299) | (도우미) | `para_info`: 지금 글과 맞는 XML 문단을 앞에서부터 6개 안에서 찾음(글 앞 24자 비교) |
| [312-317](../src/en_braille_formats/reader/document.py#L312-L317) | `page` | 첫 쪽 번호를 기억. PDF가 없을 때만 page 노드로 씀 (Word 렌더 흔적이라 문단 단위) |
| [355-357](../src/en_braille_formats/reader/document.py#L355-L357) | 개요 수준 있는 글 | `heading(level)` |
| [358-362](../src/en_braille_formats/reader/document.py#L358-L362) | 목록 문단 | 이어진 목록 문단을 `list` 하나로 묶음(`open_list`) |
| [363-365](../src/en_braille_formats/reader/document.py#L363-L365) | 가운데 정렬된 기호만 있는 짧은 줄(`* * *`) | `break(context, symbol)` |
| [366-369](../src/en_braille_formats/reader/document.py#L366-L369) | 그 밖의 글 | `para`. 들여쓰기 있으면 indented, 없으면 blocked. XML 짝을 못 찾으면 indented |
| [370](../src/en_braille_formats/reader/document.py#L370) | 글 안의 그림 | 글 뒤에 `image` |
| [320-329](../src/en_braille_formats/reader/document.py#L320-L329) | `footnote` | 같은 주석의 둘째 단락이면 앞 각주 text에 `\n`으로 이어 붙임. 정리하고 나서 빈 각주·빈 둘째 단락은 넣지 않음(12-17 I3) |
| [330-343](../src/en_braille_formats/reader/document.py#L330-L343) | endnote / table / image / box | 단락(빈 미주는 거름, I3) / `table` / `image` / 글상자 안 글은 blocked 단락 |
| [266-270](../src/en_braille_formats/reader/document.py#L266-L270) | (마무리) | 맨 앞에 첫 page 노드. 제목 = 문서 제목 속성, 없으면 첫 수준-1 제목 |

`read_document`([373-381](../src/en_braille_formats/reader/document.py#L373-L381))는 확장자가 `.docx`인지 보고 extract → XML 정보 → `build_ir`를 차례로 부릅니다.

### 3.2 [reader/pdfpages.py](../src/en_braille_formats/reader/pdfpages.py) — 인쇄 PDF로 원본 쪽 경계 찾기

**문제:** DOCX에는 「인쇄했을 때 어디서 쪽이 바뀌는지」가 정확히 없습니다. 그래서 같은 원고의 인쇄 PDF 쪽 글을 원고 글 속에서 찾아 경계를 정합니다.

| 줄 | 하는 일 |
|---|---|
| [24-28](../src/en_braille_formats/reader/pdfpages.py#L24-L28) | 상수: 쪽 번호 줄 모양(숫자 1~4자리 또는 로마 숫자), 새 쪽으로 따라가는 여는 부호, 머리말을 볼 위 · 아래 줄 수(3), 찾을 글 길이(32 · 20 · 14자), 찾기 시작 자리(0 · 12 · 24 · 48 · 96 · 160자 뒤) |
| [31-37](../src/en_braille_formats/reader/pdfpages.py#L31-L37) | `read_pdf_pages`: pypdf(BSD)로 쪽마다 글. PyMuPDF는 AGPL이라 쓰지 않음 |
| [40-42](../src/en_braille_formats/reader/pdfpages.py#L40-L42) | `_key`: 머리말 비교용 — 숫자를 모두 `#`로 (쪽마다 숫자만 다른 인쇄소 꼬리표도 같은 줄로 봄) |
| [45-70](../src/en_braille_formats/reader/pdfpages.py#L45-L70) | `strip_furniture`: ① 쪽마다 위 · 아래 3줄의 `_key`를 셈 ② **60% 이상 쪽에 되풀이되면 머리말 · 꼬리말** ③ 그 줄과, 가장자리의 숫자만 있는 줄(=쪽 번호, 값은 `nums`에 기록)을 걷음 |
| [73-75](../src/en_braille_formats/reader/pdfpages.py#L73-L75) | `_norm`: 글자 · 숫자만 소문자로 (원고와 PDF의 줄바꿈 · 하이픈 · 따옴표 차이를 없앰) |
| [134-156](../src/en_braille_formats/reader/pdfpages.py#L134-L156) | `_segments`·`_stream`: 원고 본문 노드를 정규화 글 하나 `S`로 잇고, **글자마다 (노드 번호, 조각 번호, 원래 글 자리)** 를 `owner`에 기록 → 찾은 자리를 원래 단락 위치로 되돌릴 수 있음 |
| [159-182](../src/en_braille_formats/reader/pdfpages.py#L159-L182) | `_candidates`: 한 쪽 글이 `S`의 어디서 시작할 수 있는지 **후보 여러 개**. 쪽 첫머리뿐 아니라 조금 뒤 글(그림 속 글이 앞에 끼어 있을 수 있어서)로도 찾고, 찾으면 앞으로 같은 글자만큼 넓혀 시작 자리를 추정 |
| [185-208](../src/en_braille_formats/reader/pdfpages.py#L185-L208) | `_chain`: 쪽마다 후보 중 하나씩 골라 **「쪽 번호도 커지고 글 자리도 커지는」 가장 긴 사슬**을 고름(동적 계획법). 길이가 같으면 「앞 쪽 글 길이만큼 떨어진 자리」에 가까운 쪽. 엉뚱한 곳에 같은 글이 있어도 순서가 깨지므로 버려짐 |
| [211-220](../src/en_braille_formats/reader/pdfpages.py#L211-L220) | `_cut`: 새 쪽 첫 글자 자리 → 단락을 자를 자리와 join. 앞이 빈칸이면 `space`, 낱말 안이면 `none`. 여는 따옴표는 새 쪽으로 |

**`place_pages`** — [223-247](../src/en_braille_formats/reader/pdfpages.py#L223-L247) — 단계마다 도우미 함수 `_split_nodes` · `_check_text_layer` · `_find_note_pages` · `_page_starts` · `_page_labels` · `_cut_nodes`(단락은 `_cut_para`) · `_insert_notes`로 나눔(12-17)

| 줄 | 단계 |
|---|---|
| [229-232](../src/en_braille_formats/reader/pdfpages.py#L229-L232) | 머리말을 걷고, 원고의 page 노드는 버림(PDF로 다시 정함). 각주와 본문을 나누고, 각주마다 앞 본문 노드를 기억 |
| [273-283](../src/en_braille_formats/reader/pdfpages.py#L273-L283) | 각주 글을 PDF 쪽 글에서 지우고, 그 각주가 인쇄된 쪽을 기록 (인쇄본은 각주가 쪽 아래에 있어서 본문 찾기를 방해함) |
| [237-238](../src/en_braille_formats/reader/pdfpages.py#L237-L238) | `S`를 만들고 2쪽부터 후보 → 사슬로 쪽마다 시작 자리 |
| [294-299](../src/en_braille_formats/reader/pdfpages.py#L294-L299) | 못 찾은 쪽: `PAGE_COUNT_MISMATCH`로 묻고, 다음 찾은 쪽과 같은 자리로 둠(→ 나중에 결합 번호) |
| [239-241](../src/en_braille_formats/reader/pdfpages.py#L239-L241) | Word 쪽 수와 PDF 쪽 수가 다르면 물음 |
| [305-319](../src/en_braille_formats/reader/pdfpages.py#L305-L319) | **쪽 번호 정하기**: 모든 쪽에 인쇄 번호 → 그대로. 일부만 → 보이는 아라비아 숫자들이 쪽마다 하나씩 늘면 그 셈으로 빈 쪽도 채움(R01-104·105, 12-16). 아니면 첫 page 노드부터 하나씩 |
| [336-342](../src/en_braille_formats/reader/pdfpages.py#L336-L342) | 쪽 경계 자리를 `owner`로 (노드, 조각, 글 자리)로 되돌림 |
| [322-383](../src/en_braille_formats/reader/pdfpages.py#L322-L383) | 새 body 조립. **단락**: 경계가 단락 첫머리면 단락 앞에 page, 중간이면 단락을 잘라 `page` + `cont` 단락. **목록**: 항목 사이에서 나눔. 그 밖: 노드 앞에 page |
| [386-419](../src/en_braille_formats/reader/pdfpages.py#L386-L419) | 각주를 인쇄된 쪽의 끝(다음 page 노드 바로 앞)에 다시 넣음. 못 찾은 각주는 앞 본문 뒤에. `_order_notes`로 같은 자리 각주는 원고 순서 |

---

## 4. 점역 — [translate/translators.py](../src/en_braille_formats/translate/translators.py) (층 1) · [translate/ueb.py](../src/en_braille_formats/translate/ueb.py) (층 2)

번역기(글 → 점자)와 블록 단위 점역(IR → 번역기에 보낼 글 → 노드별 점자)은 두 모듈로 나뉘어 있습니다(12-16).
`ueb`가 `translators`를 쓰고, 반대 방향 import는 없습니다.

### 4.1 번역기 약속과 세 구현 — translators.py

| 줄 | 하는 일 |
|---|---|
| [42-51](../src/en_braille_formats/translate/translators.py#L42-L51) | `Translator` 약속: `translate(texts) → 점자 목록` 하나뿐. 입력끼리 영향을 주지 않아야 함. 엔진은 **어느 번역기인지 묻지 않음** |
| [63-120](../src/en_braille_formats/translate/translators.py#L63-L120) | `GuardedTranslator`·`guarded`: 번역기를 감싸 실패를 `TranslationMissing`(그 글은 못 함)과 `TranslatorError`(그 밖 전부: 번역기 안 예외, 목록이 아니거나 수가 다르거나 글이 아닌 결과) 둘로만 내게 함. 번역기가 아니면 `TypeError`. `format_ir`가 처음에 감쌈(12-16) |
| [127-137](../src/en_braille_formats/translate/translators.py#L127-L137) | `split_sentences`: `. ? !`(뒤 닫는 부호 포함) 다음 빈칸에서만 문장을 나눔 |
| [143-164](../src/en_braille_formats/translate/translators.py#L143-L164) | `normalize`·`_checked`: 빈칸·탭·줄바꿈이 이어진 곳은 `⠀`(U+2800) 하나로, 앞뒤 빈칸은 걷음(12-17 V2·V4). `GuardedTranslator`가 결과마다 6점 점자(U+2800~U+283F)인지, 글이 있는데 빈 점자가 아닌지 확인해 아니면 `TranslatorError`(V1·V3) |
| [167-208](../src/en_braille_formats/translate/translators.py#L167-L208) | `DictTranslator`(시험용): 원문 → 점자 사전. 단락이 통째로 없으면 문장으로 나눠 찾아 `⠀`로 잇고, **하나라도 없으면 `TranslationMissing`**(조용히 넘어가지 않음) |
| [211-280](../src/en_braille_formats/translate/translators.py#L211-L280) | `UebApiTranslator`(운영): `.env`의 주소 · 키로 `POST /api/convert/batch {"texts", "grade": 2}`. 키는 `X-API-Key` 머리글. 실패 · 형식 이상 · 결과 수 불일치는 `TranslatorError`. 오류 문구에 키를 남기지 않음 |
| [295-312](../src/en_braille_formats/translate/translators.py#L295-L312) | `_import_ueb_braille`: 설치본 → 없으면 `.env`의 `UEB_BRAILLE_PATH` 폴더에서 import |
| [315-343](../src/en_braille_formats/translate/translators.py#L315-L343) | `LocalUebTranslator`(1차 개발용): ueb-api 서버와 같은 라이브러리 함수(`text_to_braille`, grade 2)로 점역 |
| [374-385](../src/en_braille_formats/translate/translators.py#L374-L385) | `load_env`: `.env`에서 **정해진 이름만** 환경 변수로 (이미 있으면 그대로, 값은 출력하지 않음) |

### 4.2 `translate_blocks` — IR을 블록 단위로 점역 — ueb.py ([87-120](../src/en_braille_formats/translate/ueb.py#L87-L120))

계획 만들기는 `_plan_requests`, 결과 담기는 `_apply_para` · `_apply_cont`로 나눴습니다(12-17).

원칙은 이렇습니다(2차 기획서 4.1).
- 블록 하나가 점역 단위 하나입니다. 블록끼리 이어서 보내지 않습니다.
- 모든 입력을 한 번의 batch로 보냅니다.

| 줄 | 하는 일 |
|---|---|
| [17-36](../src/en_braille_formats/translate/ueb.py#L17-L36) | 결과 그릇: `Translated`(노드 번호, 단위별 점자 `units`), `Translation`(노드별 결과, 제목 · running head 점자, 알림) |
| [39-43](../src/en_braille_formats/translate/ueb.py#L39-L43) | 각주는 `표시 + 첫 단락`, 둘째 단락부터 따로 보냄 ([확인 필요] 기본값) |
| [324-327](../src/en_braille_formats/translate/ueb.py#L324-L327) | `ask(s)`: 보낼 글을 `texts`에 쌓고 그 번호를 돌려줌 |
| [314-357](../src/en_braille_formats/translate/ueb.py#L314-L357) | **계획 세우기**: 노드마다 무엇을 보낼지 `plan`에 적음. 단락 → 단락 통째(문장 대응을 켜면 문장도 따로), 제목 → 1개, 목록 → 항목마다, 각주 → 단락마다, 기호 있는 문맥 전환 → 기호 |
| [332-342](../src/en_braille_formats/translate/ueb.py#L332-L342) | **cont 단락(쪽 사이에서 나뉜 문단)**: 앞부분+뒷부분을 **이어서 한 번**, 앞부분만, 뒷부분만 — 세 개를 보냄. 이어서 점역해야 문장 한가운데의 축약이 원래대로 나오기 때문 |
| [355-356](../src/en_braille_formats/translate/ueb.py#L355-L356) | 제목(서명 줄) · running head 글도 함께 |
| [101-104](../src/en_braille_formats/translate/ueb.py#L101-L104) | **번역기를 딱 한 번 부름**. 결과 수가 다르면 오류 |
| [209-240](../src/en_braille_formats/translate/ueb.py#L209-L240) | 번역기에 보내기 직전 `_prepare`: 모든 글을 `ir.clean_text`로 정리(보이지 않는 글자, 12-17 I1 — IR을 직접 만든 경우도) → 수식 구간이 든 글(12-17 M1·M2)은 `_escape_money`가 구간 밖 `$`를 `\$`로(ueb가 수식 옆 `$5 … $10`을 수식으로 짝짓지 않게) → IR의 원문 글자 `\\(`를 `\(`로 되돌림(N2). IR 글은 그대로. 보낸 글과 결과의 쌍(`sources`)이 긴 낱말 나누기에 쓰임. `_soft_hyphen_syllables`는 원고 소프트 하이픈 자리를 음절 후보로 모음(N6, §1.10.1). `_ask_translator`는 nemeth면 한 번에, ueb_technical이면 수식 든 글만 `math_mode`를 붙여 따로 보냄 |
| [109-112](../src/en_braille_formats/translate/ueb.py#L109-L112) | 보통 노드: 결과를 `units`로 |
| [156-206](../src/en_braille_formats/translate/ueb.py#L156-L206) | 원고 글자 `\(`를 ueb가 수식으로 읽게 되는 블록(ueb처럼 앞에서부터 짝을 셈, 나뉜 단락은 이은 글로)은 `MATH_UNREAD`(12-17 N2) |
| [360-369](../src/en_braille_formats/translate/ueb.py#L360-L369) | 문장 대응을 켰으면 「문장별 결과를 이은 것 = 단락 통째 결과」인지 비교, 다르면 `PARA_ONLY_MAPPING`(E-2) |
| [440-501](../src/en_braille_formats/translate/ueb.py#L440-L501) | cont 단락: 이어서 점역한 결과(`whole`)를 **어디서 자를지** `_find_cut`([55-63](../src/en_braille_formats/translate/ueb.py#L55-L63))으로 찾음 — 앞 조각이 앞에, 뒤 조각이 뒤에 그대로 있으면 확실. 못 찾으면 원문 길이 비율로 가장 가까운 빈칸에서 자르고 `CUT_UNSURE`. 낱말 안에서 나뉘었으면(join=none) 앞 조각 끝에 `⠤`, 컴퓨터 주소면 `⠐`(`_print_address`, GTM 17.2, 12-17 N5) + `PAGE_SPLIT_WORD`(E-1 기본값). 쪽 경계가 수식 안이면 조각에 모자란 `\(` `\)`를 붙여 보내고(`_math_cut_state`) 붙인 지시자 점자를 걷으며(`_unwrap`), 수식을 닫지 않고 ⠤도 넣지 않음(UPDATE-2024 #3, N1). 앞 단락의 units를 앞 조각으로 바꾸고, cont 단락은 뒤 조각 |

---

## 5. 줄 만들기 — [layout/lines.py](../src/en_braille_formats/layout/lines.py) (층 2)

쪽 채우기가 「이 줄은 n칸에서 시작해 w칸까지 쓸 수 있다」고 주면, **남은 점자 글에서 한 줄을 잘라** 돌려줍니다. 쪽 · 줄 번호는 모릅니다.

| 줄 | 하는 일 |
|---|---|
| [15-23](../src/en_braille_formats/layout/lines.py#L15-L23) | `Split`: 긴 낱말을 나눈 기록 — 원래 낱말, 윗조각(끝 `⠤`), 아랫조각, 강제 분할 여부와 그 까닭(`note`, `FORCED_SPLIT` 설명). 점자 보존 검사가 이것으로 되돌림 |
| [26-39](../src/en_braille_formats/layout/lines.py#L26-L39) | `Line`: `text`(시작 칸 앞 빈칸 포함한 줄), `rest`(다음 줄로 넘길 글), **`joiner`**(줄을 바꾸며 빠진 글자 — 빈칸에서 바꿨으면 `⠀`), `split` |
| [42-46](../src/en_braille_formats/layout/lines.py#L42-L46) | 상수: 빗금 `⠸⠌`, 하이픈 `⠤`, 줄표 앞 칸 `⠠`, 낱말 첫머리 표시(빈칸 · 여는 따옴표 · 여는 괄호 · `⠠`) |
| [47-174](../src/en_braille_formats/layout/lines.py#L47-L174) | 수식 구간과 컴퓨터 주소(12-17 M4·U1): Nemeth switch `⠸⠩`·`⠸⠱`, 비교 기호 목록, 줄 이음 `⠐`, 주소 표시·나눌 자리; `_nemeth_regions`·`_address_tokens`·`_respect_regions`가 줄 바꿀 자리를 거르고, `_address_split`(`/ @ \ _ -` 뒤 + `⠐`)·`_math_cut`(칸 경계, `FORCED_SPLIT`)이 넘치는 구간을 나눔 |
| [177-189](../src/en_braille_formats/layout/lines.py#L177-L189) | `_break_points`: 줄을 바꿀 수 있는 자리 모두. ① **빈칸**(빈칸 글자는 빠짐) ② **빗금 뒤** ③ `hyphen_break`가 켜졌을 때만 **하이픈 뒤** — 단 앞이 낱말 첫머리면 com 약자(`⠤`)라 제외(G7), 하이픈이 이어지면(줄표) 제외 |
| [206-207](../src/en_braille_formats/layout/lines.py#L206-L207) | 시작 칸이 범위를 벗어나면 오류 |
| [208-210](../src/en_braille_formats/layout/lines.py#L208-L210) | 앞 빈칸을 걷고, 시작 칸 앞 빈칸(`pad`)과 내용에 쓸 칸 수(`cap`)를 계산 |
| [211-212](../src/en_braille_formats/layout/lines.py#L211-L212) | 남은 글이 다 들어가면 그대로 한 줄 |
| [213-219](../src/en_braille_formats/layout/lines.py#L213-L219) | 아니면 바꿀 수 있는 자리 중 **가장 뒤(가장 많이 채우는 자리)** 에서 자름 |
| [227-229](../src/en_braille_formats/layout/lines.py#L227-L229) | 바꿀 자리가 없는데, 첫 낱말이 **이 줄에만** 안 들어가고(쪽 번호 자리 때문) 보통 줄에는 들어가면 → 빈 줄을 돌려 다음 줄에 놓게 함 |
| [230-233](../src/en_braille_formats/layout/lines.py#L230-L233) | 수식 구간 안 긴 낱말 → `_math_cut`, 긴 컴퓨터 주소 → `_address_split`(12-17 M4·U1) |
| [234](../src/en_braille_formats/layout/lines.py#L234) | 한 줄보다 긴 낱말 → `_long_word` |
| [237-254](../src/en_braille_formats/layout/lines.py#L237-L254) | `rejoin`: 한 블록의 줄들을 원래 점자로 되돌림(빠진 빈칸, 나눈 꼴). **뒤에서 앞으로** 이어서, 아랫조각이 다시 나뉘어 여러 줄에 걸쳐도 맞춤(12-17). 점자 보존 검사와 권 끝 다시 놓기가 함께 씀 |
| [257-272](../src/en_braille_formats/layout/lines.py#L257-L272) | `PREFIX_CELLS`(여러 칸 기호의 첫 칸 ⠠⠨⠸⠐⠘⠰⠈⠼), `WORD_START_SIGNS`(낱말 첫머리 약자 be ⠆·con ⠒·dis ⠲·com ⠤), `Divided`: `divide`의 결과(윗조각, 아랫조각) + `forced`·`note` — 두 값 튜플과 같게 비교됨 |
| [275-296](../src/en_braille_formats/layout/lines.py#L275-L296) | `_long_word`: `divide`가 나눈 꼴을 주면 씀(윗조각이 들어가고 `⠤`로 끝나야). 못 주면(원문 대응·나눌 자리 없음) 점자 칸 경계에서 나누되 **여러 칸 기호의 첫 칸 뒤는 피하고 끝에 `⠤`**(`forced`, 쪽 채우기가 `FORCED_SPLIT`) |
| [299-313](../src/en_braille_formats/layout/lines.py#L299-L313) | `_loose`(대문자·1급 표시와 앞뒤 문장부호 칸을 뺀 모양, 낱말 대응 확인용), `_split_affixes`(원문 낱말 → 앞 문장부호·가운데·뒤 문장부호) |
| [316-440](../src/en_braille_formats/layout/lines.py#L316-L440) | `make_divider`: 블록 점역의 (원문, 점자) 쌍(`sources`)으로 낱말 점자 → 원문 낱말을 찾고(따로 점역해 확인, 빗금 뒤 나머지도), **원문 글자 경계에서 나눠 조각마다 다시 점역**(점자를 자르지 않음 — 축약이 달라지므로). 나눌 자리 순서: ① 음절 후보 사전(앞뒤 문장부호를 떼고 소문자로 찾음) ② 원문 하이픈 뒤 ③ 원문 글자 경계(`forced`, 한 글자 조각은 마지막). 버리는 자리: 조각이 한 칸 단독 축약과 같아짐, 아랫조각에 원래 없던 낱말 첫머리 약자(대문자 표시 뒤 포함, UEB §10.13). 아랫조각의 원문을 기억해 또 길면 이어서 나눔 나누기 함수는 `_Divider`(대응 찾기 `source_of`, 나누기 `__call__`), 나눌 자리 순서는 `_split_points`(12-17) 12-22 더함: **원문 하이픈 자리**는 통째 점자를 그 `⠤` 뒤에서 잘라 나누기 전 꼴을 지킴(`_hyphen_cell`, 조각이 `⠰`만 더한 꼴이면 `_with_grade1`, UEB §10.13.2, F1) · 조각이 아래 칸 기호뿐이면(`_lower_wordsign_only`) 다시 점역하고 `FORCED_SPLIT`(§10.13.2 단서, 전문가 질문) · **대문자 낱말·구간**은 윗조각에 낱말 전체 대문자 표시, 아랫조각에는 새 표시 없이 구간 끝 `⠠⠄`만 지킴(`_caps_as_whole`·`_caps_continued`, UEB §8.4.4·§8.5.3, F2) |

---

## 6. 쪽 번호 — [layout/numbers.py](../src/en_braille_formats/layout/numbers.py) (층 1)

| 줄 | 하는 일 |
|---|---|
| [12-18](../src/en_braille_formats/layout/numbers.py#L12-L18) | 숫자 표시 `⠼`, 대문자 표시 `⠠`, 1급 표시 `⠰`, 결합 이음표 `⠤`, 숫자 1~0 = 글자 a~j, 인쇄 하이픈 종류 |
| [22-29](../src/en_braille_formats/layout/numbers.py#L22-L29) | `cont_letters`: 이어지는 점자 쪽 순번 → a, b … z, aa, bb … (1급 표시 없이, R01-112·113) |
| [43-54](../src/en_braille_formats/layout/numbers.py#L43-L54) | `_label`: 쪽 번호 표기 하나. 인쇄 하이픈은 빼되 그 자리에서 묶음을 끊음(`6-12` → `#f#ab`) |
| [57-89](../src/en_braille_formats/layout/numbers.py#L57-L89) | `_part`: 숫자 묶음은 `⠼`+숫자, 글자 묶음은 대문자면 `⠠`(두 자 이상 대문자면 `⠠⠠`), 숫자 바로 뒤 a~j는 숫자로 읽히지 않게 `⠰` |
| [92-103](../src/en_braille_formats/layout/numbers.py#L92-L103) | `print_label`: 원본 쪽 번호 = (이어지는 쪽 글자) + 번호 [+ `⠤` + 끝 번호] |
| [106-112](../src/en_braille_formats/layout/numbers.py#L106-L112) | `braille_label`: 점자 쪽 번호 `⠼`+숫자. `t`·`p` 접두 자리는 있지만 1차에서는 쓰지 않음 |

---

## 7. 쪽 채우기 — [layout/paginator/](../src/en_braille_formats/layout/paginator/) (층 3) ★

엔진에서 가장 크고 중요한 모듈입니다. 하는 일은 **블록 목록을 위에서부터 하나씩 꺼내 지금 쪽의 다음 줄에 놓는 것**입니다. 그 과정에서 빈 줄 · 쪽 바뀜 표시 · 각주 · 제목 넘김 · 권 끝 문구 규칙을 적용합니다.

### 7.1 입력 블록 만들기

| 줄 | 하는 일 |
|---|---|
| [symbols 11-15](../src/en_braille_formats/layout/paginator/symbols.py#L11-L15) | 엔진이 직접 만드는 점자: 쪽 바뀜 표시 칸 `⠤`, 각주 구분선 `⠐⠒⠒⠒⠒⠒⠒`, 종결선, 권 끝 문구 두 종 |
| [items 14-23](../src/en_braille_formats/layout/paginator/items.py#L14-L23) | `Block`: kind(설정의 서식 이름), braille, index(IR 번호, 알림 위치), cont, 각주 둘째 단락부터, `list_start`(새 목록의 첫 항목) |
| [items 26-40](../src/en_braille_formats/layout/paginator/items.py#L26-L40) | `PageMark`(원본 쪽 시작), `BlankLine`(빈 줄 문맥 전환) |
| [items 46-91](../src/en_braille_formats/layout/paginator/items.py#L46-L91) | 원본 쪽 번호 검사(12-17): `_page_value`(아라비아·로마 숫자 → 값), `_check_order`(같은 종류 번호가 거꾸로 가거나 되풀이되면 `PAGE_COUNT_MISMATCH`, 결합 쪽은 끝 번호로 비교), `_check_label_room`(번호가 1줄에 설정의 가장 큰 시작 칸만큼 자리를 남기지 않으면 원인을 말하는 `ValueError` → `engine_errors`, R01-094) |
| [items 108-145](../src/en_braille_formats/layout/paginator/items.py#L108-L145) | `build_blocks`: IR 노드 + 점역 결과 → 블록 목록. 원고 전체가 블록 단락이면 들여쓴 단락으로 바꾸고 `BLOCK_TO_INDENTED`(R01-082). 단락 → `para_indented/blocked`, 제목 → 설정의 제목 종류, 목록 → 항목마다 `list_item`(2단계 이상이면 `NESTED_LIST`), 각주 → `footnote`, 종결선 → 점자 상수, 표 · 그림 → 블록 없이 알림만 |
| [symbols 18-22](../src/en_braille_formats/layout/paginator/symbols.py#L18-L22) | `end_statement`: 설정에 따라 「End of Volume n」 또는 「The End」 점자 |

### 7.2 출력 그릇

| 줄 | 하는 일 |
|---|---|
| [records 11-21](../src/en_braille_formats/layout/paginator/records.py#L11-L21) | `Placement`: **본문 줄 하나의 기록** — 몇 쪽 몇 줄, 몇 번째 블록(seq), 각주 단락 번호(part), 놓인 점자, joiner, split. 점자 보존 검사의 재료 |
| [records 24-32](../src/en_braille_formats/layout/paginator/records.py#L24-L32) | `Page`: 점자 쪽 번호, 원본 쪽 번호 문자열, 25줄(아직 번호 없음), **줄마다 tag**(`para_indented`, `blank`, `indicator` …). tag는 lint와 「제목 넘김」이 줄 종류를 알아보는 데 씀 |

### 7.3 가운데 제목 줄 고르기 — `_balance` ([balance 10-56](../src/en_braille_formats/layout/paginator/balance.py#L10-L56))

두 줄 이상인 가운데 제목은 줄 길이를 고르게 나눕니다(R04-023).
1. 먼저 보통 줄 만들기로 몇 줄이 되는지 셉니다(`k`, [balance 24-27](../src/en_braille_formats/layout/paginator/balance.py#L24-L27)).
2. 그 줄 수 안에서 **가장 긴 줄이 가장 짧아지도록** 낱말 사이 자리를 고릅니다. 메모이즈한 재귀 `best`를 씁니다.
3. 같은 값이면 앞줄이 긴 쪽을 고릅니다.

### 7.4 `_Filler` — 쪽을 채우는 상태 기계

`_Filler`([filler.py](../src/en_braille_formats/layout/paginator/filler.py))는 상태를 든 바탕 클래스 `FillerBase`([state.py](../src/en_braille_formats/layout/paginator/state.py))와
기능별 **믹스인** — `Placing`(줄 놓기) · `Blanks`(빈 줄) · `Body`(블록 · 제목) · `PageBreaks`(쪽 바뀜) · `Footnotes`(각주) · `Ending`(권 끝 문구) — 을 합친 클래스입니다.
믹스인은 모두 `FillerBase`를 이어받아 같은 상태(`self.page`, `self.next` …)를 쓰고, 서로의 메서드를 `self.`로 부릅니다.
그래서 아래 메서드들은 파일은 나뉘어 있어도 **한 객체의 메서드**입니다.

**상태** ([state 19-41](../src/en_braille_formats/layout/paginator/state.py#L19-L41))

| 이름 | 뜻 |
|---|---|
| `N`, `C`, `MB` | 줄 수, 칸 수, 번호 앞 최소 빈칸 (설정에서) |
| `pages`, `page` | 만든 쪽들, 지금 쪽 |
| `next` | 지금 쪽에서 **다음에 쓸 줄**(0부터) |
| `body_lines` | 지금 쪽에 놓인 본문 줄 수 (쪽 첫머리 판단용) |
| `mark`, `cont` | 지금 원본 쪽, 그 원본 쪽의 몇 번째 이어지는 점자 쪽인가(a=1) |
| `prev_kind` | 바로 앞에 놓은 블록 종류 (빈 줄 판단의 앞쪽) |
| `footnotes` | 지금 원본 쪽에서 모아 둔 각주 (원본 쪽 끝에 한꺼번에 놓음) |
| `items` | 블록 목록 전체 (제목 뒤를 미리 보기 위해) |

**쪽 열기와 칸 수**

| 줄 | 하는 일 |
|---|---|
| [state 43-52](../src/en_braille_formats/layout/paginator/state.py#L43-L52) | `_label`: 지금 쪽의 원본 쪽 번호 문자열. 번호 없는 쪽이면 빈칸. 결합 번호의 이어지는 쪽에는 **실제 쪽(끝 번호)만**(R01-116) |
| [state 54-71](../src/en_braille_formats/layout/paginator/state.py#L54-L71) | `open_page`: 같은 원본 쪽이 이어지면 `cont += 1`(→ a, b …), 새 원본 쪽이면 0. 새 Page를 만들고, **본문 첫 쪽이면 서명 줄(제목 가운데) + 빈 줄**, 그 밖의 쪽은 running head를 켰으면 1줄을 비워 둠 |
| [state 73-76](../src/en_braille_formats/layout/paginator/state.py#L73-L76) | `relabel`: 본문이 아직 없는 쪽에서 새 원본 쪽이 시작되면 1줄 번호만 바꿈 |
| [state 78-82](../src/en_braille_formats/layout/paginator/state.py#L78-L82) | `label_too_long`: 원본 쪽 번호가 1줄 본문 자리를 다 차지할 때의 오류 문구(12-17). `width`와 `_lines`가 이때 `ValueError`로 멈춤 — 보통은 `build_blocks`가 먼저 막음 |
| [state 84-93](../src/en_braille_formats/layout/paginator/state.py#L84-L93) | **`width(li)` — 그 줄에 쓸 수 있는 칸 수.** 1줄은 원본 쪽 번호 + 빈칸 3칸을 빼고, 25줄은 점자 쪽 번호 + 3칸을 뺌. 줄 만들기에 넘기는 값이 이것 |
| [state 95-106](../src/en_braille_formats/layout/paginator/state.py#L95-L106) | `room`(남은 줄 수), `top_line`(running head가 있으면 1), `at_top`(아직 본문이 없는 쪽 첫머리인가 — 서명 줄 2줄은 첫머리로 봄) |

**줄 놓기**

| 줄 | 하는 일 |
|---|---|
| [state 108-118](../src/en_braille_formats/layout/paginator/state.py#L108-L118) | `_put`: 25줄이 차 있으면 새 쪽을 열고, 다음 줄에 글과 tag를 쓰고 `next += 1`. **쪽 넘김은 모두 여기서 자동으로 일어남** |
| [state 124-146](../src/en_braille_formats/layout/paginator/state.py#L124-L146) | **믹스인 사이의 약속**(12-17): `_centered`·`_lines`(placing), `_wants_blank`·`_blank_before`(blanks), `flush_footnotes`(footnotes). 믹스인끼리 `self`로 서로 부르므로 누가 맡는지 여기에 적어 둠. `_Filler`의 상속 순서에서 `FillerBase`가 맨 뒤라 실제 구현이 쓰이고, 이 자리는 빠졌을 때 `NotImplementedError`로 바로 알림 |
| [placing 13-42](../src/en_braille_formats/layout/paginator/placing.py#L13-L42) | `_centered`: 가운데 줄. 쓸 칸 = (칸 수 − 양옆 3칸씩)과 (그 줄 칸 수 − 3) 중 작은 것. 제목이면 `_balance`로 줄을 고르고, 아니면 `make_line`. 왼쪽 빈칸 = (C − 길이)/2, 최소 3칸 |
| [placing 44-73](../src/en_braille_formats/layout/paginator/placing.py#L44-L73) | **`_lines` — 왼쪽 정렬 블록의 핵심 반복.** ① 쪽이 차면 새 쪽 ② 첫 줄은 시작 칸, 그다음은 이월 칸 ③ `make_line(남은 글, 시작 칸, width(이 줄))` ④ 빈 줄이 돌아오면(이 줄에만 못 들어가는 낱말) 빈 줄을 놓고 다시 ⑤ 줄을 놓고, 강제 분할이면 `FORCED_SPLIT` ⑥ **Placement 기록** ⑦ 남은 글이 없을 때까지 |

**빈 줄** — [blanks 9-33](../src/en_braille_formats/layout/paginator/blanks.py#L9-L33)

- `_wants_blank`: `config.blank_between`에 하나를 더합니다. 목록 항목끼리는 「없음」 조합이지만 **새 목록의 첫 항목**이면 빈 줄을 둡니다(R08-011).
- `_blank_before`의 순서:
  1. 앞 블록이 없거나 빈 줄이 필요 없으면 끝냅니다.
  2. 쪽이 꽉 찼으면 새 쪽을 엽니다. 앞 블록의 「뒤 빈 줄」 때문이었다면 새 쪽 1줄을 비웁니다(R01-158, 쪽 끝 빈 줄 이월).
  3. 24줄에서 끝났고 뒤 빈 줄이 필요하면, 25줄 대신 다음 쪽 1줄을 비웁니다.
  4. **쪽 첫머리에는 앞 빈 줄을 두지 않습니다**(할 일 1-7).
  5. 그 밖에는 빈 줄 하나를 놓습니다.

**블록 하나 놓기 `block`** — [body 13-31](../src/en_braille_formats/layout/paginator/body.py#L13-L31)

1. 각주는 바로 놓지 않고 `footnotes`에 모읍니다. 원본 쪽 끝에서 놓습니다.
2. 앞 빈 줄을 처리합니다.
3. 제목이면 `_keep_heading_with_text`를 부릅니다(아래).
4. running head 바로 뒤이고 앞 빈 줄이 필요한 서식이면 2줄을 비웁니다(R01-072, RC-104·105).
5. 가운데 정렬이면 `_centered`, 아니면 `_lines(첫 줄 칸, 이월 칸)`로 놓습니다. cont 단락은 첫 줄도 이월 칸에서 시작합니다.
6. `prev_kind`를 바꿉니다.

**제목이 쪽 끝에 홀로 남지 않게** — [body 33-85](../src/en_braille_formats/layout/paginator/body.py#L33-L85)

- `_heading_lines`는 제목이 차지할 줄 수를 셉니다.
- `_keep_heading_with_text`는 「이 제목부터 본문 첫 줄까지」 필요한 줄을 미리 셉니다.
  - 이어지는 제목들과 그 사이 빈 줄을 셉니다.
  - 쪽 바뀜 표시는 2줄로 셉니다. 각주는 건너뜁니다.
  - 그다음 **본문 첫 낱말이 그 줄에 실제로 들어가는지** 봅니다. 25줄이면 쪽 번호 자리를 뺍니다.
  - 들어가지 않으면 제목 전에 새 쪽을 엽니다(R04-016·017).

**원본 쪽 바뀜 `page_mark`** — [page_breaks 13-60](../src/en_braille_formats/layout/paginator/page_breaks.py#L13-L60)

| 줄 | 하는 일 |
|---|---|
| [page_breaks 15](../src/en_braille_formats/layout/paginator/page_breaks.py#L15) | 먼저 이 원본 쪽의 각주를 놓음 |
| [page_breaks 16-23](../src/en_braille_formats/layout/paginator/page_breaks.py#L16-L23) | 아직 쪽이 없거나 쪽 첫머리면 표시 없이 1줄 번호만 새 원본 쪽으로 |
| [page_breaks 24-29](../src/en_braille_formats/layout/paginator/page_breaks.py#L24-L29) | 표시 **앞** 빈 줄이 필요한가: 앞 블록의 뒤 빈 줄. 각주 뒤에서 다음 본문이 각주 이월 칸(3칸)과 같은 칸에서 시작하면 구분이 안 되므로 빈 줄(RC-087) |
| [page_breaks 30-32](../src/en_braille_formats/layout/paginator/page_breaks.py#L30-L32) | 표시 **뒤** 빈 줄이 필요한가: 다음 블록의 앞 빈 줄(「없음」 조합 · 새 목록 규칙 포함) |
| [page_breaks 33](../src/en_braille_formats/layout/paginator/page_breaks.py#L33) | **둘 다면 뒤에만 하나**(R01-098~100) |
| [page_breaks 34-36](../src/en_braille_formats/layout/paginator/page_breaks.py#L34-L36) | 필요한 줄 수 = 앞 빈 줄 + 표시 + 뒤 빈 줄 + 본문 한 줄(뒤가 제목이면 제목 줄 · 그 뒤 빈 줄까지) |
| [page_breaks 37-39](../src/en_braille_formats/layout/paginator/page_breaks.py#L37-L39) | 번호 없는 쪽은 `_unnumbered`로 |
| [page_breaks 40-51](../src/en_braille_formats/layout/paginator/page_breaks.py#L40-L51) | **자리가 없으면 표시를 쓰지 않고 다음 점자 쪽에서 새 원본 쪽 시작**(R01-102). 쪽 끝 빈 줄 이월도 여기서 |
| [page_breaks 52-60](../src/en_braille_formats/layout/paginator/page_breaks.py#L52-L60) | 자리가 있으면: (앞 빈 줄) → `⠤⠤…⠤` + 새 원본 쪽 번호를 줄 끝까지(R01-095·096) → (뒤 빈 줄). `cont=0`으로 다음 점자 쪽은 이 원본 쪽의 a |
| [page_breaks 63-80](../src/en_braille_formats/layout/paginator/page_breaks.py#L63-L80) | `_unnumbered`: 번호 없는 원본 쪽은 줄 전체 `⠤`. 24 · 25줄에 오면 다음 쪽으로. running head가 있으면 `_put`이 2줄에 놓음(R01-110) |

**각주 `flush_footnotes`** — [footnotes 10-34](../src/en_braille_formats/layout/paginator/footnotes.py#L10-L34)

원본 쪽이 끝날 때 부릅니다. 부르는 곳은 `page_mark`와 원고 끝입니다.
1. 앞 서식이 뒤 빈 줄을 요구하면(예: 목록 뒤) 구분선 앞에 빈 줄을 둡니다(R16-015).
2. 구분선이 마지막 줄에 오게 되면 새 쪽을 엽니다(R16-014).
3. 구분선을 놓습니다.
4. 각주마다 1-3으로, 둘째 단락부터는 5-3으로 놓고(R16-021) `FOOTNOTE_PLACED`를 남깁니다.

**권 끝 문구 `end`** — [ending 11-88](../src/en_braille_formats/layout/paginator/ending.py#L11-L88)

| 본문이 끝난 줄 | 동작 |
|---|---|
| 23줄 이전 | 빈 줄 하나 뒤 가운데 (R01-043·045) |
| 24줄 | 빈 줄 없이 25줄에 (R01-046) |
| 25줄, 자리 있음 | 같은 줄 끝에 빈칸 3칸 + 문구 (R01-047) |
| 25줄, 자리 없음 | 25줄 본문을 **거둬서**(`_take_back`) 다음 쪽으로 넘기고 그 뒤에 문구(R01-048). 바로 위가 제목이면 제목도 함께(R04-016, 12-15). `_replace_lines`는 거둔 줄들을 블록별로 다시 이어(줄 사이 빈칸 · 나눈 꼴 기록을 되살려) 그 서식대로 다시 놓음 → 점자 보존 유지 |

### 7.5 마무리 함수

| 줄 | 하는 일 |
|---|---|
| [page_breaks 90-110](../src/en_braille_formats/layout/paginator/page_breaks.py#L90-L110) | `merge_empty_pages`: 본문 없이 이어진 원본 쪽 표시(그림만 있는 쪽 등)를 다음 쪽과 **결합 번호** 하나로(R01-119). 번호 체계가 다르거나 번호 없는 쪽은 합치지 않음 |
| [filler 23-47](../src/en_braille_formats/layout/paginator/filler.py#L23-L47) | **`fill` — 쪽 채우기의 입구.** ① 빈 쪽 합치기 ② `_Filler` 만들기 ③ 블록을 차례로: `PageMark` → `page_mark`, `BlankLine` → 빈 줄, `Block` → `block`(다음 블록 `nxt`를 각주 빼고 미리 봄) ④ 끝에 권 끝 문구(또는 남은 각주) ⑤ `FillResult(쪽, 기록, 블록, 알림)` |

---

## 8. 쪽 틀 — [layout/frame.py](../src/en_braille_formats/layout/frame.py) (층 3)

쪽 채우기는 번호 **문자열**만 정합니다. 번호를 줄에 붙이는 일은 여기서 합니다.

| 줄 | 하는 일 |
|---|---|
| [14-20](../src/en_braille_formats/layout/frame.py#L14-L20) | `_right`: 줄 내용 뒤에 빈칸을 채워 번호가 오른쪽 끝에 오게. 번호 앞 빈칸이 3칸보다 적으면 오류(쪽 채우기가 `width`로 막아 두므로 정상이면 일어나지 않음) |
| [23-31](../src/en_braille_formats/layout/frame.py#L23-L31) | `running_head_line`: 1줄 가운데, 번호 앞 3칸. 넘치면 None |
| [34-49](../src/en_braille_formats/layout/frame.py#L34-L49) | `apply`: running head 줄 채우기(넘치면 `RUNNING_HEAD_TOO_LONG`) → 1줄 끝에 원본 쪽 번호 → 25줄 끝에 점자 쪽 번호 → 줄 끝 빈칸 정리 |

---

## 9. 검사 (층 4)

### 9.1 [check/preserve.py](../src/en_braille_formats/check/preserve.py) — 점자 보존 검사

엔진이 지켜야 할 가장 중요한 약속은 「번역기 점자를 바꾸지 않는다」(R01-002)입니다. 이 모듈이 그것을 매번 확인합니다.

| 줄 | 하는 일 |
|---|---|
| [30-37](../src/en_braille_formats/check/preserve.py#L30-L37) | Placement마다 완성된 쪽의 그 줄이 정말 그 점자로 시작하는지 |
| [38-40](../src/en_braille_formats/check/preserve.py#L38-L40) | 기록을 (블록, 각주 단락)별로 묶음 |
| [19-24](../src/en_braille_formats/check/preserve.py#L19-L24) | `_rebuild`: 한 블록의 줄들을 `lines.rejoin`으로 이음 — 줄 사이 `joiner`(빠진 빈칸)를 되살리고, 나눈 꼴은 원래 낱말로 되돌림(뒤에서 앞으로라 다시 나뉜 아랫조각도 맞음) |
| [41-51](../src/en_braille_formats/check/preserve.py#L41-L51) | 되살린 글 == 블록의 원래 점자? 한 칸이라도 다르면 위치와 칸 수를 적음 |

### 9.2 [check/lint.py](../src/en_braille_formats/check/lint.py) — 서식 검사

| 줄 | 하는 일 |
|---|---|
| [18-47](../src/en_braille_formats/check/lint.py#L18-L47) | `check`: 쪽당 줄 수, 줄당 칸 수, 점자 아닌 글자, 쪽 바뀜 표시가 줄 끝까지 가는지, 25줄 점자 쪽 번호 · 1줄 원본 쪽 번호가 오른쪽 끝에 있고 앞에 빈칸 3칸 이상인지 |
| [53-75](../src/en_braille_formats/check/lint.py#L53-L75) | `check_headings`: cell-5 뒤 가운데 제목 금지(R04-029), cell-7 뒤 제목 금지(R04-038) — **원고 문제**라 엔진이 고치지 않고 알림. 뒤에서부터 쪽을 보며 「제목 뒤 같은 쪽에 본문 없음」(R04-016) — 엔진 오류 검출 |
| [95-113](../src/en_braille_formats/check/lint.py#L95-L113) | `check_line_ends`: 쪽 채우기의 줄 기록으로 블록 안에서 줄이 바뀐 곳을 봄 — 빈칸·빗금 뒤·하이픈 뒤·나눈 꼴 `⠤` 뒤가 아니면 위반(R01-088·089, 12-17). 블록 마지막 줄은 보지 않음 |

### 9.3 검증용 기록과 걷어내기 — `check/trace.py` · `check/unformat.py` · `check/roundtrip.py` (12-18~12-21, 동결)

엔진의 서식 동작은 이 세 모듈을 쓰지 않습니다. `format_ir`는 `trace=True`일 때만 `trace.build`를 부르고, 나머지 둘은 `scripts/`에서만 씁니다.
12-22 사용자 결정(O1~O5)으로 새 기능 없이 그대로 두고, 기존 시험이 깨질 때만 고칩니다. 자세한 것은 [feature_spec.md](feature_spec.md) 2.9.

| 모듈 | 하는 일 | 쓰는 곳 |
|---|---|---|
| [trace.py](../src/en_braille_formats/check/trace.py) `build` | 결과 쪽 (쪽, 줄, 칸) → 블록 점자 위치 → 원문 낱말·문장. 쪽 번호·쪽 바뀜 표시 같은 엔진 요소는 따로 | 확인 대시보드(`scripts/dashboard_data.py`, `dashboard/`) |
| [unformat.py](../src/en_braille_formats/check/unformat.py) `unformat_pages`·`to_ir` | 25줄 쪽에서 설정만 읽고 쪽 틀·표시·블록 경계를 걷어 내 블록과 원본 쪽 경계를 되찾음(엔진과 독립) | `scripts/roundtrip.py`, `scripts/relayout.py` |
| [roundtrip.py](../src/en_braille_formats/check/roundtrip.py) `compare` | 되찾은 결과와 원래 IR·점자 비교 — ① 점자 ② 구조(원본 쪽 경계 포함) ③ 글 | `scripts/roundtrip.py` → `out/roundtrip_대조.md` |

---

## 10. 다시 모으기 — [api.py](../src/en_braille_formats/api.py) (층 5)

### 10.1 `format_ir` 한 줄씩 — [52-107](../src/en_braille_formats/api.py#L52-L107)

| 줄 | 하는 일 | 0.3 예시에서 |
|---|---|---|
| [61](../src/en_braille_formats/api.py#L61) | 설정을 받거나 읽음(덮어쓰기 포함). 잘못된 설정은 `ConfigError`로 **바로 거부(예외)** | 40칸 · 25줄 |
| [62-64](../src/en_braille_formats/api.py#L62-L64) | 번역기를 `guarded`로 감쌈 — 어디서 실패해도 `TranslationMissing`·`TranslatorError` 둘 중 하나로. 번역기가 아니면 `TypeError` | – |
| [65](../src/en_braille_formats/api.py#L65) | dict면 `ir.validate`로 검사해 `Document`로. 잘못된 IR은 `IRError`로 **바로 거부(예외)** | ① |
| [66-67](../src/en_braille_formats/api.py#L66-L67) | page 노드 말고 아무것도 없으면 `engine_errors` | – |
| [68-71](../src/en_braille_formats/api.py#L68-L71) | 알림 그릇을 만들고, `parse_file`이 IR `"alerts"`에 담은 원고 읽기 알림(쪽 경계·`MATH_UNREAD` 등)을 옮김 | – |
| [72-77](../src/en_braille_formats/api.py#L72-L77) | 번역기 버전 기록과 **① 점역** `translate_blocks`(`math_mode`는 설정에서). 사전에 없는 글 · 번역기 실패는 `engine_errors`로(그때까지의 알림은 담음) | ② |
| [80](../src/en_braille_formats/api.py#L80) | **② 블록 목록** `build_blocks` | ③ |
| [81-84](../src/en_braille_formats/api.py#L81-L84) | 표 · 그림만 있어 놓을 블록이 없으면 `engine_errors`(알림은 남김) | – |
| [85-87](../src/en_braille_formats/api.py#L85-L87) | 나눈 꼴 함수를 늘 만듦: 블록 점역의 (보낸 글, 점자) 쌍과 음절 후보. 원고 소프트 하이픈 자리(`tr.syllables`, N6)가 `hyphenation`보다 앞섬 | – |
| [88](../src/en_braille_formats/api.py#L88) | running head: 설정이 켜졌을 때만, IR의 running head 또는 제목 | 끔 |
| [89-90](../src/en_braille_formats/api.py#L89-L90) | **③④ 쪽 채우기 ⇄ 줄 만들기** `paginator.fill`(+ 권 끝 문구) | ④ |
| [91](../src/en_braille_formats/api.py#L91) | **⑤ 쪽 틀** 쪽마다 `frame.apply` | ⑤ |
| [92](../src/en_braille_formats/api.py#L92) | **⑥ 점자 보존 검사** | ⑥ 통과 |
| [93-96](../src/en_braille_formats/api.py#L93-L96) | **⑥ lint** 쪽 검사 + 제목 검사 + 줄 끝 검사(`check_line_ends`, 12-17 L+) | ⑥ [] |
| [97-98](../src/en_braille_formats/api.py#L97-L98) | `trace=True`일 때만 추적 기록(`check.trace`, 대시보드용). 결과는 바뀌지 않음 | – |
| [99-102](../src/en_braille_formats/api.py#L99-L102) | 쪽 채우기 중 번역기 실패, 엔진 안에서 놓을 수 없는 경우(`ValueError` — 너무 긴 원본 쪽 번호 등)는 예외 대신 `engine_errors` | – |
| [103-107](../src/en_braille_formats/api.py#L103-L107) | `Result`: BRF, 쪽, findings, asks, lint, 보존 문제, 번역기 버전, trace | ⑦ |

`to_brf_text`([44-49](../src/en_braille_formats/api.py#L44-L49))는 쪽마다 줄을 BRF로 바꿔 줄 끝 `\r\n`, 쪽 끝 `\f`(폼 피드)를 붙입니다. 점자 인쇄기와 BRF 보기 프로그램이 읽는 형식입니다.

### 10.2 `parse_file` — [110-123](../src/en_braille_formats/api.py#L110-L123)

1. `document.read_document`로 DOCX → IR을 만듭니다. PDF가 없으면 Word 쪽 흔적을 page 노드로 씁니다(문단 단위, 문단 중간 쪽 바뀜은 못 찾음).
2. PDF가 있으면 `pdfpages.place_pages`로 원본 쪽 경계를 다시 정합니다.
3. 돌려주는 것은 **IR dict 하나**입니다. 원고 읽기 알림은 그 안의 `"alerts"`에 담기고 `format_ir` 결과로 이어집니다.

---

## 11. 어디를 고치면 무엇이 바뀌나

| 바꾸고 싶은 것 | 고칠 곳 | 함께 볼 시험 |
|---|---|---|
| 칸 수 · 줄 수 · 시작-이월 칸 · 앞뒤 빈 줄 | `config/standard.toml` (코드 아님) | `tests/unit/test_config.py`, `test_blocks.py`, `test_rule_coverage.py` |
| 두 블록 사이 빈 줄 예외 | `standard.toml`의 `[blank_lines] none` | `test_rule_coverage.py` |
| 원고 요소 → IR 매핑(목록 · 제목 · 각주 판단) | `document.build_ir` | `test_document.py` |
| 원본 쪽 경계 · 쪽 번호 읽기 | `pdfpages.place_pages` | `test_pdfpages.py`, `tests/test_book.py`, `tests/integration/test_manuscript.py` |
| 줄을 바꿀 수 있는 자리 | `lines._break_points` | `test_lines.py`, `test_long_words.py` |
| 쪽 번호 점자 표기 | `layout/numbers.py` | `test_numbers.py`, 골든 Example 1-12·1-13 |
| 쪽 바뀜 표시 · 각주 · 제목 넘김 · 권 끝 문구 | `layout/paginator/`의 `page_breaks.py` · `footnotes.py` · `body.py` · `ending.py` | `test_pages.py`, `test_paginator.py`, `test_review_fixes.py` |
| 번호를 붙이는 자리 · running head | `layout/frame.py` | `test_pages.py` |
| 새 알림 코드 | **만들지 않음** — 사용자에게 먼저 묻기(`common/alerts.py`가 막음) | `test_alerts.py` |
| 번역기 교체 | `translate/translators.py`에 `translate(texts)`를 가진 클래스 하나 | `test_dict_translator.py`, `test_ueb_api.py` |

고친 뒤에는 아래 순서로 확인합니다.
1. `uv run pytest`
2. `uv run python scripts/fuzz_layout.py 1500` — 무작위 원고에서 점자 보존 · lint 위반을 셈
3. `uv run --group ueb-local python scripts/render_manuscript.py` — 시험 원고 한 권을 눈으로 확인

## 12. 시험 지도

| 위치 | 무엇을 보나 |
|---|---|
| `tests/unit/` | 모듈별 동작. `helpers.py`의 `B`(BRF로 블록 만들기), `M`(원본 쪽 표시), `run`(채우기 + 쪽 틀) |
| `tests/unit/test_rule_coverage.py` | 규칙 하나에 시험 하나 (자동 · 반자동 활용 규칙) |
| `tests/golden/*.toml` + `tests/test_golden.py` | BANA 지침 예시 25개와 줄 단위 비교 (12-21 작성자 대조 25/25 끝. Q2·Q6은 정답 파일의 `skip`으로 xfail) |
| `tests/test_boundary.py` | 층 규칙(아래 층만 import) |
| `tests/test_skeleton.py`, `tests/test_book.py` | 끝까지 흐름, 동화책 한 권과 쪽 경계 |
| `tests/integration/` | 시험 원고(DOCX+PDF) → BRF, 실제 ueb-api(`-m ueb_api`) |
| `tests/conftest.py` | 「시험으로 확인된 규칙 수 / 221」 집계 (숫자는 README 「6. 시험」, `scripts/stats.py`) |

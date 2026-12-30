# 서식 엔진 동작 방식

`en_braille_formats`가 지금 **어떻게 동작하는지**를 한 곳에 모은 문서입니다(2026-12-28 기준).
개요는 [README](../README.md), 바뀐 내력은 [history.md](history.md), 남은 일은 [BACKLOG.md](BACKLOG.md)에 있습니다.
IR 모양과 알림 코드는 [contract/ir_contract.md](contract/ir_contract.md)가 계약입니다.

> 12-28에 옛 `guide.md`(옛 README 전문) · `engine_walkthrough.md`(코드 줄 단위 설명) · `feature_spec.md`(기능 명세)를 이 문서로 합쳤습니다.
> 옛 문서는 git 기록(`f47d270`)에 있습니다. 줄 번호 링크는 코드가 바뀌면 어긋나므로 이 문서는 **파일과 함수 이름**으로만 가리킵니다.

## 1. 한눈에

![엔진 전체 흐름](images/overview.svg)

```text
원고.docx ─┐                               ① 점역          ② 블록 목록      ③ 쪽 채우기 ⇄ ④ 줄 만들기
           ├ parse_file ▶ IR(dict) ─ format_ir ─────────────────────────────────────────────────────▶
인쇄.pdf ──┘ (document,     │       (braille_text)  (blocks.          (paginator.fill ⇄ lines.make_line)
              pdfpages)     │                        build_blocks)
                            │       ⑤ 쪽 틀(frame) ▶ ⑥ 검사(preserve, lint) ▶ BRF + 알림
```

- 엔진은 **점역을 하지 않습니다.** 글자 → 점자는 번역기(ueb-api 또는 그 대역)가 하고, 엔진은 받은 점자를 줄 · 쪽에 놓기만 합니다.
- 엔진이 스스로 만드는 점자는 쪽 번호, 쪽 바뀜 표시(`⠤` 줄), 각주 구분선, 종결선, 권 끝 문구, 나눈 꼴의 `⠤`뿐입니다.
- 엔진 안에서는 처음부터 끝까지 **유니코드 점자**를 쓰고, 빈칸은 언제나 `⠀`(U+2800)입니다. BRF(ASCII)로 바꾸는 것은 마지막 출력 한 번뿐입니다.
- 가장 중요한 약속은 「번역기 점자를 한 칸도 바꾸지 않는다」(R01-002)이고, 실행마다 점자 보존 검사로 확인합니다.

## 2. 층 구조

모듈은 ko 와 같은 틀(바탕 모듈 + `ir` · `layout` · `structure` · `review`)에 있고, 모듈마다 **층**이 있습니다.
모듈은 자기보다 아래 층만 import 합니다 — [tests/test_boundary.py](../tests/test_boundary.py)가 지킵니다.

| 층 | 모듈 | 하는 일 |
|---|---|---|
| 0 | [brf.py](../en_braille_formats/brf.py) | 유니코드 점자 ↔ BRF 문자표(NABASCII 64자) |
| 0 | [alerts.py](../en_braille_formats/alerts.py) | 알림 16종의 그릇. 목록에 없는 코드는 만들 수 없음 |
| 0 | [config.py](../en_braille_formats/config.py) | [data/standard.toml](../en_braille_formats/data/standard.toml) 읽기와 검증 |
| 1 | [ir/](../en_braille_formats/ir/__init__.py) | IR 노드, 검증기 `validate`, 글 정리 `clean_text` |
| 1 | [layout/numbers.py](../en_braille_formats/layout/numbers.py) | 원본 쪽 번호 · 점자 쪽 번호를 점자로 |
| 1 | [translate.py](../en_braille_formats/translate.py) | 번역기 약속과 구현(사전 · 로컬 ueb · ueb-api), `default_gateway` |
| 2 | [layout/braille_text.py](../en_braille_formats/layout/braille_text.py) | IR을 블록 단위로 점역(`translate_blocks`) |
| 2 | [layout/lines.py](../en_braille_formats/layout/lines.py) | **줄 만들기** — 남은 점자에서 한 줄을 잘라 냄, 긴 낱말 나누기 |
| 3 | [layout/blocks.py](../en_braille_formats/layout/blocks.py) | 쪽 채우기의 입력(블록 목록), 엔진이 만드는 점자, 표 블록 |
| 3 | [layout/frame.py](../en_braille_formats/layout/frame.py) | **쪽 틀** — 1줄 · 25줄 끝의 번호, running head |
| 4 | [layout/paginator.py](../en_braille_formats/layout/paginator.py) | **쪽 채우기** — 블록을 25줄 쪽에 차례로 놓음 |
| 5 | [document.py](../en_braille_formats/document.py) | DOCX → IR (원고 구조는 extract가 읽음) |
| 5 | [structure/pdfpages.py](../en_braille_formats/structure/pdfpages.py) | 인쇄 PDF와 대조해 원본 쪽 경계 · 번호를 IR에 넣음 |
| 5 | [lint.py](../en_braille_formats/lint.py) · [preserve.py](../en_braille_formats/preserve.py) | 서식 검사 · 점자 보존 검사 |
| 5 | [review/](../en_braille_formats/review/) | 검증 기록 `trace` · `unformat` · `roundtrip` (동결, 엔진 배치에 쓰지 않음) |
| 6 | [pipeline.py](../en_braille_formats/pipeline.py) | 공개 입구 `parse_file` · `format_ir`, 개발용 `read` · `run`, CLI `process` · `main` |

줄 만들기는 쪽을 모르고(「이 줄에 쓸 칸 수」만 받음), 쪽 채우기는 번역기를 모릅니다(점자만 받음). 그래서 한 곳을 고쳐도 다른 곳이 흔들리지 않습니다.

## 3. 작은 예시로 따라가기

아래 IR을 사전 번역기로 돌렸을 때 단계마다 나온 값입니다(점자는 읽기 쉽게 BRF로 적음).

```text
입력 IR body: page 1 · para "One." · heading(2) "Head" · footnote "*Note." · list[Item a, Item b] · page 2 · para(blocked) "Two."

① 점역         {1: ['\E4'], 2: [',HEAD'], 3: ['99,NOTE4'], 4: [',ITEM A', ',ITEM B'], 6: ['\O4']}
② 블록 목록    PageMark(1) · para_indented · heading_cell5 · footnote · list_item · list_item · PageMark(2) · para_blocked
③ 쪽 채우기    1 para_indented |  \E4|              ← 3칸에서 시작 (들여쓴 단락 3-1)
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
④ 쪽 틀        1줄 오른쪽 끝에 원본 쪽 번호 #A, 25줄 오른쪽 끝에 점자 쪽 번호 #A
⑤ 검사         lint [] · 보존 통과 · findings [FOOTNOTE_PLACED]
⑥ BRF          줄 끝 CRLF, 쪽 끝 FF
```

## 4. 단계별 동작

### 4.1 원고 읽기 — `parse_file` (document · pdfpages)

**DOCX → IR** ([document.py](../en_braille_formats/document.py))
- 원고 구조는 ko 와 함께 쓰는 extract(`braille_formats_extract`)가 읽고, 이 모듈은 그 결과를 영어 IR로 조립합니다(`build_ir`).
- 단락의 목록 여부·단계와 첫 줄 들여쓰기(→ 들여쓴 단락 3-1 / 블록 단락 1-1)는 extract 글 조각의 `list_level`·`first_indent`로 받습니다. 목록 판정은 extract·ko와 같습니다(numId 0·정의 없는 numId는 목록 아님). Word 「Strict Open XML」 저장본도 같은 값으로 읽힙니다.
- extract가 아직 주지 않는 것만 DOCX XML에서 직접 읽습니다(`read_docx_info`): 표 제목 행 수, 쪽 나눔 수, Word 쪽 수, 문서 제목, 쪽 흔적 수 — hwpx 등과 함께 정할 값이라 별도 과제.
- 매핑: 개요 수준 → `heading`, 이어진 목록 문단 → `list` 하나, 가운데 정렬된 기호만 있는 짧은 줄(`* * *`) → `break`, 그 밖 → `para`, 각주 → `footnote`(둘째 단락은 `\n`으로 이음), 표 → `table`, 그림 → `image`, 글상자 · 테두리 · 음영 문단(extract `box`) → `box`(안의 글 · 각주 · 글상자도 같은 규칙, 상자 안 상자는 2단계까지 — 더 깊으면 내용을 그 상자에 둠).
- 글은 `ir.clean_text`로 정리합니다(보이지 않는 글자·방향 표시 글자 지움, U+00A0 → 빈칸, U+2011 → 하이픈, 선택으로 HTML 엔티티). Word 수식은 IR 수식 구간 `\(…\)`로, 읽지 못한 수식은 `MATH_UNREAD`.
- 제목 단계 번호의 빈칸은 채웁니다(`_close_heading_levels`, 12-29): 가장 높은 단계는 그대로, 그 아래를 하나씩 — 「제목 1·3」 → 1·2, 「제목 2·4」 → 2·3. 손으로 만든 IR(지침 예시 조각)은 그대로 씁니다.

**인쇄 PDF → 원본 쪽 경계와 번호** ([structure/pdfpages.py](../en_braille_formats/structure/pdfpages.py) `place_pages`)
- DOCX에는 「인쇄했을 때 어디서 쪽이 바뀌는지」가 정확히 없어서, 같은 원고의 인쇄 PDF(pypdfium2로 읽음 — extract · ko와 같음) 쪽 글을 원고 글 속에서 찾습니다.
- 머리말 · 꼬리말 걷기(`strip_furniture`): 쪽 위 · 아래 3줄에 되풀이되는 줄 — 전체 쪽의 60% 이상, 홀수 · 짝수 쪽 따로 60% 이상, 또는 잇단 3쪽 이상. 다만 원고 본문에 바로 옆 줄과 이어져 있는 줄(쪽마다 같은 꼴 제목 `Lesson 1`, 후렴)은 남긴다. 쪽 번호 줄은 꾸민 꼴(`- 3 -`, `Page 3 of 10`, `… Page 3`, 위 · 아래 6줄까지)과 숫자만 있는 줄 — 숫자만 있으면 **앞뒤 쪽과 이어질 때만** 쪽 번호로 봅니다(장 제목 `II`, 연도 `1939`, `Did`, 원고 본문에 있는 줄은 아님).
- 찾기: 원고 본문을 글자 · 숫자만 남긴 긴 글로 잇고, 쪽마다 시작 후보를 여럿 찾아 「쪽 번호도 글 자리도 커지는」 가장 긴 사슬을 고릅니다(`_candidates` · `_chain`). 쪽 첫머리는 앞 인쇄 쪽 끝에 맞춥니다(`_align_to_previous_end`).
- 자르기(`_cut`): 경계가 단락 중간이면 단락을 잘라 `page` + `cont` 단락으로. 낱말 사이면 `join=space`, 낱말 안이면 `none`. 새 쪽 첫 낱말에 붙은 기호 묶음(`—and`, `$5`, `“`)은 새 쪽으로 갑니다.
- 쪽 번호(`_page_labels`): 인쇄된 번호는 그대로 쓰고 빈 쪽만 앞뒤로 채웁니다. 표제지처럼 첫 번호 앞이 1보다 작아지면 암시된 로마 숫자(i). 번호 건너뜀은 `PAGE_COUNT_MISMATCH`로 묻습니다.
- 장면 전환(`_breaks_to_page_start`): 장면 전환에는 맞출 글자가 없어 쪽 경계가 그 뒤로 옵니다. 인쇄 쪽 첫 줄이 바로 앞 장면 전환 기호와 같으면 경계를 그 앞으로 옮깁니다(§1.11.3).
- 각주: 각주 글을 쪽 글에서 빼고, 인쇄된 쪽의 끝(다음 page 노드 바로 앞)에 다시 넣습니다.
- 상자: 펴서(`_unbox`) 안의 글도 쪽 글과 대조하고 끝에서 다시 묶습니다(`_rebox`). 상자 첫 글 앞에서 쪽이 바뀌면 page 노드가 상자 안 맨 앞에 오고, `ir.validate`가 상자 밖(앞)으로 뺍니다.
- 묻는 것(`PAGE_COUNT_MISMATCH`): 못 찾은 쪽, Word · PDF 쪽 수 차이, 글 층 없는 스캔 PDF, 번호가 거꾸로 · 되풀이. 쪽 채우기에서도, 문서·점자 쪽 첫머리에서 본문 없는 원본 쪽 뒤에 번호 없는 쪽이 와 앞 번호가 점자에 나오지 않으면 그 자리를 묻습니다(점역 전문가 질문 Q9 답 대기, 12-29).

**PDF 없이 DOCX만 받으면** 원본 쪽 경계는 extract가 넣은 Word 흔적(`lastRenderedPageBreak`, 직접 쪽 나눔 → 그 문단 앞)으로 정해집니다. 문단 중간 쪽 바뀜은 찾지 못하므로, 흔적이 없거나 · Word 기록 쪽 수와 다르거나 · 흔적으로 정했을 때 `PAGE_COUNT_MISMATCH`(문서 전체)로 알립니다(`document.doc_page_alert`). extract는 고치지 않습니다.

### 4.2 점역 — translate · braille_text

- 번역기 약속은 `translate(texts) → 점자 목록` 하나뿐이고, 엔진은 어느 번역기인지 묻지 않습니다. `format_ir`는 번역기를 `guarded`로 감싸, 실패를 `TranslationMissing`과 `TranslatorError` 둘로만 냅니다. 결과가 6점 점자가 아니거나 비면 `TranslatorError`.
- **블록 하나가 점역 단위 하나**이고, 모든 입력을 **한 번의 batch**로 보냅니다(`translate_blocks`). 단락은 통째로, 목록은 항목마다, 각주는 단락마다(첫 단락은 표시와 함께), 제목 · running head 글도 함께.
- 쪽 사이에서 나뉜 단락(`cont`)은 **앞+뒤를 이은 글 · 앞 · 뒤** 세 개를 보내고, 이은 결과에서 자를 자리를 찾습니다(`_find_cut`). 문장 가운데의 축약이 원래대로 나오게 하기 위해서입니다. 못 찾으면 가까운 빈칸에서 자르고 `CUT_UNSURE`, 낱말이 글자 사이에서 나뉘었으면 앞 조각 끝에 `⠤`와 `PAGE_SPLIT_WORD`(앞 조각이 하이픈 · 줄표 · 빗금 같은 인쇄 부호로 끝나면 인쇄본대로 더하지 않음).
- 수식 구간이 든 블록은 설정 `translate.math_mode`(기본 `nemeth`)로 보냅니다. 원고 글자 `\(` `\)`·`\[` `\]` 짝이 수식으로 읽히거나 번역기가 읽지 못한 LaTeX 명령을 알려 주면 `MATH_UNREAD`.
- 점역자 주 알림(12-29, 설정 `[transcriber_notes] mode`): `off`(기본)는 요청 그대로. `report`면 번역기에 `request_notes(inline=True)` — ueb-api 요청에 `transcriber_notes: true`, 응답의 알림(입력마다)을 출력 자리(`블록 i` · 표제 · running head, 나뉜 단락은 이은 글 한 번)에 붙여 `Result.transcriber_notes`로. `engine`이면 `inline_notes: false`도 보내 ueb 본문 주석을 끄고, `blocks.plan_notes`가 (kind, print, braille)로 묶어 문서에 한 번만 나오는 것은 그 블록 앞 7-5 문단(`transcriber_note`, ⠈⠨⠣ + ⠨⠿ + 점자 + 설정 문장 + ⠈⠨⠜, Formats 3.2.2 · UEB 3.13.1), 부록 G 종류(기호 · 도형 · 화살표 · 서체)와 두 번 이상은 `Result.special_symbols`(기호 목록 쪽은 아직 만들지 않음). 화살표 · 도형은 IR `meta.technical`이면 빼고, 그 밖의 conditional은 목록에만. 번역기가 이 기능을 모르면(응답에 칸이 없음) 아무것도 놓지 않아 결과는 `off`와 같음. 실행이 끝나면 번역기 선택을 되돌림
- 글(표제 · running head 포함)에 사용자 정의 영역 글자(U+E000~F8FF, U+F0000~)가 있으면 `PRIVATE_USE_CHAR` — Word 기호 글꼴 · PDF 글리프에서 온 글자로, 번역기가 코드 번호를 읽는 전사자 주로 점역합니다. 점자는 그대로 두고 블록마다 코드를 알립니다(12-29 W46).

### 4.3 줄 만들기 — lines

- 쪽 채우기가 「n칸에서 시작해 w칸까지」를 주면 남은 점자에서 한 줄을 잘라 `Line(text, rest, joiner, split)`을 돌려줍니다(`make_line`).
- 줄을 바꿀 수 있는 자리(`_break_points`): 빈칸, 빗금 `⠸⠌` 뒤, 설정 `hyphen_break`를 켰을 때만 하이픈 뒤(낱말 첫머리 com `⠤`, 줄표 제외). 가장 많이 채우는 자리를 고릅니다.
- 첫 낱말이 쪽 번호 자리 때문에 **이 줄에만** 안 들어가면 그 줄을 비우고 다음 줄에 놓습니다.
- 한 줄보다 긴 낱말은 나눕니다(`make_divider`): 원문 글자 경계에서 나눠 **조각마다 다시 점역**합니다(점자를 자르면 축약이 달라지므로). 나눌 자리 순서는 원고 소프트 하이픈 → 음절 후보 → 원문 하이픈 → 글자 경계(마지막은 `FORCED_SPLIT`).
  - 번역기에 보내는 양 줄이기(12-29 W30): 글자·숫자뿐인 윗조각이 「칸 수 × 5」 글자보다 길면 번역하지 않고 버리고(`_cannot_fit`), 탐색 자리 몇 곳을 한 번에 받아 「칸 수 + 8칸」을 넘는 자리부터 긴 쪽을 건너뛰며(`_past_line`), 아랫조각은 윗조각이 줄에 들어갈 때만 번역합니다. 모두 전에도 버려지던 자리라 고르는 자리와 점자는 같습니다.
- 수식 구간은 통째로 다음 줄로, 넘치면 비교 기호 앞에서만 나누고(Nemeth 4.8), 긴 컴퓨터 주소는 `/ @ \ _ -` 뒤에서 `⠐`로 잇습니다(GTM 17.2).
- `rejoin`은 줄들을 원래 점자로 되돌립니다. 점자 보존 검사와 권 끝 다시 놓기가 씁니다.

### 4.4 쪽 번호 — numbers

- 원본 쪽 번호 = (이어지는 점자 쪽 글자 a, b … aa) + 번호 [+ `⠤` + 끝 번호] — `print_label`. 점자 쪽 번호는 `⠼` + 숫자(`braille_label`).
- 숫자 바로 뒤 a~j는 `⠰`, 대문자 글자는 `⠠`. 인쇄 하이픈은 빼고 그 자리에서 묶음을 끊습니다(`6-12` → `#f#ab`). 쪽 번호 앞 낱말은 대문자 한 글자로(Reference 1 → R1) 바꾸고 `PAGE_LABEL_CHANGED`.

### 4.5 쪽 채우기 — blocks · paginator

**블록 목록**(`blocks.build_blocks`): IR 노드 + 점역 결과 → `PageMark`(원본 쪽 시작) · `Block` · `BlankLine`. 원고 전체가 블록 단락이면 들여쓴 단락으로 바꾸고 `BLOCK_TO_INDENTED`, 2단계 이상 목록은 `NESTED_LIST`, 그림은 `IMAGE_SKIPPED`. 표는 병합 칸이 없으면 칸 표나 목록형으로(`TABLE_REFORMATTED`), 병합 칸이 있으면 `TABLE_SKIPPED`.

**채우기**(`paginator.fill`)는 블록을 위에서부터 하나씩 꺼내 지금 쪽의 다음 줄에 놓습니다. 25줄이 차면 새 쪽이 자동으로 열립니다.

| 규칙 | 동작 |
|---|---|
| 줄마다 칸 수 | 1줄은 원본 쪽 번호 + 빈칸 3칸, 25줄은 점자 쪽 번호 + 3칸을 뺌(`width`). 좁은 지면(12~16칸)에서 번호 자리 때문에 블록의 시작 칸이 없으면 1줄은 번호만 두고 2줄부터(`label_only`), 마지막 줄은 비우고 다음 쪽으로 (12-29 W52) |
| 블록 사이 빈 줄 | 앞 블록의 「뒤 빈 줄」 또는 뒤 블록의 「앞 빈 줄」이면 하나. 「없음」 조합이면 두지 않음. 새 목록의 첫 항목이면 둠. 쪽 첫머리에는 두지 않고, 쪽 끝에 걸린 뒤 빈 줄은 다음 쪽 1줄로 넘김 |
| 제목 서식 | 문서에 쓰인 제목 단계가 셋 이하면 1 가운데 · 2 cell-5 · 3 cell-7. 넷 이상이면 가장 낮은 단계 cell-7, 그 위 cell-5, 나머지 위 단계는 가운데(`config.heading_kinds`, R04-004) |
| 제목 | 가운데 제목은 줄 길이를 고르게(`_balance`). 제목 뒤 본문 첫 줄(목록이면 첫 항목 전체)이 같은 쪽에 들어가지 않으면 제목째 다음 쪽으로. 제목 뒤 표(단 자료)는 빈 줄 하나를 두고(R04-028 · 037), 표 전체(쪽을 넘기는 긴 표는 전사자 주 · 열 제목 · 첫 행)가 남은 줄에 안 들어가면 제목째 다음 쪽 — 표만 넘어가 제목이 홀로 남지 않게(12-29). 쪽 첫머리 제목 사슬 가운데서는 옮기지 않고 표가 이어짐(`_after_heading_chain`), 표 전체가 들어가는지는 마지막 줄 칸 수까지 셈(`_table_fits_whole`) |
| 원본 쪽 바뀜 | 그 원본 쪽의 각주를 먼저 놓고, `⠤⠤…⠤` + 새 원본 쪽 번호 줄. 앞뒤 빈 줄이 다 필요하면 뒤에만 하나. 자리가 없거나 쪽 첫머리면 표시 없이 다음 점자 쪽에서 시작. 번호 없는 쪽은 줄 전체 `⠤` |
| 각주 | 원본 쪽 끝에 구분선 `⠐⠒⠒⠒⠒⠒⠒` 뒤 1-3(둘째 단락 5-3), `FOOTNOTE_PLACED`. 구분선이 쪽 마지막 줄에 오면 새 쪽 |
| 권 끝 문구 | 23줄 이전이면 빈 줄 뒤 가운데, 24줄이면 25줄, 25줄에 자리 있으면 같은 줄 끝, 없으면 25줄 본문을 거둬 다음 쪽으로(바로 위 제목 사슬도 빈 줄 너머까지 함께) |
| 빈 원본 쪽 | 본문 없이 이어진 원본 쪽(그림만 · 제목만)은 다음 쪽과 결합 번호 하나로(`merge_empty_pages`) |
| 상자는 한 쪽에 (R07-012, 12-29) | 맨 바깥 상자가 이 쪽 남은 줄(마지막 줄 빼고)에 안 들어가고 새 쪽에는 들어가면 다음 쪽에서 시작(`_box_to_next_page`, 줄 수는 `_box_lines` 어림). 바로 앞 제목 · 제목 사슬과는 갈라 놓지 않음 — 옮길 수 있으면 제목 붙들기가 제목째 옮김(`_open_page_with_tops`는 빈 줄 너머 제목 사슬도 함께 거둠) |
| 상자(7장, 12-29) | `ir.validate`가 상자를 펴서 위 · 아래 `BoxLine` 사이에 자식을 둠 → 블록 `box_top` · `box_bottom`(상자를 품은 바깥 상자는 `box_outer_*`, 안에 놓을 블록이 없는 상자는 선을 빼는 `_settle_boxes`). 선은 설정 `line` 글자를 그 줄에 쓸 수 있는 칸 끝까지(1 · 25줄은 쪽 번호 앞 3칸 남김). 빈 줄은 설정(상자 앞뒤 하나, 위 상자선 뒤 · 아래 상자선 앞 없음, 쪽 바뀜 표시와 사이 하나). 위 상자선은 제목 붙들기와 같은 셈으로 뒤 글 한 줄과 같은 쪽에, 아래 상자선은 쪽이 찼으면 앞 글 줄(위 제목 · 위 상자선 사슬 포함)을 함께 다음 쪽으로(`_box_carry_lines`, 권 끝 문구도 씀) |
| 상자에 딸린 것 (12-29 오후) | box `note`(상자 앞 전사자 주 7-5) · `title`(제목 서식 그대로) → 위 상자선, `caption`(5-5) ← 아래 상자선. 딸린 것과 상자선 사이에는 빈 줄 없음(`Block.glue`, `none_before`). `color`는 문서의 상자 색이 다를 때만 여는 상자선 앞 `⠈⠨⠣색⠈⠨⠜` + 한 칸(`_box_colors`) |
| 상자로 끊긴 단락 (§7.3.6 · §3.3.3) | 「단락 → page → 상자 → page → cont 단락」이면 단락 끝에 빈 줄 + `cont_note_before`(「Text continues on page 45.」), 다시 시작하는 쪽 바뀜 표시 바로 뒤에 `cont_note_after` — 쪽 번호 · 이어지는 쪽 글자(`b43`)는 앞 단락이 끝난 점자 쪽의 원본 쪽 번호(`end_labels`). 문장은 설정 `[notes]` |
| 표(11장) | 두 행 열 제목은 열마다 이어 한 제목, `spans`의 상위 열 제목은 하위 열 위에 왼쪽 맞춤하고 그 뒤 구분선(상위 제목이 더 넓으면 그 너비, R11-044~048 — 줄 너비에 안 들어가면 목록형으로 바꾸지 않고 `TABLE_SKIPPED`). 첫 칸에만 글이 있는 행은 열이 셋 이상이고 뒤가 보통 행일 때만 주 행 제목(1-5, 아래 행 3-5, R11-053, `TABLE_REFORMATTED`로 알림 — 그 밖은 빈 항목), 모두 빈 행은 표 안 빈 줄(R11-063). 칸 표는 열 사이 2칸, 짧은 칸 글 뒤에 빈칸 1칸 + 안내점 `⠐`으로 열 너비를 채움(두 개 이상일 때만, 행 제목은 넘김 줄 끝, 다른 열은 첫 줄 뒤 — 마지막 열 · 열 제목에는 없음, R11-055·058·074~076, 12-29). 한 쪽에 들어가면 쪽을 넘기고(R11-018), 쪽을 넘기는 긴 표는 전사자 주가 첫 행과 같은 쪽에 |

`paginator.py` 안은 `# ---- 이름` 구역으로 나뉩니다: state(상태 · 쪽 열기 · 칸 수) · placing · balance · blanks · body · page_breaks · footnotes · tables · boxes · ending · filler. 쪽 채우는 클래스 `_Filler`는 상태 클래스와 구역별 믹스인을 합친 것입니다.

### 4.6 쪽 틀 — frame

쪽 채우기는 번호 **문자열**만 정하고, `frame.apply`가 1줄 끝에 원본 쪽 번호, 25줄 끝에 점자 쪽 번호를 붙입니다. running head를 켜면 1줄 가운데에 놓고, 넘치면 `RUNNING_HEAD_TOO_LONG`.

### 4.7 검사 — preserve · lint

- **점자 보존**(`preserve`): 줄마다 남긴 기록(`Placement`)으로 블록의 줄들을 `rejoin`해 번역기가 준 점자와 같은지 봅니다. 한 칸이라도 다르면 `preserve_problems`.
- **서식 검사**(`lint`): 상자선 앞뒤 같은 쪽 글 줄과 빈 줄(`check_boxes`, R07-007·008·019·021), 쪽당 줄 수 · 줄당 칸 수, 쪽 번호 자리와 앞 빈칸 3칸, 쪽 바뀜 표시가 줄 끝까지 가는지, 제목 규칙(cell-5 뒤 가운데 제목 · cell-7 뒤 제목 · 제목 뒤 같은 쪽 본문), 줄 끝이 바꿀 수 있는 자리인지. 원고 문제는 고치지 않고 알립니다.

### 4.8 검증 기록 (동결)

`review/trace.py`(결과 칸 → 원문 낱말, 대시보드용, `run(trace=True)`일 때만), `review/unformat.py`(25줄 쪽에서 서식을 걷어 블록을 되찾음), `review/roundtrip.py`(되찾은 것과 원래 비교)는 엔진 배치에 쓰지 않습니다. 12-22 결정으로 새 기능 없이 두고, 시험이 깨질 때만 고칩니다.

### 4.9 다시 모으기 — pipeline

`run`의 순서: 설정 읽기 → 번역기 감싸기 → IR 검증 → 원고 읽기 알림 옮기기 → ① 점역 → ② 블록 목록 → 긴 낱말 나누기 함수 → ③④ 쪽 채우기 → ⑤ 쪽 틀 → ⑥ 점자 보존 · lint → (선택) trace.

| 실패 | 처리 |
|---|---|
| 잘못된 설정 · IR | `ConfigError` · `IRError` 예외로 바로 거부 |
| 번역기 장애 | 공개 `format_ir`는 `TranslatorError` 예외. 개발용 `run`은 `engine_errors` |
| 놓을 글이 없음, 한 줄보다 긴 원본 쪽 번호 등 | 예외 대신 `engine_errors` (그때까지의 알림은 남김) |

BRF는 쪽마다 줄을 BRF로 바꿔 줄 끝 `\r\n`, 쪽 끝 `\f`를 붙인 ASCII입니다(`to_brf_text`).

## 5. 결과와 알림

`format_ir`는 ko 와 같은 열쇠에 en 검사 결과 셋을 더한 dict를 돌려줍니다(계약: [ir_contract.md](contract/ir_contract.md) 5절).

| 열쇠 | 뜻 |
|---|---|
| `ir` | 보낸 IR의 사본 |
| `pages`, `brf` | 쪽별 줄(유니코드 점자), BRF 문자열 |
| `findings` | 규칙대로 했지만 확인할 곳 (예: `FOOTNOTE_PLACED`) |
| `asks` | 사람이 정할 질문 (예: `TABLE_SKIPPED`, `PAGE_COUNT_MISMATCH`) |
| `engine_errors` | 결과를 만들 수 없던 까닭 |
| `version` | 엔진 버전 |
| `lint`, `preserve_problems`, `translator_version` | **en 만**: 서식 검사 위반, 점자 보존 문제, 점역한 번역기 판 |
| `transcriber_notes`, `special_symbols` | **en 만**: ueb-api 점역자 주 알림(자리 붙임), 기호 목록 (12-29) |

알림은 `{code, where, rules, message}`이고 코드는 16종뿐입니다(목록은 ir_contract 5절). 새 코드는 만들지 않고 기존 코드를 씁니다 — 만들어야 하면 먼저 사용자에게 묻습니다.

## 6. 설정 — `data/standard.toml`

규칙 값은 코드에 쓰지 않고 이 파일에서만 읽습니다. `format_ir(…, overrides={...})`로 덮어쓸 수 있고, 모르는 키는 `ConfigError`(가까운 이름을 알려 줌)입니다.

| 절 | 내용 |
|---|---|
| `[page]` | `cells_per_line=40`, `lines_per_page=25`, `running_head=false`, `hyphen_break=false`, `min_blank_before_number=3` |
| `[volume]` | 권 끝 문구(`end_of_volume` / `the_end`), 권 번호 |
| `[headings] levels` | 원고 제목 수준 1 · 2 · 3 → 가운데 · cell-5 · cell-7 |
| `[blocks.종류]` | 블록마다 시작 칸 · 이월 칸 · 정렬 · 앞뒤 빈 줄 |
| `[table]` | 표: 열 사이 2칸, 칸 글 이월, 2줄 넘으면 목록형, 전사자 주 문장 |
| `[blank_lines] none` | 「없음」 조합 — 이 순서로 붙으면 빈 줄을 두지 않음 |
| `[blank_lines] none_after` · `none_before` · `by_indicator` | 바로 뒤 · 바로 앞에 빈 줄을 두지 않는 종류(위 · 아래 상자선), 쪽 바뀜 표시와 사이에 빈 줄을 두는 종류(상자선) |
| `[blocks.box_*] line` | 상자선 글자(BRF 한 칸): 위 `7`, 아래 `g`, 바깥 경계 `=` |
| `[notes]` | 이어짐 전사자 주 문장(`text_continues` · `text_continued`, §3.3.3) — 쪽 번호와 마침표는 엔진이 붙임 |
| `[translate]` | `math_mode` = `nemeth`(기본) / `ueb_technical` |
| `[transcriber_notes]` | `mode` = `off`(기본) / `report` / `engine`, 주석 문장 `sentence`(`{what}` 자리), `what` 표(print 값 → 낱말, 없으면 U+XXXX는 유니코드 이름) (12-29) |

## 7. 번역기와 `.env`

| 번역기 | 쓰는 곳 |
|---|---|
| `DictTranslator` | 단위 · 골든 시험. 사전에 없으면 `TranslationMissing`(조용히 넘어가지 않음) |
| `LocalUebTranslator` | 개발용. 이 컴퓨터의 ueb 엔진(`UEB_BRAILLE_PATH`)으로 실제 점역 |
| `UebApiTranslator` | 운영. ueb-api `POST /api/convert/batch`, 키는 `X-API-Key` 머리글. `format_ir`에 번역기를 주지 않으면 이것(`default_gateway`) |

`.env`는 저장소 최상위 하나를 ko 와 같이 씁니다(커밋하지 않음). 환경 변수가 먼저입니다.

| 키 | 쓰는 곳 |
|---|---|
| `UEB_API_URL`, `UEB_API_KEY` | 실제 ueb-api (`-m ueb_api` 시험) |
| `UEB_BRAILLE_PATH` | 로컬 ueb 엔진 폴더 (`-m ueb_local` 시험) |
| `EN_BF_DATA_PATH` | 작업 공간 자료 폴더(동화책 · 시험 원고). 없으면 그 시험은 건너뜀 |
| `LIBLOUIS_PATH` | 왕복 검증의 두 번째 역번역기(liblouis, 저장소에 넣지 않음) |

## 8. 도구 명령 (`en/`에서)

| 명령 | 하는 일 |
|---|---|
| `python -m en_braille_formats.pipeline 원고.docx [출력폴더] --pdf 인쇄.pdf [--local]` | 파일 하나 → `<slug>.brf` + `.report.json` (ko CLI 와 같은 자리) |
| `python eval/audit.py brf --save 이름` → `--diff 이름` | BRF가 바뀌면 안 되는 고침의 전후 대조(골든 · 시험 원고). 다르면 종료 코드 1 |
| `python eval/stats.py --write` | README 「시험」 표의 숫자 갱신 |
| `python corpus/build_rules.py` | `corpus/rules.jsonl` · `guideline_status.md` 다시 만들기 |
| `python tools/render_manuscript.py` | 시험 원고 한 권 → `out/`의 BRF · 보기 글 · IR |
| `python tools/fuzz_layout.py 1500` | 무작위 원고로 예외 · lint · 점자 보존 위반 세기 |
| `python tools/fuzz_math.py 300` | 수식 섞인 무작위 원고 (로컬 ueb) |
| `python eval/golden_sheet.py` · `golden_brf.py` · `golden_passing.py` | 골든 대조표 · 공식 BRF 대조 · 통과 목록 갱신 |
| `python eval/relayout.py` · `roundtrip.py` · `metrics_chart.py` | 다시 놓아 보기 · 왕복 검증 · 지표 그래프 |
| `python tools/dashboard_data.py` | 확인 대시보드 데이터 `dashboard/public/data.json` |

## 9. 확인 대시보드

`en/dashboard/`(Vite 앱)에서 `npm install` → `npm run data` → `npm run dev`(http://127.0.0.1:5500/).
화면은 원문(블록 종류) · 점역(서식 전) · 40칸 × 25줄 지면 세 곳이고, 낱말 · 줄 · 블록에 커서를 올리면 세 곳의 같은 자리가 함께 칠해집니다.
아래 「검증」 패널은 lint · 점자 보존 · 알림 · 골든 대조를 보이고, 누르면 그 쪽의 줄과 칸으로 갑니다. 「판정」은 쪽마다 맞음/틀림/질문을 받아 파일로 내보냅니다(정답은 바꾸지 않음).
검사 계산은 모두 파이썬이 하고 화면은 보이기만 합니다. 골든 문서는 원고가 아니라 「예시 조각 대조」로 보입니다([golden_review.md](golden_review.md)).

## 10. 어디를 고치면 무엇이 바뀌나

| 바꾸고 싶은 것 | 고칠 곳 | 함께 볼 시험 |
|---|---|---|
| 칸 수 · 줄 수 · 시작 · 이월 칸 · 앞뒤 빈 줄 | `data/standard.toml` (코드 아님) | `test_config.py`, `test_blocks.py`, `test_rule_coverage.py` |
| 원고 요소 → IR | `document.build_ir` | `test_document.py`, `test_docx_only_pages.py` |
| 원본 쪽 경계 · 쪽 번호 읽기 | `structure/pdfpages.py` | `test_pdfpages.py`, `test_page_number_fixes.py`, `test_page_start_symbols.py`, `test_book.py`, `test_manuscript.py` |
| 줄을 바꿀 자리 · 긴 낱말 | `layout/lines.py` | `test_lines.py`, `test_long_words.py` |
| 쪽 번호 점자 | `layout/numbers.py` | `test_numbers.py`, 골든 Example 1-12 · 1-13 |
| 빈 줄 · 제목 넘김 · 쪽 바뀜 · 각주 · 권 끝 | `layout/paginator.py`의 해당 구역 | `test_pages.py`, `test_paginator.py` |
| 번호 자리 · running head | `layout/frame.py` | `test_pages.py` |
| 번역기 교체 | `translate.py`에 `translate(texts)`를 가진 클래스 | `test_dict_translator.py`, `test_ueb_api.py` |
| 알림 코드 | **만들지 않음** — 사용자에게 먼저 묻기 | `test_alerts.py` |

고친 뒤: `python -m pytest` → BRF가 바뀌면 안 되는 고침이면 `eval/audit.py brf --diff` → `tools/fuzz_layout.py 1500`.

## 11. 시험 지도

| 위치 | 무엇을 보나 |
|---|---|
| `tests/test_*.py` | 모듈별 동작. 도우미는 `helpers.py` |
| `tests/test_rule_coverage.py` | 규칙 하나에 시험 하나. 시험마다 `@pytest.mark.rule("R01-112")`로 근거 규칙 표시 |
| `tests/golden/*.toml` + `test_golden.py` | BANA 지침 예시와 줄 단위 비교 |
| `tests/test_boundary.py` | 층 규칙 |
| `tests/test_public_api.py` | 공개 계약 — ko 와 같은 이름 · 인자 · 반환 열쇠 · 실패 규약 |
| `tests/test_invariants.py` | 무작위 원고에서 늘 지킬 것(예외 없음, 칸 · 줄 수, 쪽 번호) |
| `tests/test_boxes.py` | 상자(7장): 선 모양 · 빈 줄 · 상자 안 상자, 쪽의 모든 자리에서 위 · 아래 상자선 붙들기, 무작위 상자 원고, IR · 원고 읽기 · PDF 쪽 맞추기 · 되찾기 |
| `tests/test_guideline_refs.py` · `test_corpus_schema.py` | 규칙 근거 참조, `corpus/rules.jsonl`이 `corpus/schema.json`을 따름 |
| `tests/test_manuscript.py`, `-m ueb_api`, `-m ueb_local` | 시험 원고 한 권, 실제 ueb-api, 로컬 엔진 |

시험 숫자는 [README 「시험」](../README.md#시험) 한 곳에만 둡니다(`eval/stats.py --write`).

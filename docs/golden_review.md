# 골든 정답 검수 요청

골든 정답은 이후 모든 단계의 「끝났다의 기준」이 됩니다. 사람이 원본 PDF와 대조해 확인한 정답만 통과로 봅니다.
확인한 파일은 `review.verified = true`, `checked_by`, `checked_on`을 채웁니다(형식: `tests/golden/README.md`).

## 확인할 것

1. `brf` 값이 PDF의 점자와 같은가 (칸 수, 글자)
2. `print`·`label`이 예시 표의 칸과 맞게 짝지어졌는가
3. `rules`의 규칙 번호가 그 칸이 보여 주는 규정과 맞는가
4. `note`의 [확인 필요]에 대한 의견

## 요청 목록

| 파일 | 예시 | PDF 쪽 | 칸 수 | 작성 대조 | 검수 | 질문 |
|---|---|---|---|---|---|---|
| `tests/golden/example_1_12.toml` | Example 1-12 | 01장 1-16 | 12 | 2026-12-15 통합본=PDF, 차이 없음 | 대기 | – |
| `tests/golden/example_1_13.toml` | Example 1-13 | 01장 1-16 | 5 | 2026-12-15 통합본=PDF, 차이 없음 | 대기 | Q1 |
| `tests/golden/example_1_3.toml` | Example 1-3 | 01장 1-7 | 5줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_1_4.toml` | Example 1-4 | 01장 1-8 | 4줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q2 |
| `tests/golden/example_1_5.toml` | Example 1-5 | 01장 1-8 | 3줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_1_7.toml` | Example 1-7 | 01장 1-10 | 1줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q3 |
| `tests/golden/example_1_8.toml` | Example 1-8 | 01장 1-10 | 2줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q4 |
| `tests/golden/example_1_9.toml` | Example 1-9 | 01장 1-12 | 3줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_1_10.toml` | Example 1-10 | 01장 1-13 | 8줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q5 |
| `tests/golden/sample_1_1_top.toml` | Sample 1-1 (쪽 첫머리) | 01장 1-21 | 10줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/sample_1_1_mid.toml` | Sample 1-1 (쪽 가운데) | 01장 1-21 | 11줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/sample_1_3.toml` | Sample 1-3 | 01장 1-23 | 6줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/sample_1_4.toml` | Sample 1-4 | 01장 1-24 | 3줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/sample_1_2.toml` | Sample 1-2 | 01장 1-22 | 8줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_4_2.toml` | Example 4-2 | 04장 4-3 | 3줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q6 |
| `tests/golden/example_4_3.toml` | Example 4-3 | 04장 4-4 | 5줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_4_4.toml` | Example 4-4 | 04장 4-4 | 2줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_4_5.toml` | Example 4-5 | 04장 4-5 | 6줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q7 |
| `tests/golden/example_4_8.toml` | Example 4-8 | 04장 4-7 | 2줄 | 2026-12-15 PDF 칸 대조 | 대기 | Q8 |
| `tests/golden/example_4_14.toml` | Example 4-14 | 04장 4-11 | 4줄 | 2026-12-15 PDF 칸 대조 | 대기 | – |
| `tests/golden/example_8_2.toml` | Example 8-2 | 08장 8-3 | 7줄 | 2026-12-21 PDF 텍스트 층 대조, 공식 BRF 같음 | 대기 | – |
| `tests/golden/example_8_3.toml` | Example 8-3 | 08장 8-4 | 7줄 | 2026-12-21 PDF 텍스트 층 대조, 공식 BRF 같음 | 대기 | – |
| `tests/golden/example_16_7.toml` | Example 16-7 | 16장 16-6 | 10줄 | 2026-12-21 PDF 텍스트 층 대조, 공식 BRF 같음 | 대기 | – |
| `tests/golden/example_16_9.toml` | Example 16-9 | 16장 16-7 | 7줄 | 2026-12-21 PDF 텍스트 층 대조, 공식 BRF 같음 | 대기 | – |
| `tests/golden/example_16_11.toml` | Example 16-11 | 16장 16-9 | 9줄 | 2026-12-21 PDF 텍스트 층 대조, 공식 BRF 같음 | 대기 | – |

## 질문

- **Q1 (Example 1-13 마지막 줄)** 인쇄 `Reference 1-a6` → `R1-aR6`(`,r#a-a,r#f`).
  이어지는 쪽 글자 `a`가 범위의 끝 쪽(6)에만 붙고 `R`이 되풀이됩니다. 이 꼴이 "1쪽부터 6쪽의 이어지는 쪽까지"를 묶은
  결합 번호라는 해석이 맞는지 확인 부탁드립니다. 엔진 입력 모양은 이 답을 보고 1-3에서 정합니다.
- **Q2 (Example 1-4 25줄)** 권 끝 문구 `@.<,5d ( ,volume #c@.>`(22칸) 앞 빈칸이 PDF에서 8칸입니다. 같은 문구를 가운데 둔
  Example 1-3과 다른 가운데 정렬 예시(1-6, Sample 1-2·1-3·1-5)는 모두 (40 − 길이) ÷ 2(나머지 버림) = 9칸이라 엔진은 9칸을 냅니다.
  8칸이 25줄의 점자 쪽 번호 자리를 뺀 가운데 정렬 때문인지 확인 부탁드립니다.
  (12-21) BANA 공식 BRF(01장 점자 23쪽 9줄, 해시 대조로 발행본과 같음 확인)도 8칸입니다. PDF와 점역본이 같으므로 옮겨 적기 문제가 아니라 해석 질문으로 남깁니다 — `docs/golden_basis.md`.
- **Q3 (Example 1-7)** PDF에서 원본 쪽 번호 `#c`가 38~39칸에 있어 오른쪽 끝(40칸)에서 1칸 모자랍니다. 엔진은 39~40칸에 둡니다.
  인쇄상의 어긋남으로 보고 번호 자리는 비교에서 뺐습니다.
- **Q4 (Example 1-8)** PDF의 첫 줄이 1칸에서 시작합니다(들여쓰기 없음). 단락 첫머리 대문자 예시라 블록 단락(1-1)으로 입력했습니다.
  들여쓴 단락(3-1)으로 보아야 하는지 확인 부탁드립니다.
  (12-21) BANA 공식 BRF(01장 점자 29쪽 5줄)는 첫 줄이 `,,,,! old woman …`로 PDF(`,,,! old woman …`)보다 쉼표(점 6)가 하나 많습니다.
  대문자 구절 표시 `,,,` 뒤에 대문자 표시 `,`가 또 붙은 꼴이라 BRF 쪽의 잘못으로 보이고, 정오표(2024)에는 없습니다.
  근거 문서(`docs/golden_basis.md` 4절)대로 **PDF를 따르고** 골든은 그대로 둡니다(`scripts/golden_brf.py`).
- **Q5 (Example 1-10)** 쪽 바뀜 표시 뒤의 지시문(directions, 10장 범위 밖)을 cell-5 제목으로 대신 입력했습니다. 하위 목록 줄은
  중첩 목록(범위 밖)이라 비교하지 않습니다.
- **Q6 (Example 4-2)** 제목 `By Any Other Name`과 저자 `Santha Rama Rau` 사이에 PDF는 빈 줄을 둡니다. 이 예시는 §4.3.3
  「연결된 제목 사이에는 빈 줄을 넣지 않는다」(R04-009, 규칙 노트의 예: 제목과 저자) 바로 뒤에 있고, 같은 절의 Example 4-3·4-4와
  Sample 1-3은 빈 줄이 없습니다. 엔진은 이어진 가운데 제목 사이에 빈 줄을 두지 않으므로 2·3줄은 비교에서 뺐습니다(알려진 차이).
  제목과 저자를 「연결되지 않은 제목」으로 보아야 하는지, 그렇다면 IR에서 연결 여부를 어떻게 받을지 확인 부탁드립니다.
  (12-21) BANA 공식 BRF(04장 점자 11쪽 12~14줄)도 제목과 저자 사이에 빈 줄을 둡니다. PDF와 같아 해석 질문으로 남깁니다 — `docs/golden_basis.md`.
  (12-21 다시 놓아 보기) Sample 4-1(공식 BRF 04장 점자 28쪽 1~4줄)도 같은 물음입니다. 연결된 제목 `Section 37.2`·`The Immune System`
  사이에는 빈 줄이 없고, 그 뒤 따로 선 가운데 제목 `Reading Preview` 앞에는 빈 줄이 있습니다. 엔진은 가운데 제목 둘이 이어지면 모두 연결된
  제목으로 보아 이 빈 줄을 빼므로, 「연결된 제목」과 「이어서 놓인 다른 제목」을 무엇으로 가르는지(그리고 IR에서 어떻게 받을지) 함께 여쭙니다.
  답이 올 때까지 엔진은 그대로 둡니다(사용자 결정, `out/relayout_대조.md`의 Sample 4-1 조각 1).
- **Q7 (Example 4-5)** PDF 1~3줄은 연습 문제 서식(1-3, 10장 범위 밖)이라 앞 채움으로 바꾸고 쪽 바뀜 표시 줄부터 비교합니다.
- **Q8 (Example 4-8)** 두 줄로 나뉜 가운데 제목의 나눌 자리를 엔진은 「줄 수는 그대로, 가장 긴 줄이 가장 짧게」로 정합니다(R04-023).
  「논리적인 자리」(R04-023 후단)는 엔진이 판단하지 않습니다. 이 방식이 괜찮은지 의견 부탁드립니다.
- 모든 layout 정답은 예시 조각이 PDF와 같은 줄에 오도록 앞 채움(`x` 낱말)을 넣었고, 사전의 원문 영어는 예시에 없어 열쇠로만 씁니다.

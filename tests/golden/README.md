# 골든 정답 파일 형식 (할 일 1-5a)

BANA *Braille Formats 2016* 지침 예시를 정답으로 옮긴 파일입니다. **파일 하나에 예시 하나**를 담습니다.
형식 검사는 `tests/test_golden_format.py`가 하고, 엔진 출력과의 비교는 해당 모듈을 만드는 할 일(예: 1-3 `numbers`)의 시험이 합니다.

## 원칙

- 정답이 왜 정답인지(규범·사본·옮겨 적기의 세 층, 공식 파일 해시 대조, 공식 BRF를 보조 증인으로 쓰는 법)는 [`docs/golden_basis.md`](../../docs/golden_basis.md)에 있습니다.
- 칸 위치와 글자는 **원본 PDF가 정답**입니다. 통합본(md)은 참고만 하고, 다르면 PDF를 따르고 `source.pdf_check`와 `docs/decisions.md`에 적습니다.
- 정답 점자는 **유니코드 점자**(U+2800~U+28FF, 빈칸 U+2800)로 둡니다. 원문이 BRF(ASCII)이면 `brf`에 원문을 그대로 두고,
  `expected`에 North American Braille ASCII 문자표로 바꾼 값을 둡니다. 둘이 맞는지는 형식 검사가 확인합니다.
- 사람이 확인하지 않은 정답은 `review.verified = false`입니다. 이때 엔진 비교 시험은 `xfail`로 두고 통과로 보고하지 않습니다.
- **통과 목록** `passing.txt`: 대조 전이라도 한 번 통과한 시험 이름을 적어 둡니다. 목록에 있는 시험은 `xfail`이 아니라
  반드시 통과해야 하는 시험이 되어, 엔진 변경으로 깨지면 실패로 잡힙니다(회귀 방지). 규칙 집계는 여전히 「대조 전」으로 따로 셉니다
  (`unverified` 표시). 더하기는 `uv run python scripts/golden_passing.py --write`, 빼기는 사람이 줄을 지우고 커밋 메시지에 까닭을 적습니다.
- 정답을 엔진 출력에 맞춰 고치지 않습니다. 정답이 틀렸다고 보면 근거(PDF 쪽)와 함께 사용자에게 묻습니다.
- 파일 이름: `example_1_12.toml`(Example 1-12), `sample_1_3.toml`(Sample 1-3).

## 공통 머리

```toml
schema = 1                 # 형식 판
kind = "numbers"           # numbers(쪽 번호 문자열) | layout(줄 배치)
rules = ["R01-122", …]     # 이 파일이 검증하는 규칙 번호 전부. 시험의 @pytest.mark.rule로 옮김

[source]
example = "Example 1-12: …"          # 지침의 예시 이름
compiled = "통합본:858"              # 통합본 줄
pdf = "01_Basic Principles and General Formats.pdf"
pdf_page = "1-16"                    # PDF에 찍힌 쪽 번호
pdf_check = "날짜 확인자: 대조 방법과 결과(통합본과 다른 점)"

[review]
verified = false           # 검수자 확인 뒤 true
checked_by = ""            # verified = true이면 필수
checked_on = ""            # YYYY-MM-DD
note = ""
```

## `kind = "numbers"` — 쪽 번호 문자열

예시의 표 한 칸이 `[[cases]]` 하나입니다.

| 키 | 필수 | 내용 |
|---|---|---|
| `id` | ○ | 파일 안에서 겹치지 않는 이름. 예: `1-12-r1-print` (줄 r1, 열 print) |
| `column` | | 예시 표의 열 제목 |
| `print` | ○ | 인쇄본의 번호 표기 그대로 (예: `IV49-51`, `Reference a1-6`) |
| `label` | ○ | 예시가 보여 주는 점자 쪽 번호의 글자 표기 (예: `aIV49-51`, `R1-aR6`) |
| `cont` | | 이어지는 쪽 순번(0 = 첫 쪽, 1 = a, 2 = b …). 예시에서 분명하지 않으면 비우고 `note`에 적음 |
| `brf` | ○ | 원문 점자(BRF) |
| `expected` | ○ | 정답 유니코드 점자 |
| `rules` | ○ | 이 칸이 검증하는 규칙 번호 (머리 `rules`의 부분집합) |
| `note` | | 바꾼 점, [확인 필요] |
| `skip` | | 엔진 비교에서 빼는 까닭(검수 질문 등). 있으면 그 칸은 xfail |
| `skip_keep` | | `"text"`면 `skip` 줄이라도 앞뒤 빈칸을 뺀 글은 본 비교에 남김(칸 자리만 질문일 때, 12-21) |

`numbers` 함수의 입력 모양(인쇄 표기를 어떻게 나눠 넘길지)은 1-3에서 정합니다. 정답 파일은 원문을 그대로 담고,
1-3의 시험이 `print`·`cont`를 함수 입력으로 바꿉니다.

## `kind = "layout"` — 줄 배치 (1-5b부터)

예시는 쪽 전체가 아니라 조각이므로 **"줄 번호 + 줄 내용"** 단위로 비교합니다.

```toml
ir = '''
{"meta": {"language": "en", "title": null, "running_head": null},
 "body": [{"type": "page", "n": 21}, {"type": "para", "style": "indented", "text": "…"}]}
'''                                   # 입력 IR(JSON 그대로. 2차 기획서 2.2)

[config]                              # 설정 덮어쓰기 (없으면 비움). config/standard.toml과 같은 키
cells_per_line = 40

[[dictionary]]                        # 사전 번역기: 원문 → 점자 (블록 하나 = 항목 하나)
text = "…"
brf = "…"
expected = "⠠⠞…"

[[lines]]                             # 비교할 줄. 쪽은 1부터, 줄은 1~25
page = 1
line = 1
brf = "…"                             # 원문 줄(오른쪽 빈칸은 뺌)
expected = "⠀⠀⠠⠞…"                   # 줄 첫 칸부터 마지막 글자까지 (줄 끝 빈칸은 비교하지 않음)

ignore = ["1:25"]                     # 비교하지 않는 줄 "쪽:줄"과 그 까닭은 note에
```

- `[[lines]]`에 없는 줄은 비교하지 않습니다. 빈 줄을 비교하려면 `expected = ""`로 적습니다.
- `cells = "a-b"`가 있으면 그 칸만 비교하고, `brf`·`expected`는 **a칸부터의 글**입니다(예: 쪽 번호만 `cells = "38-40"`).
  예시가 쪽 번호 자리를 자리표시(`#,-`)로 두었거나 생략(444)한 줄에 씁니다.
- 줄에 `skip`이 있으면 정답과 엔진이 다르다고 알려진 줄(검수 질문)입니다. 본 비교에서 빼고 따로 xfail로 돌립니다.
  `skip_keep = "text"`를 더하면 칸 자리(예: 가운데 앞 빈칸 수)만 빼고, 그 줄에 그 글이 있는지는 본 비교에서 봅니다.
- 예시가 조각이라 원문 영어가 없으면 사전의 `text`는 읽을 수 있는 열쇠로만 쓰고, 예시 줄이 PDF와 같은 줄에 오도록
  줄을 꼭 채우는 `x` 낱말(앞 채움)을 넣습니다. 입력을 어떻게 만들었는지는 `ir_note`에 적습니다.
- `[options] end_statement`: 끝에 권 끝 문구를 놓을지(기본 false). `[config.*]`: 설정 덮어쓰기.

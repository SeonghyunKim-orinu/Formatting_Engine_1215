# 지침 조항 구현 현황

BANA *Braille Formats 2016*(통합본 `guideline_2016_text.md`) 활용 규칙마다 엔진이 무엇을 하는지, 무엇으로 확인하는지 적는다.
ko 의 `docs/guideline/guideline_status.md` 와 같은 꼴이다(12-24). 뼈대는 `corpus/rules.jsonl` 의 활용 규칙이다.

`python corpus/build_rules.py` 가 규칙 노트·시험 집계·코드 주석으로 다시 만든다. **완료 행은 통과한 시험에서**, 구현 위치는 엔진 코드의 규칙 번호 주석에서 뽑는다.
완료가 아닌 행의 상태·비고는 사람이 적은 것이라 다시 만들어도 그대로 남는다.

## 상태

| 상태 | 뜻 |
|---|---|
| 완료 | 이 규칙을 단언하는 시험(`@pytest.mark.rule`)이 통과한다. 골든은 지침 예시와 줄 단위로 맞춘다 |
| 일부 | 일부만 구현했거나 알려진 빈틈이 있다 |
| 구현·시험 없음 | 코드에 규칙 번호가 있으나 이 규칙을 겨눈 시험이 없다 |
| 미구현 | 엔진 범위인데 하는 일이 없다 |
| 사람 판단 | 전사자·원고를 읽는 사람이 정한다 |
| 범위 밖 | 엔진 몫이 아니다(1차 범위 밖 블록·설정, 번역기 몫, 엔진에서 생기지 않는 배치) |

비고가 「1차 범위 밖 —」로 시작하면 옛 분류 B(만들게 되면 시험할 것), 「엔진 몫 아님 —」로 시작하면 C(엔진 시험으로 확인할 수 없음)다. `eval/rule_coverage.py`·`eval/stats.py` 가 이것으로 센다.
심각도는 ko 와 같은 칸이지만 아직 매기지 않았다(모두 —).

## 고치는 법

- 규칙 판단(활용·포기)은 규칙 노트에서 고치고 `python docs/guideline/rules/tally.py`, 그다음 `python corpus/build_rules.py`.
- 시험을 더하면 `python corpus/build_rules.py` — 완료 행이 늘고 `corpus/rules.jsonl` 의 verified_by 가 바뀐다.
- 완료 아닌 행의 상태·비고는 이 파일에서 직접 고친다. `tests/test_guideline_refs.py` 가 행·구현 위치·시험이 실재하는지, 합계가 맞는지 확인한다.

## 집계

심각도: — 221

| 묶음 | 완료 | 일부 | 구현·시험 없음 | 미구현 | 사람 판단 | 범위 밖 | 계 |
|---|---|---|---|---|---|---|---|
| 01장 · 기본 원칙과 일반 서식 | 91 | 0 | 0 | 0 | 7 | 12 | 110 |
| 04장 · 제목 | 37 | 0 | 0 | 0 | 2 | 14 | 53 |
| 08장 · 목록 | 7 | 0 | 0 | 0 | 0 | 0 | 7 |
| 16장 · 주석 | 7 | 0 | 0 | 0 | 0 | 0 | 7 |
| 부록 B · 기관이 정하는 항목 | 3 | 0 | 0 | 0 | 0 | 0 | 3 |
| 부록 C · 빈 줄 총정리 | 33 | 0 | 0 | 0 | 0 | 8 | 41 |
| **합계** | 178 | 0 | 0 | 0 | 9 | 34 | 221 |

## 01장 · 기본 원칙과 일반 서식

| id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
|---|---|---|---|---|---|---|---|
| R01-001 | §1.1.1 | 지침에 없는 상황은 전사자가 경험과 판단으로 지침의 모범 사례를 응용해 처리한다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 전사자의 판단·원칙 — 엔진이 할 일 없음 | — |
| R01-002 | §1.1.2 | 점자 기호의 형성과 배치는 최신 UEB 규칙과 이 지침의 규칙을 따른다 | 완료 | `en_braille_formats/layout/braille_text.py:_ask_literal_misread`, `en_braille_formats/translate.py:_checked` | `tests/test_checks.py::test_preserve_catches_changed_cell`, `tests/test_checks.py::test_preserve_catches_lost_line` |  | — |
| R01-003 | §1.1.3 | 의뢰 기관이 줄 간격(2배 줄 띄기), 약자 사용 여부, 양면·단면 인쇄, 자료의 포함·제외, 인터라인 같은 서식을 요청할 … | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 의뢰 기관 요청 설정(2배 줄 띄기, 소모성 자료 수정)은 1차 설정에 없음 | — |
| R01-004 | §1.1.4 | 전사자는 본문을 편집하지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_text_kept_word_for_word_and_in_order` |  | — |
| R01-005 | §1.1.5 | 점자로 나타낼 수 없는 인쇄 서식이나 글꼴 속성은 전사자 주 등으로 독자에게 알린다 | 완료 | 없음 | `tests/test_rule_coverage_a.py::test_r01_005_untranscribable_print_material_is_reported` |  | — |
| R01-006 | §1.1.6 | 명료한 제시가 공간 절약보다 항상 우선한다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 전사자의 판단·원칙 — 엔진이 할 일 없음 | — |
| R01-007 | §1.1.7 | 전사 전에 인쇄물을 살펴 구조를 일관되게 정한다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 전사자의 판단·원칙 — 엔진이 할 일 없음 | — |
| R01-008 | §1.1.8 | 본문은 인쇄된 그대로 낱말과 순서를 유지해 옮긴다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_text_kept_word_for_word_and_in_order` |  | — |
| R01-009 | §1.1.8 | 여백에 있는 자료는 그 서식에 맞는 적절한 위치에 놓는다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 자료 식별과 배치는 원고를 읽는 사람·리더 몫(IR 블록 종류로 들어옴) | — |
| R01-010 | §1.1.9 | 소모성 자료(워크북 등)도 영구 자료와 같은 서식 지침을 따른다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 전사자의 판단·원칙 — 엔진이 할 일 없음 | — |
| R01-011 | §1.1.9 | 의뢰 기관이 소모성 자료에서 이름·날짜 칸 확보나 답 쓰기용 빈 줄 추가 같은 수정을 요구할 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 의뢰 기관 요청 설정(2배 줄 띄기, 소모성 자료 수정)은 1차 설정에 없음 | — |
| R01-012 | §1.1.10 | 인쇄물을 점자로 옮길 수 없으면(예: 거의 그림뿐인 책) 의뢰 기관에 알린다 | 완료 | 없음 | `tests/test_rule_coverage_a.py::test_r01_012_nothing_to_transcribe_is_an_engine_error` |  | — |
| R01-013 | §1.1.11 | 인쇄본의 러닝 헤더와 푸터(장 제목, 책 제목 등)는 점자에 옮기지 않는다 | 완료 | `en_braille_formats/document.py:read_document`, `en_braille_formats/structure/pdfpages.py:strip_furniture` | `tests/test_manuscript.py::test_manuscript_drops_header_and_footer`, `tests/test_page_label_forms.py::test_w45_decorated_page_numbers_are_read`, `tests/test_page_number_fixes.py::test_w23_chapter_title_line_is_not_a_page_number` 외 6 |  | — |
| R01-014 | §1.2.1 | 기술·전문 자료(뜨개질, 음악, 촉각 그래픽, 수학 등)는 해당 점자 부호와 지침에 훈련된 전사자만 맡는다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 기술 부호·전문 자료는 훈련된 전사자 몫(촉각 그래픽, IPA, 악보, 기술 부호 전문가) | — |
| R01-015 | §1.2.2 | 촉각 그래픽은 최신 촉각 그래픽 지침과 표준(Guidelines and Standards for Tactile Graphic… | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 기술 부호·전문 자료는 훈련된 전사자 몫(촉각 그래픽, IPA, 악보, 기술 부호 전문가) | — |
| R01-016 | §1.2.4 | 국제음성기호(IPA) 자료는 IPA 점자 지침을 따른다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 기술 부호·전문 자료는 훈련된 전사자 몫(촉각 그래픽, IPA, 악보, 기술 부호 전문가) | — |
| R01-017 | §1.2.5 | 악보는 현행 음악 점자 부호(Music Braille Code)를 따른다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 기술 부호·전문 자료는 훈련된 전사자 몫(촉각 그래픽, IPA, 악보, 기술 부호 전문가) | — |
| R01-018 | §1.2.6 | 책 전체에 걸친 수학·과학 내용은 의뢰 기관의 지정에 따라 UEB 또는 네메스 부호로 옮기고, 한 전사물 안에서는 일관되게 … | 완료 | 없음 | `tests/test_rule_coverage_a.py::test_r01_018_one_math_code_for_the_whole_transcription` |  | — |
| R01-019 | §1.2.3 | 영어 문맥 속 외국어에 약자 사용이 승인되어 있으므로 §1.16의 규칙으로 처리한다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 번역기(ueb-api) 몫 — 외국어 약자(§1.16)와 전사자 정의 기호(I4 결정: 그대로) | — |
| R01-020 | §1.3.1 | 수학·과학 용어와 표기가 가끔 나오는 책은 UEB를 기본 부호로 쓰고 일관되게 적용한다 | 완료 | 없음 | `tests/test_rule_coverage_a.py::test_r01_018_one_math_code_for_the_whole_transcription` |  | — |
| R01-021 | §1.3.2 | 기술 표기가 책 전체에 나오면 전사자 주 쪽(Transcriber's Notes page)에 그 사용을 알린다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 전사자 주·전사자 주 쪽을 엔진이 만들지 않음(1차 범위 밖) | — |
| R01-022 | §1.3.2 a | 기술 부호를 쓸 때는 부호를 아는 전문가의 도움을 구해 정확성을 확보한다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 기술 부호·전문 자료는 훈련된 전사자 몫(촉각 그래픽, IPA, 악보, 기술 부호 전문가) | — |
| R01-023 | §1.4.1 | 인쇄 용어와 무관하게 지침의 정의에 맞춰 자료를 목록, 열, 표 등으로 먼저 식별한 뒤 그 서식으로 옮긴다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 자료 식별과 배치는 원고를 읽는 사람·리더 몫(IR 블록 종류로 들어옴) | — |
| R01-026 | §1.5 | 비교육용 자료에서 기사·이야기의 끝을 표시하려면 점5 하나와 점2-5 12개로 된 종결선을 새 줄 가운데에 둔다 | 완료 | `en_braille_formats/layout/blocks.py:build_blocks`, `en_braille_formats/layout/paginator.py:_centered` | `tests/test_blocks.py::test_termination_line_centered_without_blank_lines`, `tests/test_page_labels.py::test_w52_termination_line_fits_a_narrow_page`, `tests/test_page_loss.py::test_p3_termination_line_is_never_divided` |  | — |
| R01-027 | §1.5 | 종결선 위아래에는 다른 서식(제목, 목록, 시 등)이 요구하지 않는 한 빈 줄을 넣지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_blocks.py::test_termination_line_centered_without_blank_lines` |  | — |
| R01-028 | §1.5 | 종결선 아래에 다음 제목과 본문 첫 줄이 들어갈 자리가 없으면 새 항목을 다음 쪽에서 시작한다 | 완료 | `en_braille_formats/ir/__init__.py:Break` | `tests/test_rule_coverage.py::test_new_item_after_termination_line_moves_when_no_room` |  | — |
| R01-042 | §1.6.5 | 각 권의 마지막 쪽에 권의 끝을 표시한다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_end_statement_after_one_blank_centered` | 골든 example_1_3 | — |
| R01-043 | §1.6.5 a | 각 권에 전사자 주 표시(`@.<` `@.>`)로 감싼 "End of Volume __" 문구를 가운데 정렬하고 번호를 붙여… | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_pages.py::test_end_statement_after_one_blank_centered` |  | — |
| R01-044 | §1.6.5 b | 마지막 권에는 전사자 주 표시로 감싼 "The End"를 가운데 정렬해 넣는다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_the_end_by_setting` | 골든 example_1_3 | — |
| R01-045 | §1.6.5 c | 권 끝 문구 앞에는 가능하면 빈 줄 하나를 둔다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_pages.py::test_end_statement_after_one_blank_centered` |  | — |
| R01-046 | §1.6.5 d | 본문이 쪽의 끝에서 둘째 줄(24줄)에서 끝나면 권 끝 문구를 마지막 줄(25줄)에 둘 수 있다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_text_ending_on_line_24_puts_statement_on_line_25_without_blank` | 골든 example_1_4 | — |
| R01-047 | §1.6.5 e | 본문이 25줄에서 끝나면 앞뒤에 빈칸 3칸 이상을 두고 같은 줄에 권 끝 문구를 이어 넣을 수 있다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_text_ending_on_line_25_shares_line_with_3_blanks` | 골든 example_1_5 | — |
| R01-048 | §1.6.5 f | 쪽 끝에 본문과 권 끝 문구가 함께 들어갈 자리가 없으면 본문 한 줄을 다음 쪽으로 넘긴다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:_carry_text_for_bottom` 외 2 | `tests/test_pages.py::test_heading_above_carried_line_moves_with_it`, `tests/test_pages.py::test_no_room_on_line_25_carries_one_text_line_to_next_page`, `tests/test_pages.py::test_two_line_heading_carried_keeps_braille` |  | — |
| R01-049 | §1.6.5 g | 용어집처럼 특수한 서식의 자료여도 권 끝 문구는 마지막 쪽에 넣는다 | 완료 | `en_braille_formats/layout/blocks.py:end_statement`, `en_braille_formats/layout/paginator.py:Ending`, `en_braille_formats/layout/paginator.py:end` | `tests/test_rule_coverage.py::test_end_statement_on_last_page_after_special_format` |  | — |
| R01-050 | §1.6.5 h | 희곡에서 "Curtain Falling" 같은 문구가 권의 마지막 글이면 권 끝 문구를 그 뒤에 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_end_statement_follows_closing_words_of_the_volume` |  | — |
| R01-051 | §1.7.1 | 기본 용지는 11½″×11″, 한 쪽 25줄, 한 줄 최대 40칸이며 줄 간격은 한 줄 띄기(single spacing)이다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_book.py::test_every_line_and_page_fits`, `tests/test_checks.py::test_lint_catches_too_long_line_and_too_many_lines`, `tests/test_config.py::test_r01_051_page_size` 외 2 |  | — |
| R01-052 | §1.7.1 a | 의뢰 기관이 쪽 크기와 줄 길이를 지정할 수 있다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_r01_051_page_size`, `tests/test_invariants.py::test_invariants_hold_on_result_pages` |  | — |
| R01-053 | §1.7.1 b | 의뢰 기관이 2배 줄 띄기(double-spacing)를 요청할 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 의뢰 기관 요청 설정(2배 줄 띄기, 소모성 자료 수정)은 1차 설정에 없음 | — |
| R01-064 | §1.8.1 | 각 권 점자 1쪽의 첫 줄부터 책 제목 전체(학년 표시, 부제, 시리즈명, 판 이름·번호 포함)를 넣는다 | 완료 | `en_braille_formats/ir/__init__.py:Meta`, `en_braille_formats/layout/paginator.py:open_page`, `en_braille_formats/review/unformat.py:_centered` 외 1 | `tests/test_book.py::test_title_on_first_braille_page`, `tests/test_pages.py::test_title_line_centered_with_print_number_then_blank` |  | — |
| R01-065 | §1.8.1 a | 제목은 1줄에서 가운데 정렬하고, 길면 필요한 만큼 다음 줄도 가운데 정렬한다 | 완료 | `en_braille_formats/layout/paginator.py:open_page` | `tests/test_pages.py::test_title_line_centered_with_print_number_then_blank` |  | — |
| R01-066 | §1.8.1 b | 제목의 대소문자는 인쇄본을 따른다 | 완료 | `en_braille_formats/layout/paginator.py:open_page` | `tests/test_rule_coverage.py::test_heading_capitals_and_punctuation_follow_print` |  | — |
| R01-067 | §1.8.1 c | 제목 앞에 빈칸을 3칸 이상 둔다 | 완료 | `en_braille_formats/layout/paginator.py:_centered`, `en_braille_formats/layout/paginator.py:open_page`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_pages.py::test_title_line_centered_with_print_number_then_blank` |  | — |
| R01-068 | §1.8.1 d | 제목 끝과 인쇄 쪽 번호 사이에 빈칸을 3칸 이상 둔다 | 완료 | `en_braille_formats/layout/paginator.py:open_page` | `tests/test_pages.py::test_title_line_centered_with_print_number_then_blank` |  | — |
| R01-069 | §1.8.1 e | 제목 정보 다음에 빈 줄 하나를 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:open_page` | `tests/test_pages.py::test_title_line_centered_with_print_number_then_blank` |  | — |
| R01-070 | §1.8.2 | 점자 러닝 헤드(running head)를 쓰려면 제목 쪽과 각 권 본문 첫 쪽을 제외한 모든 쪽의 첫 줄에 넣는다 | 완료 | `en_braille_formats/ir/__init__.py:Meta`, `en_braille_formats/layout/paginator.py:open_page`, `en_braille_formats/pipeline.py:_run` 외 1 | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_running_head_on_every_page_but_first_body_page` | 골든 example_1_7 | — |
| R01-071 | §1.8.2 | 러닝 헤드는 첫 줄의 쓸 수 있는 칸에서 가운데 정렬하며 줄 앞과 인쇄 쪽 번호 앞에 빈칸을 3칸 이상 남긴다 | 완료 | `en_braille_formats/layout/frame.py:running_head_line`, `en_braille_formats/layout/paginator.py:_centered`, `en_braille_formats/review/unformat.py:_centered` 외 1 | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_running_head_on_every_page_but_first_body_page` | 골든 example_1_7 | — |
| R01-072 | §1.8.2 a | 러닝 헤드 뒤에는 제목·목록 같은 다른 서식이 요구하지 않는 한 빈 줄을 넣지 않는다 | 완료 | `en_braille_formats/layout/paginator.py:_box_line`, `en_braille_formats/layout/paginator.py:block` | `tests/test_pages.py::test_heading_after_running_head_goes_on_line_3`, `tests/test_pages.py::test_no_blank_after_running_head_before_plain_paragraph`, `tests/test_pages.py::test_running_head_on_every_page_but_first_body_page` |  | — |
| R01-073 | §1.8.2 b | 러닝 헤드는 점자 한 줄로 제한하고 전사물의 모든 권, 모든 쪽에서 같은 낱말과 같은 대소문자를 쓴다 | 완료 | 없음 | `tests/test_pages.py::test_running_head_too_long_asks` |  | — |
| R01-074 | §1.8.2 c | 러닝 헤드는 인쇄 표제지의 제목으로 만든다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_running_head_is_an_option_made_from_the_title` |  | — |
| R01-075 | §1.8.2 d | 러닝 헤드의 대소문자는 인쇄본을 따른다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_running_head_capitals_follow_print` |  | — |
| R01-076 | §1.8.2 e | 제목이 러닝 헤드로 쓰기에 너무 길면 대소문자를 조정하거나 제목에서 핵심 낱말을 골라 쓴다 | 완료 | `en_braille_formats/layout/frame.py:apply` | `tests/test_rule_coverage_a.py::test_r01_076_too_long_running_head_is_asked` |  | — |
| R01-077 | §1.8.2 f | 〔2024 개정〕 러닝 헤드에 활자체·대문자 통과 표시나 부호 전환 표시를 쓸 때 그 표시를 끝맺지 않아도 된다 | 완료 | 없음 | `tests/test_revisions_2024.py::test_update1_running_head_braille_is_placed_as_translated` |  | — |
| R01-078 | §1.9.1 | 문단 첫머리의 대소문자는 인쇄본을 따른다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_text_kept_word_for_word_and_in_order` |  | — |
| R01-079 | §1.9.2 | 들여쓴 문단은 3-1 여백으로 쓴다 | 완료 | `en_braille_formats/document.py:add_text`, `en_braille_formats/document.py:build_ir`, `en_braille_formats/ir/__init__.py:Para` | `tests/test_blocks.py::test_indented_3_1_and_blocked_1_1_with_blank_before_blocked`, `tests/test_config.py::test_block_margins`, `tests/test_document.py::test_paragraph_style_follows_print_indent` 외 5 | 골든 example_1_3, sample_1_1_top | — |
| R01-080 | §1.9.3 | 들여쓰지 않은(blocked) 문단은 1-1 여백으로 쓴다 | 완료 | `en_braille_formats/document.py:add_text`, `en_braille_formats/document.py:build_ir`, `en_braille_formats/ir/__init__.py:Para` | `tests/test_blocks.py::test_indented_3_1_and_blocked_1_1_with_blank_before_blocked`, `tests/test_config.py::test_block_margins`, `tests/test_document.py::test_paragraph_style_follows_print_indent` 외 4 | 골든 example_1_8, example_4_14, sample_1_4 | — |
| R01-081 | §1.9.3 | 〔2024 개정〕 들여쓰지 않은 문단 앞에는 빈 줄 하나를 두되, cell-5 제목, cell-7 제목, 열린 상자선, 지시… | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_blocks.py::test_indented_3_1_and_blocked_1_1_with_blank_before_blocked`, `tests/test_blocks.py::test_no_blank_between_cell5_heading_and_blocked_para`, `tests/test_config.py::test_blank_between` 외 3 |  | — |
| R01-082 | §1.9.3 | 인쇄본 전체가 들여쓰지 않은 문단이면 들여쓴 문단(3-1)으로 바꾸고 이 변경을 전사자 주 쪽에 적는다 | 완료 | `en_braille_formats/layout/blocks.py:build_blocks` | `tests/test_blocks.py::test_all_blocked_becomes_indented_and_asks` |  | — |
| R01-083 | §1.9.4 | 목록이 아닌 번호·글자 붙은 문단은 인쇄본처럼 들여쓰거나 들여쓰지 않고 옮긴다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_numbered_paragraphs_that_are_not_lists_keep_print_indent` |  | — |
| R01-084 | §1.9.5 | 인쇄본이 빈 줄로 맥락의 끊김을 나타내면 점자에서도 빈 줄로 나타낸다 | 완료 | `en_braille_formats/ir/__init__.py:Break`, `en_braille_formats/layout/blocks.py:BlankLine`, `en_braille_formats/layout/paginator.py:blank_line` | `tests/test_blocks.py::test_context_break_as_blank_line`, `tests/test_page_loss.py::test_p1_page_with_only_blank_context_break_is_not_lost` |  | — |
| R01-085 | §1.9.5 | 인쇄본이 기호로 맥락의 끊김을 나타내면 점자 대응 기호를 별도 줄에 가운데 정렬해 넣는다 | 완료 | `en_braille_formats/document.py:add_text`, `en_braille_formats/ir/__init__.py:Break` | `tests/test_blocks.py::test_context_break_symbol_centered_on_own_line`, `tests/test_document.py::test_centered_symbol_line_is_context_break`, `tests/test_manuscript.py::test_manuscript_blocks` |  | — |
| R01-086 | §1.9.5 | 인쇄본이 기호를 여러 개 쓰면 기호 사이에 빈칸을 하나씩 둔다 | 완료 | `en_braille_formats/document.py:add_text`, `en_braille_formats/ir/__init__.py:Break` | `tests/test_blocks.py::test_context_break_symbol_centered_on_own_line`, `tests/test_document.py::test_centered_symbol_line_is_context_break` |  | — |
| R01-087 | §1.9.5 | 점자 대응 기호가 없는 인쇄 기호는 전사자가 정의한 기호로 나타낸다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — 번역기(ueb-api) 몫 — 외국어 약자(§1.16)와 전사자 정의 기호(I4 결정: 그대로) | — |
| R01-088 | §1.10.1 | 학습용(문법책, 철자책)이나 줄 번호 붙은 산문·시가 아니면 줄 끝에서 낱말을 나누지 않는다 | 완료 | `en_braille_formats/layout/lines.py:_break_points`, `en_braille_formats/layout/lines.py:make_line`, `en_braille_formats/layout/paginator.py:_centered` 외 4 | `tests/test_checks.py::test_heading_moves_when_first_word_does_not_fit_line_25`, `tests/test_fuzz_smoke.py::test_random_manuscript_with_translator_variants`, `tests/test_golden.py::test_golden_layout` 외 18 | 골든 example_1_8 | — |
| R01-089 | §1.10.1 | 붙임표가 든 복합어는 의뢰 기관의 재량으로 줄 사이에서 나눌 수 있다 | 완료 | `en_braille_formats/layout/lines.py:_break_points`, `en_braille_formats/layout/lines.py:make_line`, `en_braille_formats/lint.py:_hyphen_end_ok` 외 1 | `tests/test_lines.py::test_g7_no_break_after_com_contraction_at_word_start`, `tests/test_lines.py::test_g7_still_breaks_after_real_hyphen_inside_word`, `tests/test_lines.py::test_r01_089_hyphen_only_when_enabled` 외 10 |  | — |
| R01-090 | §1.10.1 | 학습용으로 낱말을 나눌 때는 인쇄본의 음절 나눔을 따른다 | 완료 | `en_braille_formats/layout/braille_text.py:Translation`, `en_braille_formats/layout/braille_text.py:_soft_hyphen_syllables`, `en_braille_formats/pipeline.py:_run` | `tests/test_word_division_print.py::test_n6_long_word_divides_at_print_soft_hyphen`, `tests/test_word_division_print.py::test_n6_sources_are_what_the_translator_got` |  | — |
| R01-091 | §1.10.1 | 인쇄 쪽 사이에서 낱말이 나뉘어 있으면 인쇄본을 따른다 | 완료 | `en_braille_formats/ir/__init__.py:para_chains`, `en_braille_formats/layout/braille_text.py:_apply_cont`, `en_braille_formats/layout/braille_text.py:_plan_requests` 외 3 | `tests/test_docx_only_pages.py::test_w39_matching_traces_still_ask_once_to_compare`, `tests/test_manuscript.py::test_manuscript_page_boundaries`, `tests/test_math_page_split.py::test_n1_math_span_may_cross_print_pages` 외 33 |  | — |
| R01-092 | §1.11.1 | 앞부분 쪽을 포함한 모든 인쇄 쪽 번호를 점자에 넣고, 위치는 1줄의 끝이다 | 완료 | `en_braille_formats/layout/blocks.py:_check_order`, `en_braille_formats/layout/frame.py:apply`, `en_braille_formats/layout/paginator.py:relabel` 외 6 | `tests/test_book.py::test_every_print_page_number_is_in_braille_in_order`, `tests/test_book.py::test_print_pdf_page_boundaries_match_page_map`, `tests/test_checks.py::test_lint_catches_wrong_print_page_number` 외 36 | 골든 example_1_7, sample_1_1_top | — |
| R01-093 | §1.11.1 | 점자 권에 포함되지 않는 책 끝의 본문 외 쪽(사진 출처 등)은 쪽 번호를 챙기지 않아도 된다 | 사람 판단 | `en_braille_formats/layout/frame.py:apply`, `en_braille_formats/lint.py:check` | 없음 | 엔진 몫 아님 — 본문 외 쪽을 점자 권에 넣을지는 사람이 정함(〔선택〕) — 넣지 않으면 IR에 없음 | — |
| R01-094 | §1.11.2 | 인쇄 쪽이 점자 쪽 맨 위에서 시작하면 쪽 번호를 1줄 오른쪽 끝에 맞추고, 본문(또는 러닝 헤드)과 쪽 번호 사이에 빈칸 … | 완료 | `en_braille_formats/layout/blocks.py:_check_label_room`, `en_braille_formats/layout/frame.py:_right`, `en_braille_formats/layout/frame.py:apply` 외 8 | `tests/test_page_labels.py::test_p3_long_but_usable_label_is_fine`, `tests/test_page_labels.py::test_p3_too_long_label_says_why`, `tests/test_page_labels.py::test_w52_block_start_beyond_label_room_moves_to_line_two` 외 10 |  | — |
| R01-095 | §1.11.3 | 새 인쇄 쪽이 점자 쪽 중간에서 시작하면 쪽 번호 앞에 쪽 바뀜 표시(점3-6 연속선)를 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:_indicator_at_top`, `en_braille_formats/layout/paginator.py:page_mark`, `en_braille_formats/review/unformat.py:unformat_pages` | `tests/test_book.py::test_every_print_page_number_is_in_braille_in_order`, `tests/test_golden.py::test_golden_layout`, `tests/test_invariants.py::test_invariants_hold_on_result_pages` 외 4 | 골든 example_1_9, sample_1_1_mid, sample_1_2 | — |
| R01-096 | §1.11.3 | 쪽 바뀜 표시는 쪽 번호와 같은 줄에서 왼쪽 여백부터 쪽 번호 끝(오른쪽 여백)까지 이어지고, 표시와 쪽 번호 첫 기호 사이… | 완료 | `en_braille_formats/layout/paginator.py:_indicator_at_top`, `en_braille_formats/layout/paginator.py:page_mark`, `en_braille_formats/lint.py:check` | `tests/test_checks.py::test_lint_catches_short_indicator`, `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_indicator_line_fills_from_left_margin_to_number` 외 1 | 골든 example_1_9, sample_1_1_mid | — |
| R01-097 | §1.11.3 a | 쪽 바뀜 표시가 있어도 빈 줄 사용 규칙은 바뀌지 않는다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered`, `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_golden.py::test_golden_layout`, `tests/test_relayout_fixes.py::test_r01_099_no_blank_after_indicator_for_continued_paragraph`, `tests/test_rule_coverage.py::test_page_change_does_not_change_blank_line_rules` | 골든 example_16_9, example_1_9 | — |
| R01-098 | §1.11.3 b | 인쇄 쪽 마지막 글 뒤에 원래 빈 줄이 오는 경우면 쪽 바뀜 표시 앞에 빈 줄을 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered`, `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_blank_before_indicator_after_list` | 골든 example_1_10, sample_1_1_mid | — |
| R01-099 | §1.11.3 c | 새 인쇄 쪽이 원래 앞에 빈 줄이 오는 서식으로 시작하면 쪽 바뀜 표시 뒤에 빈 줄을 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:_indicator_at_top`, `en_braille_formats/layout/paginator.py:_unnumbered`, `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_blank_after_indicator_before_list_or_heading`, `tests/test_relayout_fixes.py::test_r01_099_blank_after_unnumbered_indicator` 외 1 | 골든 example_16_9, example_1_10, example_4_5, sample_1_2 | — |
| R01-100 | §1.11.3 d | 쪽 바뀜 표시 앞뒤 모두 빈 줄이 필요하면 표시 뒤에는 빈 줄을 하나만 쓴다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered`, `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_blank_only_after_indicator_when_both_need_it` | 골든 example_1_10, example_4_5 | — |
| R01-101 | §1.11.3 e | 〔2024 개정〕 인쇄 쪽 번호에 쓴 활자체·대문자 통과·부호 전환 표시는 끝맺지 않아도 된다 | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_math_page_split.py::test_n1_math_span_may_cross_print_pages`, `tests/test_revisions_2024.py::test_update3_4_page_numbers_carry_no_indicators`, `tests/test_switch_for_notes.py::test_no_notes_switch_not_terminated` |  | — |
| R01-102 | §1.11.4 | 쪽 바뀜 표시와 본문 한 줄(제목 제외)이 들어갈 자리가 없으면 새 인쇄 쪽을 다음 점자 쪽에서 시작한다 | 완료 | `en_braille_formats/layout/paginator.py:page_mark`, `en_braille_formats/review/unformat.py:unformat_pages` | `tests/test_pages.py::test_no_room_for_indicator_and_one_line_starts_new_print_page_on_next_braille_page` |  | — |
| R01-103 | §1.11.4 | 쪽 바뀜 표시는 본문 한 줄 다음인 2줄, 또는 러닝 헤드와 본문 한 줄 다음인 3줄에 올 수 있다 | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_rule_coverage.py::test_heading_after_page_change_indicator_has_blank_before`, `tests/test_rule_coverage.py::test_indicator_on_line_3_after_running_head_and_one_line` |  | — |
| R01-104 | §1.11.5 a | 이미지가 쪽 번호를 가려 번호가 보이지 않는 쪽도 암시된 쪽 번호를 점자에 넣는다 | 완료 | `en_braille_formats/structure/pdfpages.py:_page_labels` | `tests/test_rule_coverage.py::test_page_number_hidden_by_picture_is_still_given` |  | — |
| R01-105 | §1.11.5 b | 앞부분 쪽 번호가 i나 1이 아닌 번호로 시작하면 번호가 암시된 것으로 보고 인쇄에 없어도 쪽 번호를 넣는다 | 완료 | `en_braille_formats/structure/pdfpages.py:_accept_bare`, `en_braille_formats/structure/pdfpages.py:_page_labels` | `tests/test_page_number_fixes.py::test_w23_short_document_with_one_small_number_still_implies_front_pages`, `tests/test_page_number_fixes.py::test_w31_title_page_roman_front_then_arabic_body`, `tests/test_rule_coverage.py::test_unprinted_numbers_before_first_printed_number_are_implied` |  | — |
| R01-106 | §1.11.6 a | 인쇄본에 쪽 번호가 없는 책이나 구간은 쪽 바뀜을 나타내는 점3-6 연속선을 줄 너비 전체에 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:_ask_lost_page`, `en_braille_formats/layout/paginator.py:_unnumbered` | `tests/test_pages.py::test_unnumbered_page_is_full_line_of_dots_3_6`, `tests/test_relayout_fixes.py::test_r01_099_blank_after_unnumbered_indicator` |  | — |
| R01-107 | §1.11.6 b | 쪽 번호가 없는 쪽에서도 점자 쪽 번호는 계속 매긴다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered` | `tests/test_pages.py::test_unnumbered_page_is_full_line_of_dots_3_6` |  | — |
| R01-108 | §1.11.6 c | 쪽 바뀜 표시가 25줄에 떨어지면 다음 점자 쪽으로 옮긴다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered` | `tests/test_pages.py::test_unnumbered_indicator_on_line_25_moves_to_next_page_line_1` |  | — |
| R01-109 | §1.11.6 d | 러닝 헤드를 쓰지 않으면 쪽 바뀜 표시를 1줄에 둘 수 있다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered` | `tests/test_pages.py::test_unnumbered_indicator_on_line_25_moves_to_next_page_line_1` |  | — |
| R01-110 | §1.11.6 e | 쪽 바뀜 표시가 점자 쪽 맨 위에 오고 러닝 헤드를 쓰면 표시를 2줄에 두고, 러닝 헤드와 표시 사이에 빈 줄은 필요 없다 | 완료 | `en_braille_formats/layout/paginator.py:_unnumbered` | `tests/test_rule_coverage.py::test_unnumbered_indicator_at_top_goes_on_line_2_under_running_head` |  | — |
| R01-111 | §1.11.7 a | 인쇄 쪽 내용이 여러 점자 쪽으로 이어지면 이어지는 쪽마다 1줄 오른쪽 끝에 같은 인쇄 쪽 번호를 넣는다 | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/paginator.py:_label`, `en_braille_formats/layout/paginator.py:open_page` 외 1 | `tests/test_golden.py::test_golden_numbers`, `tests/test_pages.py::test_print_page_number_on_line_1_and_continuation_letter`, `tests/test_skeleton.py::test_page_numbers` | 골든 example_1_12, example_1_13 | — |
| R01-112 | §1.11.7 b | 이어지는 쪽 번호 앞에 띄지 않고 a(첫째), b(둘째)…를 붙이되 1급 표시는 쓰지 않고, 본문과 번호 사이 빈칸 3칸 이… | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/numbers.py:cont_letters` | `tests/test_golden.py::test_golden_numbers`, `tests/test_numbers.py::test_r01_112_113_continuation_letters`, `tests/test_pages.py::test_print_page_number_on_line_1_and_continuation_letter` 외 1 | 골든 example_1_12, example_1_13 | — |
| R01-113 | §1.11.7 c | 이어지는 쪽이 z를 넘으면 aa, bb처럼 겹글자를 쓴다 | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/numbers.py:cont_letters` | `tests/test_numbers.py::test_r01_112_113_continuation_letters` |  | — |
| R01-114 | §1.11.8 | 본문 첫 쪽이 i, I, 1이나 다른 논리적 순서의 번호로 시작하지 않으면 앞선 쪽을 포함하는 결합 쪽 번호(예: i-v, … | 완료 | `en_braille_formats/layout/numbers.py:_part` | `tests/test_golden.py::test_golden_layout`, `tests/test_golden.py::test_golden_numbers`, `tests/test_rule_coverage_a.py::test_r01_114_first_page_combined_number_at_right_margin` | 골든 example_1_12, sample_1_3 | — |
| R01-115 | §1.11.8 | 로마 숫자와 아라비아 숫자처럼 서로 다른 번호 체계는 결합하지 않는다 | 완료 | `en_braille_formats/ir/__init__.py:_node`, `en_braille_formats/ir/__init__.py:numbering_system`, `en_braille_formats/layout/numbers.py:_part` 외 3 | `tests/test_page_loss.py::test_p1_empty_page_before_other_numbering_system_is_not_lost`, `tests/test_review_fixes.py::test_g2_different_numbering_systems_are_not_combined`, `tests/test_review_fixes.py::test_g6_ir_accepts_same_system_combined_page` 외 2 |  | — |
| R01-116 | §1.11.8 a | 결합 쪽 번호는 처음 번호와 본문이 실제 시작하는 쪽 번호를 합쳐 오른쪽 끝에 두고, 이어지는 쪽에는 실제 쪽 번호만 쓴다(… | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/numbers.py:print_label`, `en_braille_formats/layout/paginator.py:_label` | `tests/test_golden.py::test_golden_layout`, `tests/test_golden.py::test_golden_numbers`, `tests/test_pages.py::test_combined_number_then_continuation_uses_actual_page` | 골든 example_1_12, sample_1_3 | — |
| R01-117 | §1.11.8 b | 책 제목, 부, 단원, 장 제목만 있는 쪽은 뒤따르는 본문과 한 점자 쪽에 합치고 결합 쪽 번호로 나타낸다 | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/paginator.py:merge_empty_pages` | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage_a.py::test_r01_117_heading_only_page_combines_with_following_text`, `tests/test_rule_coverage_a.py::test_r01_117_not_combined_across_numbering_systems` 외 1 | 골든 sample_1_3 | — |
| R01-118 | §1.11.8 c | 점자판에서 생략한 인쇄 쪽 전체도 결합 쪽 번호에 포함한다(예: 25-29) | 완료 | `en_braille_formats/layout/numbers.py:_part` | `tests/test_numbers.py::test_combined_and_facing`, `tests/test_pages.py::test_combined_number_then_continuation_uses_actual_page` |  | — |
| R01-119 | §1.11.8 d | 빈 쪽이나 설명 없는 삽화만 있는 쪽은 다음에 글이 나오는 쪽과 결합 쪽 번호로 합친다 | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/paginator.py:_ask_lost_page`, `en_braille_formats/layout/paginator.py:_combinable` 외 1 | `tests/test_invariants.py::test_q9_lost_print_pages_are_asked`, `tests/test_page_loss.py::test_p1_empty_and_image_pages_before_unnumbered_page_are_not_lost`, `tests/test_page_loss.py::test_p1_empty_page_before_other_numbering_system_is_not_lost` 외 4 |  | — |
| R01-120 | §1.12.1 | 마주 보는 두 쪽에 걸쳐 읽고 다른 글이 없는 자료는 한 인쇄 쪽처럼 다루고 결합 쪽 번호(예: 44-45)를 오른쪽 끝에 … | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/paginator.py:_label` | `tests/test_golden.py::test_golden_layout`, `tests/test_numbers.py::test_combined_and_facing`, `tests/test_pages.py::test_facing_pages_keep_combined_number_on_continuation` | 골든 sample_1_4 | — |
| R01-121 | §1.12.1 | 이 경우 이어지는 쪽에도 결합 쪽 번호를 붙인다(a44-45, b44-45) | 완료 | `en_braille_formats/layout/numbers.py:_part`, `en_braille_formats/layout/paginator.py:_label` | `tests/test_golden.py::test_golden_layout`, `tests/test_numbers.py::test_combined_and_facing`, `tests/test_pages.py::test_facing_pages_keep_combined_number_on_continuation` | 골든 sample_1_4 | — |
| R01-122 | §1.13.1 a | 연속하는 쪽을 가리키는 글자·숫자 조합 쪽 번호(S1, IV1, 6-1)는 오른쪽 끝에 둔다 | 완료 | `en_braille_formats/layout/numbers.py:_label`, `en_braille_formats/layout/numbers.py:_part` | `tests/test_golden.py::test_golden_numbers`, `tests/test_rule_coverage.py::test_letter_number_page_number_at_right_margin` | 골든 example_1_12, example_1_13 | — |
| R01-123 | §1.13.1 b | 쪽 번호의 순서는 인쇄본을 따르고 필요하면 이어지는 쪽 글자를 쓴다 | 완료 | `en_braille_formats/layout/numbers.py:_label`, `en_braille_formats/layout/numbers.py:_part` | `tests/test_golden.py::test_golden_numbers`, `tests/test_rule_coverage.py::test_page_numbers_follow_print_order_with_continuation_letters` | 골든 example_1_12 | — |
| R01-124 | §1.13.1 c | 인쇄의 하이픈은 생략하고 이 변경을 전사자 주로 알린다 | 완료 | `en_braille_formats/layout/blocks.py:_check_label_words`, `en_braille_formats/layout/numbers.py:_label`, `en_braille_formats/layout/numbers.py:_part` 외 1 | `tests/test_golden.py::test_golden_numbers`, `tests/test_numbers.py::test_r01_124_hyphen_reported`, `tests/test_rule_coverage_a.py::test_r01_124_omitted_print_hyphen_is_reported` | 골든 example_1_12 | — |
| R01-125 | §1.13.1 d | 쪽 번호 앞의 낱말은 알맞은 대문자 한 글자로 바꾸고(Reference 1은 R1) 이 변경을 전사자 주 쪽에 적는다 | 완료 | `en_braille_formats/layout/blocks.py:_check_label_words`, `en_braille_formats/layout/numbers.py:_label`, `en_braille_formats/layout/numbers.py:_part` 외 1 | `tests/test_golden.py::test_golden_numbers`, `tests/test_rule_coverage_a.py::test_r01_125_change_is_reported_for_transcribers_notes_page`, `tests/test_rule_coverage_a.py::test_r01_125_word_before_number_becomes_capital_letter` | 골든 example_1_13 | — |
| R01-126 | §1.13.1 e | 차례나 색인에서 쪽 번호를 가리킬 때도 같은 방법을 쓰고 이어짐 표시는 쓰지 않는다 | 범위 밖 | `en_braille_formats/layout/numbers.py:_part` | 없음 | 1차 범위 밖 — 차례·색인은 1차 범위 밖(앞부분·표제지 Won't) | — |
| R01-136 | §1.15.1 | 전사자 생성 쪽과 앞부분 쪽을 포함한 모든 쪽에 점자 쪽 번호를 붙인다 | 완료 | `en_braille_formats/layout/numbers.py:braille_label` | `tests/test_pages.py::test_empty_document_still_makes_page_1` |  | — |
| R01-137 | §1.15.1 a | 점자 쪽 번호는 점자 쪽의 마지막 줄 오른쪽 끝에 둔다 | 완료 | `en_braille_formats/layout/frame.py:apply`, `en_braille_formats/layout/numbers.py:braille_label`, `en_braille_formats/layout/paginator.py:_fits_fresh_page` 외 2 | `tests/test_checks.py::test_lint_catches_missing_or_crowded_braille_page_number`, `tests/test_golden.py::test_golden_layout`, `tests/test_numbers.py::test_braille_page_numbers` 외 2 | 골든 example_1_4 | — |
| R01-138 | §1.15.1 b | 전사자 생성 쪽의 점자 쪽 번호 앞에는 t를 붙인다 | 완료 | `en_braille_formats/layout/numbers.py:braille_label` | `tests/test_numbers.py::test_braille_page_numbers` |  | — |
| R01-139 | §1.15.1 c | 인쇄 앞부분 쪽의 점자 쪽 번호 앞에는 p를 붙인다 | 완료 | `en_braille_formats/layout/numbers.py:braille_label` | `tests/test_numbers.py::test_braille_page_numbers` |  | — |
| R01-140 | §1.15.1 d | 각 권의 본문은 점자 쪽 1번에서 시작한다 | 완료 | `en_braille_formats/layout/numbers.py:braille_label` | `tests/test_pages.py::test_empty_document_still_makes_page_1` |  | — |
| R01-141 | §1.15.1 e | 단면 점자에서는 모든 쪽에 점자 쪽 번호를 표시한다 | 완료 | `en_braille_formats/layout/numbers.py:braille_label` | `tests/test_pages.py::test_long_paragraph_fills_pages_in_order` |  | — |
| R01-143 | §1.15.1 g | 점자 쪽 번호 앞에는 빈칸을 3칸 이상 둔다 | 완료 | `en_braille_formats/layout/frame.py:_right`, `en_braille_formats/layout/frame.py:apply`, `en_braille_formats/layout/numbers.py:braille_label` 외 4 | `tests/test_checks.py::test_lint_catches_missing_or_crowded_braille_page_number`, `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_long_paragraph_fills_pages_in_order` | 골든 example_1_4 | — |
| R01-144 | §1.15.1 h | 〔2024 개정〕 점자 쪽 번호에 쓴 활자체·대문자 통과·부호 전환 표시는 끝맺지 않아도 된다 | 완료 | 없음 | `tests/test_revisions_2024.py::test_update3_4_page_numbers_carry_no_indicators` |  | — |
| R01-158 | §1.18 | 〔2024 개정〕 목록, 상자, 시 등 뒤에 빈 줄이 와야 하는데 그 글이 점자 쪽 24줄이나 25줄에서 끝나면 필요한 빈 … | 완료 | `en_braille_formats/layout/paginator.py:Blanks`, `en_braille_formats/layout/paginator.py:_blank_before`, `en_braille_formats/layout/paginator.py:_indicator_at_top` 외 3 | `tests/test_golden.py::test_golden_layout`, `tests/test_paginator.py::test_list_ending_on_line_23_keeps_blank_on_line_24`, `tests/test_paginator.py::test_r01_158_list_ending_on_line_24_carries_blank_to_next_page` 외 1 | 골든 sample_1_1_top | — |

## 04장 · 제목

| id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
|---|---|---|---|---|---|---|---|
| R04-001 | §4.1.1 | 목차와 본문의 제목을 살펴 인쇄 제목의 위계를 점자에서도 같은 단계 구조로 재현한다 | 사람 판단 | `en_braille_formats/data/standard.toml` | 없음 | 엔진 몫 아님 — 전사자의 판단·원칙 — 엔진이 할 일 없음 | — |
| R04-002 | §4.1.1 | 비슷한 인쇄 제목은 번역물 전체에서 일관되게 같은 수준으로 처리한다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_same_print_heading_level_same_braille_heading_and_bold_ignored` |  | — |
| R04-003 | §4.2.1 | 가운데 정렬 제목은 인쇄본의 큰 절 제목에, cell-5·cell-7 제목은 큰 절 안의 소절 제목에 쓴다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_blocks.py::test_heading_levels_follow_config_order` |  | — |
| R04-004 | §4.2.1 | 인쇄 제목 수준이 셋을 넘으면 cell-7은 가장 낮은 수준에만 쓰고 가운데 정렬을 하위 수준까지 넓힌다 | 완료 | `en_braille_formats/config.py:heading_kinds` | `tests/test_heading_levels.py::test_four_levels_extend_centered_and_keep_cell7_for_the_lowest`, `tests/test_heading_levels.py::test_levels_are_counted_by_what_the_document_uses_not_the_numbers`, `tests/test_heading_levels.py::test_reader_closes_gaps_between_heading_levels` 외 1 |  | — |
| R04-005 | §4.2.2 | 점자 제목의 위계 순서는 가운데 정렬, cell-5, cell-7이다 | 완료 | `en_braille_formats/config.py:heading_kinds` | `tests/test_blocks.py::test_heading_levels_follow_config_order`, `tests/test_heading_levels.py::test_six_levels_lowest_two_are_cell5_and_cell7_rest_centered` |  | — |
| R04-006 | §4.3.1 | running head를 쓰지 않으면 제목을 점자 쪽 1줄에 놓을 수 있다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_paginator.py::test_heading_may_start_on_line_1_without_running_head` | 골든 example_4_2, sample_1_3 | — |
| R04-007 | §4.3.2 | running head를 쓰면 제목을 3줄에 놓는다 | 완료 | `en_braille_formats/layout/paginator.py:block` | `tests/test_pages.py::test_heading_after_running_head_goes_on_line_3` |  | — |
| R04-008 | §4.3.1 | 전사자 주가 빈 줄이 필요 없는 두 항목(예: cell-5 제목과 블록 단락) 사이에 오면 주 앞뒤에 빈 줄을 넣지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 전사자 주·전사자 주 쪽을 엔진이 만들지 않음(1차 범위 밖) | — |
| R04-009 | §4.3.3 | 서로 연결된 제목(예: 장 번호와 장 제목, 제목과 저자) 사이에는 빈 줄을 넣지 않는다 | 완료 | `en_braille_formats/review/roundtrip.py:Row`, `en_braille_formats/review/roundtrip.py:compare`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_config.py::test_blank_between`, `tests/test_golden.py::test_golden_layout` | 골든 example_4_3, example_4_4, sample_1_3 | — |
| R04-010 | §4.3.4 | 쪽 바뀜 표시(page change indicator) 바로 뒤에 오는 제목 앞에는 빈 줄을 하나 둔다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage.py::test_heading_after_page_change_indicator_has_blank_before` | 골든 example_4_5, sample_1_2 | — |
| R04-011 | §4.3.5 | 상자 윗선(top box line) 바로 뒤에 오는 제목 앞에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_boxes.py::test_heading_right_after_top_line_has_no_blank_before` |  | — |
| R04-012 | §4.3.6 | 주석 구분선(note separation line) 바로 뒤에 오는 제목 앞에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — **12-21 사용자 확인으로 A → C.** IR 각주에는 단락만 들어가 구분선 바로 뒤에 제목이 올 수 없음(엔진에서 생기지 않는 배치) | — |
| R04-013 | §4.3.7 | 제목의 대소문자는 인쇄를 따른다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage.py::test_heading_capitals_and_punctuation_follow_print` | 골든 example_4_2, example_4_4 | — |
| R04-014 | §4.3.7 | 가운데·cell-5·cell-7 제목의 글꼴 속성은 구별이 꼭 필요한 경우를 빼고 무시한다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_same_print_heading_level_same_braille_heading_and_bold_ignored` |  | — |
| R04-015 | §4.3.8 | 제목 안의 하이픈, 대시, 쌍점, 빗금 등 문장부호는 인쇄를 따른다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_heading_capitals_and_punctuation_follow_print` |  | — |
| R04-016 | §4.3.9 | 가운데·cell-5·cell-7 제목 뒤에는 같은 점자 쪽에 본문이 최소 한 줄 이어져야 한다 | 완료 | `en_braille_formats/layout/paginator.py:_box_carry_lines`, `en_braille_formats/layout/paginator.py:_first_item_fits`, `en_braille_formats/layout/paginator.py:_fits_fresh_page` 외 8 | `tests/test_boxes.py::test_heading_before_a_moved_box_goes_with_it`, `tests/test_checks.py::test_engine_moves_heading_to_keep_text_on_same_page`, `tests/test_checks.py::test_heading_before_page_change_keeps_text_on_same_page` 외 16 |  | — |
| R04-017 | §4.3.10 | 제목이 적용되는 본문이 다음 쪽으로 이어져도 제목을 반복하지 않는다 | 완료 | `en_braille_formats/layout/paginator.py:_keep_heading_with_text` | `tests/test_checks.py::test_engine_moves_heading_to_keep_text_on_same_page` |  | — |
| R04-018 | §4.4.1 | 가운데 정렬 제목은 앞뒤에 빈 줄을 하나씩 둔다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_centered_blocks`, `tests/test_golden.py::test_golden_layout` | 골든 example_4_14, example_4_3, sample_1_2, sample_1_3 | — |
| R04-019 | §4.4.1 a | 가운데 정렬 제목과 그에 딸린 상자 사이에는 빈 줄을 넣지 않는다 | 완료 | `en_braille_formats/ir/__init__.py:Box`, `en_braille_formats/layout/blocks.py:Block`, `en_braille_formats/layout/blocks.py:_add_box_node` 외 1 | `tests/test_boxes.py::test_related_heading_sits_on_top_line_without_blank` |  | — |
| R04-020 | §4.4.1 b | 목차 항목의 가운데 정렬 제목은 앞에만 빈 줄을 두고 뒤에는 두지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 차례·색인은 1차 범위 밖(앞부분·표제지 Won't) | — |
| R04-021 | §4.4.1 c | 알파벳순 참고 자료의 알파벳 구분 표제 앞뒤에는 빈 줄을 넣지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 알파벳순 참고자료·용어집 블록이 IR에 없음 | — |
| R04-022 | §4.4.2 | 가운데 정렬 제목의 앞뒤에는 빈칸을 최소 3칸 둔다 | 완료 | `en_braille_formats/layout/paginator.py:_centered`, `en_braille_formats/review/unformat.py:_centered`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage.py::test_centered_heading_keeps_three_cells_each_side` | 골든 example_4_2, example_4_3, example_4_4, example_4_8, sample_1_2 | — |
| R04-023 | §4.4.3 | 가운데 제목이 한 줄보다 길면 줄 길이를 균형 있게 하고 논리적인 지점에서 나눈다 | 완료 | `en_braille_formats/layout/paginator.py:_balance`, `en_braille_formats/layout/paginator.py:_centered`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_golden.py::test_golden_layout`, `tests/test_math_lines_centered.py::test_n3_cell5_heading_still_reports`, `tests/test_math_lines_centered.py::test_n3_centered_heading_forced_split_is_reported` 외 3 | 골든 example_4_8 | — |
| R04-024 | §4.5.1 | cell-5 제목 앞에는 빈 줄을 하나 둔다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_cell5_heading_blank_before_none_after` |  | — |
| R04-025 | §4.5.2 | cell-5 제목은 5칸에서 시작한다(블록 정렬) | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_block_margins` |  | — |
| R04-026 | §4.5.3 | cell-5 제목 뒤에는 보통 빈 줄을 두지 않으며, 목록 등 다른 서식의 빈 줄 규칙보다 이 규칙이 우선한다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_blank_between`, `tests/test_golden.py::test_golden_layout` | 골든 example_1_10, example_8_3 | — |
| R04-027 | §4.5.3 | cell-5 제목 뒤에 지시문(directions)이나 목록이 오면 빈 줄을 두지 않는다(여러 열 목록은 제외) | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_blank_between`, `tests/test_golden.py::test_golden_layout`, `tests/test_revisions_2024.py::test_update11_no_blank_between_heading_and_list` | 골든 example_8_3 | — |
| R04-028 | §4.5.4 | cell-5 제목 뒤에 열(column) 자료가 오면 제목과 열 사이에 빈 줄을 하나 넣어 제목이 모든 열에 걸림을 보인다 | 완료 | `en_braille_formats/layout/paginator.py:_keep_heading_with_text`, `en_braille_formats/layout/paginator.py:table` | `tests/test_table.py::test_blank_line_between_heading_and_columns` |  | — |
| R04-029 | §4.5.5 | cell-5 제목 바로 뒤에 가운데 정렬 제목을 둘 수 없다 | 완료 | `en_braille_formats/lint.py:check_headings` | `tests/test_checks.py::test_lint_forbidden_heading_pairs` |  | — |
| R04-030 | §4.5.6 | cell-5 제목 뒤에 같은 중요도의 cell-5 제목이 오면 둘 사이에 빈 줄을 두지 않는다 | 완료 | `en_braille_formats/review/unformat.py:unformat` | `tests/test_rule_coverage.py::test_equal_cell5_headings_without_blank_between` |  | — |
| R04-031 | §4.5.7 | cell-5 제목 뒤에 cell-7 제목이 오면 둘 사이에 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell5_then_cell7_then_list_without_blank_lines` |  | — |
| R04-032 | §4.6.1 | cell-7 제목은 cell-5 제목과 본질적으로 같은 규칙(§4.5)을 따른다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell7_heading_blank_before_none_after_blocked_in_cell7` |  | — |
| R04-033 | §4.6.2 | cell-7 제목 앞에는 빈 줄을 하나 둔다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_cell7_heading_blank_before_none_after_blocked_in_cell7` |  | — |
| R04-034 | §4.6.2 | cell-5 제목 바로 뒤에 오는 cell-7 제목 앞에는 빈 줄을 두지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_blank_between` |  | — |
| R04-035 | §4.6.3 | cell-7 제목은 7칸에서 시작한다(블록 정렬) | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_block_margins` |  | — |
| R04-036 | §4.6.4 | cell-7 제목 바로 다음 줄에 목록을 포함한 본문을 잇는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_cell5_then_cell7_then_list_without_blank_lines` |  | — |
| R04-037 | §4.6.5 | cell-7 제목 뒤에 열 자료가 오면 제목과 열 사이에 빈 줄을 하나 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:_keep_heading_with_text`, `en_braille_formats/layout/paginator.py:table` | `tests/test_table.py::test_blank_line_between_heading_and_columns` |  | — |
| R04-038 | §4.6.6 | cell-7 제목 바로 뒤에 가운데 정렬, cell-5, cell-7 제목을 둘 수 없다 | 완료 | `en_braille_formats/lint.py:check_headings` | `tests/test_checks.py::test_lint_forbidden_heading_pairs` |  | — |
| R04-039 | §4.7.1 | 인쇄 여백에 놓인 단원·장·절 제목은 해당 자료 앞에 옮기고 자료에 맞는 제목 수준을 쓴다 | 사람 판단 | 없음 | 없음 | 엔진 몫 아님 — 자료 식별과 배치는 원고를 읽는 사람·리더 몫(IR 블록 종류로 들어옴) | — |
| R04-040 | §4.8.1 | 단락 첫머리 제목(run-in heading)의 강조, 대소문자, 문장부호는 인쇄를 따른다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout` | 골든 example_4_14 | — |
| R04-041 | §4.8.1 | 대문자로 인쇄된 단락 제목은 전부 대문자로 쓰고 다른 강조를 더하지 않는다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout` | 골든 example_4_14 | — |
| R04-042 | §4.8.2 | 단락 제목이 독자의 탐색에 더 낫다면 단락에서 떼어 cell-5나 cell-7 제목으로 바꿀 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 단락 첫머리 제목의 수준 바꾸기는 사람의 선택(〔선택〕〔수동〕), 서체 Won't | — |
| R04-043 | §4.8.3 a | 인쇄에서 글자 크기·서체로 구분되는 단락 제목이 둘 이상이면 점자에서 제목 수준을 바꿀 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 단락 첫머리 제목의 수준 바꾸기는 사람의 선택(〔선택〕〔수동〕), 서체 Won't | — |
| R04-044 | §4.8.3 b | 단락 제목의 효력이 여러 단락에 걸치거나 범위가 분명하지 않으면 제목 수준을 바꿀 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 단락 첫머리 제목의 수준 바꾸기는 사람의 선택(〔선택〕〔수동〕), 서체 Won't | — |
| R04-045 | §4.9.1 | 특정 종류의 글(중요 사실, 서술형 문제 등)을 가리키는 아이콘을 제목이나 본문과 함께 쓸 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-046 | §4.9.1 | 아이콘(도형 표시자와 글자) 앞뒤에는 빈칸을 하나씩 둔다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-047 | §4.9.1 | 아이콘은 제목의 앞이나 뒤 등 인쇄 위치를 따른다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-048 | §4.9.2 | 글로 설명을 제공했고 그편이 더 자연스러우면 아이콘 기호를 생략할 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-049 | §4.9.2 a | 아이콘 제목을 낱말로 풀어 쓸 수 있다(저학년에 더 알맞을 수 있다) | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-050 | §4.9.2 b | 아이콘을 따로 만들어 쓰고 인쇄 위치를 따를 수 있다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-051 | §4.9.3 | 사용한 아이콘은 특수 기호(Special Symbols) 쪽에 올린다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 아이콘은 IR에 없음(서체·특수 기호 쪽 Won't) | — |
| R04-052 | §4.10.1 | 제목이 길게 이어질 때(특히 1쪽의 긴 표제) 마지막 제목 전체는 본문이 시작되는 쪽에 둔다 | 완료 | `en_braille_formats/layout/paginator.py:_keep_heading_with_text`, `en_braille_formats/lint.py:check_headings` | `tests/test_checks.py::test_heading_run_moves_together_with_text` |  | — |
| R04-053 | §4.11 | 제목에 붙은 참조 부호와 주의 서식은 16장(주석)을 따른다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_note_on_a_heading_follows_footnote_format` |  | — |

## 08장 · 목록

| id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
|---|---|---|---|---|---|---|---|
| R08-009 | §8.3.1 | 단순 세로 목록의 각 항목은 1-3 여백을 쓴다 | 완료 | `en_braille_formats/layout/blocks.py:build_blocks` | `tests/test_blocks.py::test_long_list_item_runs_over_to_cell_3`, `tests/test_blocks.py::test_simple_list_1_3_with_blank_before_and_after`, `tests/test_config.py::test_block_margins` 외 11 | 골든 example_8_2, example_8_3, sample_1_1_top | — |
| R08-010 | §8.3.2 | 목록은 1칸에서 시작하며 표시 자료(displayed material)와 혼동하지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_blocks.py::test_simple_list_1_3_with_blank_before_and_after`, `tests/test_golden.py::test_golden_layout` | 골든 example_8_2, example_8_3 | — |
| R08-011 | §8.3.2 a | 목록은 대부분의 경우 앞뒤에 빈 줄을 한 줄씩 둔다 | 완료 | `en_braille_formats/layout/blocks.py:Block`, `en_braille_formats/layout/paginator.py:_blank_before`, `en_braille_formats/layout/paginator.py:_wants_blank` | `tests/test_blocks.py::test_simple_list_1_3_with_blank_before_and_after`, `tests/test_golden.py::test_golden_layout`, `tests/test_review_fixes.py::test_g5_new_list_after_indicator_gets_blank_only_after_indicator` 외 1 | 골든 example_8_2, example_8_3, sample_1_1_mid, sample_1_1_top | — |
| R08-012 | §8.3.2 b | 쪽 바뀜 표시와 그 뒤에 오는 목록 사이에 빈 줄을 한 줄 둔다 | 완료 | `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_pages.py::test_blank_after_indicator_before_list_or_heading`, `tests/test_review_fixes.py::test_g5_new_list_after_indicator_gets_blank_only_after_indicator` |  | — |
| R08-013 | §8.3.2 c | 목록과 그 뒤에 오는 쪽 바뀜 표시 사이에 빈 줄을 한 줄 둔다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_blank_before_indicator_after_list` | 골든 example_1_10, sample_1_1_mid | — |
| R08-014 | §8.3.2 d | 서식상 쪽 바뀜 표시 앞뒤 모두 빈 줄이 필요한 경우에는 쪽 바뀜 표시 뒤의 빈 줄만 남긴다 | 완료 | `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_blank_only_after_indicator_when_both_need_it`, `tests/test_review_fixes.py::test_g5_new_list_after_indicator_gets_blank_only_after_indicator` | 골든 example_1_10 | — |
| R08-024 | §8.3.5 d | 제목 뒤에는 완전한 항목을 적어도 하나(여러 줄이어도 됨) 둔 뒤에야 목록을 다음 쪽으로 넘긴다 〔2024 개정〕 | 완료 | `en_braille_formats/layout/paginator.py:_first_item_fits` | `tests/test_revisions_2024.py::test_update16_heading_keeps_whole_first_list_item`, `tests/test_revisions_2024.py::test_update16_item_longer_than_a_page_falls_back_to_one_line`, `tests/test_revisions_2024.py::test_update16_short_item_unchanged` |  | — |

## 16장 · 주석

| id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
|---|---|---|---|---|---|---|---|
| R16-012 | §16.5.1 | 주석은 해당 인쇄 쪽의 끝에 둔다 | 완료 | `en_braille_formats/layout/braille_text.py:_notes_before`, `en_braille_formats/layout/paginator.py:Footnotes`, `en_braille_formats/layout/paginator.py:flush_footnotes` 외 3 | `tests/test_golden.py::test_golden_layout`, `tests/test_manuscript.py::test_manuscript_footnotes_on_their_print_page`, `tests/test_pages.py::test_footnote_at_end_of_print_page_with_separator` 외 2 | 골든 example_16_11, example_16_7, example_16_9 | — |
| R16-013 | §16.5.1 a | 본문과 주석 사이에 7칸 길이의 주석 구분선(`"333333`)을 둔다 | 완료 | `en_braille_formats/layout/paginator.py:Footnotes`, `en_braille_formats/layout/paginator.py:flush_footnotes`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_footnote_at_end_of_print_page_with_separator` | 골든 example_16_11, example_16_7, example_16_9 | — |
| R16-014 | §16.5.1 a | 주석 구분선은 점자 쪽의 마지막 줄에 올 수 없다 | 완료 | `en_braille_formats/layout/paginator.py:Footnotes`, `en_braille_formats/layout/paginator.py:flush_footnotes`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_pages.py::test_footnote_separator_never_on_last_line` |  | — |
| R16-015 | §16.5.1 b | 주석 구분선 앞 빈 줄은 목록 끝처럼 다른 서식이 요구할 때만 넣는다 | 완료 | `en_braille_formats/layout/paginator.py:Footnotes`, `en_braille_formats/layout/paginator.py:flush_footnotes`, `en_braille_formats/review/unformat.py:unformat` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_footnote_at_end_of_print_page_with_separator`, `tests/test_review_fixes.py::test_g3_blank_line_before_separator_after_list` 외 1 | 골든 example_16_11, example_16_7, example_16_9 | — |
| R16-021 | §16.5.1 d | 주석은 1-3 여백을 쓰고, 한 주석의 추가 단락은 5-3 여백을 쓴다 | 완료 | `en_braille_formats/ir/__init__.py:paras`, `en_braille_formats/layout/paginator.py:Footnotes`, `en_braille_formats/layout/paginator.py:flush_footnotes` 외 1 | `tests/test_config.py::test_r16_021_footnote_next_paragraph`, `tests/test_document.py::test_footnote_mark_text_and_second_paragraph`, `tests/test_golden.py::test_golden_layout` 외 2 | 골든 example_16_11, example_16_7 | — |
| R16-029 | §16.5.1 j | 쪽 바뀜을 넘는 본문에서 글씨체·대문자·코드 전환 지시자를 쓸 때는 주석 참조용 지시자를 끝맺는다 | 완료 | `en_braille_formats/layout/braille_text.py:_apply_cont` | `tests/test_switch_for_notes.py::test_switch_closed_before_notes_and_reopened` |  | — |
| R16-054 | §16.7.6 | 인쇄 쪽을 넘어 이어지는 주석은 시작한 인쇄 쪽 안(쪽 바뀜 표시 앞)에서 전부 끝낸다 | 완료 | `en_braille_formats/layout/paginator.py:Footnotes` | `tests/test_rule_coverage.py::test_long_footnote_ends_before_page_change_indicator` |  | — |

## 부록 B · 기관이 정하는 항목

| id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
|---|---|---|---|---|---|---|---|
| RB-003 | §1.7.1 | 기관이 정할 수 있는 것: 쪽 크기·줄 길이·줄 간격 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_page_size_and_line_length_come_from_config` |  | — |
| RB-004 | §1.8.2 | 기관이 정할 수 있는 것: 러닝 헤드(running head) | 완료 | `en_braille_formats/pipeline.py:_run` | `tests/test_rule_coverage.py::test_running_head_is_an_option_made_from_the_title` |  | — |
| RB-030 | §1.10.1 | 기관이 정할 수 있는 것: 하이픈 복합어를 하이픈 뒤에서 나눌지 여부 | 완료 | `en_braille_formats/layout/paginator.py:_line_opts` | `tests/test_rule_coverage.py::test_breaking_after_hyphen_is_an_option` |  | — |

## 부록 C · 빈 줄 총정리

| id | 조항 | 요지 | 상태 | 구현 위치 | 시험 | 비고 | 심각도 |
|---|---|---|---|---|---|---|---|
| RC-019 | 부록 C | cell-5 제목 앞에는 빈 줄을 두고 뒤에는 두지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell5_heading_blank_before_none_after` |  | — |
| RC-020 | 부록 C | 예외: 제목 뒤에 단(columned) 자료가 오면 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py:table` | `tests/test_table.py::test_blank_line_between_heading_and_columns` |  | — |
| RC-021 | 부록 C | 예외: 위 상자선과 다음 줄 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_boxes.py::test_heading_right_after_top_line_has_no_blank_before` |  | — |
| RC-022 | 부록 C | 예외: cell-5 제목과 관련 cell-7 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell5_then_cell7_then_list_without_blank_lines` |  | — |
| RC-023 | 부록 C | cell-7 제목 앞에는 빈 줄을 두고 뒤에는 두지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell7_heading_blank_before_none_after_blocked_in_cell7` |  | — |
| RC-024 | 부록 C | cell-7 제목과 목록 사이에는 빈 줄을 두지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_cell5_then_cell7_then_list_without_blank_lines` |  | — |
| RC-025 | 부록 C | 예외: 제목 뒤에 단 자료가 오면 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py:table` | `tests/test_table.py::test_blank_line_between_heading_and_columns` |  | — |
| RC-026 | 부록 C | 예외: 위 상자선과 다음 줄 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_boxes.py::test_heading_right_after_top_line_has_no_blank_before` |  | — |
| RC-027 | 부록 C | 예외: cell-5 제목 바로 뒤의 cell-7 제목 앞에는 빈 줄을 두지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_blank_between` |  | — |
| RC-028 | 부록 C | 가운데 정렬 제목 앞뒤에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage.py::test_centered_headings_blank_around_none_between_related` | 골든 example_4_3 | — |
| RC-029 | 부록 C | 예외: 관련 있는 가운데 정렬 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage.py::test_centered_headings_blank_around_none_between_related` | 골든 example_4_3 | — |
| RC-030 | 부록 C | 예외: 차례의 "Following Volumes"나 권 번호 뒤에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 차례·색인은 1차 범위 밖(앞부분·표제지 Won't) | — |
| RC-031 | 부록 C | 예외: 차례의 가운데 정렬 제목 뒤에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 차례·색인은 1차 범위 밖(앞부분·표제지 Won't) | — |
| RC-032 | 부록 C | 예외: 상자선 뒤에 오는 관련 가운데 정렬 제목 다음에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 뜻 확인 전: 지침 예시(Sample 7-3·Example 4-6)는 상자선 뒤 가운데 제목 다음에 빈 줄을 둠. 엔진은 예시대로 — 점역 전문가 질문 Q11 (12-29) | — |
| RC-033 | 부록 C | 예외: 알파벳순 참고자료에서 알파벳 구분으로 쓰인 가운데 정렬 제목에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 알파벳순 참고자료·용어집 블록이 IR에 없음 | — |
| RC-049 | 부록 C | 권 끝 문구 앞에 빈 줄을 두되 본문이 24번째 줄에서 끝나면 두지 않는다 | 완료 | `en_braille_formats/layout/paginator.py:end` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_text_ending_on_line_24_puts_statement_on_line_25_without_blank` | 골든 example_1_4 | — |
| RC-058 | 부록 C | 가운데 정렬 제목 앞뒤에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_centered_headings_blank_around_none_between_related` |  | — |
| RC-059 | 부록 C | cell-5 제목 앞에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell5_heading_blank_before_none_after` |  | — |
| RC-060 | 부록 C | cell-7 제목 앞에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell7_heading_blank_before_none_after_blocked_in_cell7` |  | — |
| RC-061 | 부록 C | 쪽 바꿈 표시 뒤에 제목이 오면 그 사이에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_golden.py::test_golden_layout`, `tests/test_rule_coverage.py::test_heading_after_page_change_indicator_has_blank_before` | 골든 example_4_5 | — |
| RC-062 | 부록 C | 예외: 용어집에서 제목과 예시 자료 사이에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 알파벳순 참고자료·용어집 블록이 IR에 없음 | — |
| RC-063 | 부록 C | 예외: 주 구분선과 제목 사이에는 빈 줄을 두지 않는다 | 범위 밖 | 없음 | 없음 | 엔진 몫 아님 — **12-21 사용자 확인으로 A → C.** IR 각주에는 단락만 들어가 구분선 바로 뒤에 제목이 올 수 없음(엔진에서 생기지 않는 배치) | — |
| RC-064 | 부록 C | 예외: cell-5 제목과 cell-7 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_cell5_then_cell7_then_list_without_blank_lines` |  | — |
| RC-065 | 부록 C | 예외: 장 제목과 제목처럼 관련 있는 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_centered_headings_blank_around_none_between_related` |  | — |
| RC-066 | 부록 C | 예외: 위 상자선과 다음 제목 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_boxes.py::test_heading_right_after_top_line_has_no_blank_before` |  | — |
| RC-067 | 부록 C | 예외: 가운데 정렬 제목과 관련 상자 사이에는 빈 줄을 두지 않는다 | 완료 | 없음 | `tests/test_boxes.py::test_related_heading_sits_on_top_line_without_blank` |  | — |
| RC-075 | 부록 C | 목록 앞뒤에 빈 줄을 둔다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_rule_coverage.py::test_blank_between_running_head_and_list` |  | — |
| RC-076 | 부록 C | 예외: 목록과 cell-5·cell-7 제목 사이에는 빈 줄을 두지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_blank_between`, `tests/test_golden.py::test_golden_layout` | 골든 example_8_3 | — |
| RC-081 | 부록 C | 목록 끝처럼 다른 서식이 요구하면 주 구분선 앞에 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py:flush_footnotes` | `tests/test_review_fixes.py::test_g3_blank_line_before_separator_after_list` |  | — |
| RC-082 | 부록 C | 쪽 바꿈 표시 앞에 빈 줄이 필요하고 뒤에도 필요하면(목록 끝 뒤 가운데 정렬 제목 앞 등) 빈 줄은 1줄만 쓰고 쪽 바꿈 … | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_pages.py::test_blank_only_after_indicator_when_both_need_it` |  | — |
| RC-083 | 부록 C | 목록 뒤, 쪽 바꿈 표시 앞에 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_pages.py::test_blank_before_indicator_after_list` |  | — |
| RC-084 | 부록 C | 표시 자료와 쪽 바꿈 표시 사이에 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_rule_coverage.py::test_blank_between_displayed_material_and_page_change_indicator` |  | — |
| RC-085 | 부록 C | 쪽 바꿈 표시 뒤, 연습 문제 앞에 빈 줄을 둔다 | 범위 밖 | `en_braille_formats/layout/paginator.py` | 없음 | 1차 범위 밖 — 연습 문제 블록이 IR에 없음 | — |
| RC-086 | 부록 C | 쪽 바꿈 표시 뒤, 제목 앞에 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_golden.py::test_golden_layout`, `tests/test_pages.py::test_blank_after_indicator_before_list_or_heading` | 골든 example_4_5 | — |
| RC-087 | 부록 C | 표시 뒤 본문이 주의 줄바꿈과 같은 칸에서 시작하면 쪽 바꿈 표시 앞에 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py:page_mark` | `tests/test_golden.py::test_golden_layout`, `tests/test_review_fixes.py::test_g4_blank_before_indicator_after_note_when_text_starts_in_note_runover_cell`, `tests/test_review_fixes.py::test_g4_no_blank_when_text_after_indicator_starts_in_other_cell` | 골든 example_16_7 | — |
| RC-088 | 부록 C | 쪽 바꿈 표시와 위 상자선 사이에 빈 줄을 둔다 | 완료 | `en_braille_formats/layout/paginator.py` | `tests/test_boxes.py::test_page_indicator_then_blank_then_top_line` |  | — |
| RC-089 | 부록 C | 블록형 문단 앞에 빈 줄을 두되 cell-5·cell-7 제목 바로 뒤의 문단에는 두지 않는다 | 완료 | `en_braille_formats/data/standard.toml` | `tests/test_config.py::test_blank_between` |  | — |
| RC-101 | 부록 C | 단 안에서 인쇄본의 빈 줄을 나타내는 빈 줄을 넣는다 | 범위 밖 | 없음 | 없음 | 1차 범위 밖 — 단(열)·표는 1차 Won't(`TABLE_SKIPPED`) | — |
| RC-104 | 부록 C | 러닝 헤드와 제목 사이에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_blank_between_running_head_and_heading` |  | — |
| RC-105 | 부록 C | 러닝 헤드 다음에 목록·지시문처럼 앞에 빈 줄이 필요한 서식이 오면 빈 줄을 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_blank_between_running_head_and_list` |  | — |
| RC-106 | 부록 C | 러닝 헤드와 반복되는 제목 사이에 빈 줄을 둔다 | 완료 | 없음 | `tests/test_rule_coverage.py::test_blank_between_running_head_and_heading` |  | — |

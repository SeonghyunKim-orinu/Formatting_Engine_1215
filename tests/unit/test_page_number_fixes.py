"""12-28 실물 검증 우선순위 1 — W31·W23: 원본 쪽 번호가 문서 전체로 틀림 (알림 없음).

- W31: 표제지(번호 없음) + 로마 숫자 머리말 + 본문 1부터인 책, 번호가 건너뛴 정관에서 인쇄된 번호를 모두 버리고
  첫 쪽부터 셌다. 인쇄된 번호는 그대로 쓰고 빈 쪽만 앞뒤로 채운다(표제지는 암시된 i, R01-105).
  번호가 건너뛰면 인쇄본대로 두고 묻는다(12-28 사용자 결정, PAGE_COUNT_MISMATCH 재사용).
- W23: 쪽 가장자리의 숫자만 있는 본문 줄(장 제목 `II`·연도 `1939`·쪽 첫 낱말 `Did`)을 쪽 번호로 읽고 본문에서 걷었다.
  숫자만 있는 줄은 앞뒤 쪽과 이어질 때만 쪽 번호로 보고, 원고 본문에 단락·제목으로 있는 줄은 남긴다.
  찍힌 번호가 연도 하나뿐이면 그것으로 문서 전체를 세지 않는다(12-28 사용자 결정 — 「읽지 못함」으로 묻는다).
  `문서 이름 Page 3 of 27`은 끝의 27이 아니라 3을 읽는다.
"""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import pdfpages

WORDS = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon "
         "phi chi psi omega").split()


def texts(n):
    """쪽마다 다른 본문 글 (대조가 헷갈리지 않게 낱말 차례를 바꿈)."""
    return [" ".join(WORDS[(i * 5 + k) % len(WORDS)] for k in range(14)) + f" page body {i}." for i in range(n)]


def doc(body_texts, headings=None):
    """headings: {쪽 번호(0부터): 장 제목} — 그 쪽 첫머리에 제목 노드."""
    nodes = [{"type": "page", "n": "1"}]
    for i, t in enumerate(body_texts):
        if headings and i in headings:
            nodes.append({"type": "heading", "level": 1, "text": headings[i]})
        nodes.append({"type": "para", "text": t})
    return {"meta": {"language": "en"}, "body": nodes}


def labels(res):
    return [n["n"] for n in res["body"] if n["type"] == "page"]


def asks(alerts):
    return [a for a in alerts if a[0] == "PAGE_COUNT_MISMATCH"]


# ---- W31 -----------------------------------------------------------------------------------------

@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-105")
def test_w31_title_page_roman_front_then_arabic_body():
    """인쇄본 [없음, ii, iii, 1, 2] → 표제지는 암시된 i, 나머지는 인쇄된 대로 (전: 1 2 3 4 5)."""
    t = texts(5)
    pages = [t[0], f"{t[1]}\nii", f"{t[2]}\niii", f"{t[3]}\n1", f"{t[4]}\n2"]
    res, alerts = pdfpages.place_pages(doc(t), pages)
    assert labels(res) == ["i", "ii", "iii", "1", "2"]
    assert asks(alerts) == []
    ir.validate(res)


@pytest.mark.rule("R01-092")
def test_w31_skipped_number_keeps_print_numbers_and_asks():
    """정관처럼 표지 번호 없음 + 3 건너뜀: [없음, 1, 2, 4, 5] → 인쇄본대로, 건너뜀은 묻는다 (전: 4 5 6 7 8, 알림 없음)."""
    t = texts(5)
    pages = [t[0], f"{t[1]}\n1", f"{t[2]}\n2", f"{t[3]}\n4", f"{t[4]}\n5"]
    res, alerts = pdfpages.place_pages(doc(t), pages)
    assert labels(res)[1:] == ["1", "2", "4", "5"]
    got = asks(alerts)
    assert len(got) == 1 and got[0][1] == "원본 쪽 4" and "건너뜀(2 → 4)" in got[0][3]


@pytest.mark.rule("R01-092")
def test_w31_numbers_hidden_on_some_pages_are_filled_from_neighbours():
    """그림에 가린 번호(R01-104): 7 · 없음 · 9 · 없음 → 7 8 9 10."""
    t = texts(4)
    pages = [f"{t[0]}\n7", t[1], f"{t[2]}\n9", t[3]]
    res, alerts = pdfpages.place_pages(doc(t), pages)
    assert labels(res) == ["7", "8", "9", "10"]
    assert asks(alerts) == []


# ---- W23 -----------------------------------------------------------------------------------------

@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-013")
@pytest.mark.parametrize("titles", [("II", "III"), ("1939", "1945")], ids=["roman", "year"])
def test_w23_chapter_title_line_is_not_a_page_number(titles):
    """장 첫 쪽에 번호를 찍지 않은 책: 장 제목 줄은 본문(제목)으로 남고, 원본 쪽 번호는 셈으로 (전: II 2 III 4)."""
    t = texts(4)
    pages = [f"{titles[0]}\n{t[0]}", f"{t[1]}\n2", f"{titles[1]}\n{t[2]}", f"{t[3]}\n4"]
    res, alerts = pdfpages.place_pages(doc(t, {0: titles[0], 2: titles[1]}), pages)
    assert labels(res) == ["1", "2", "3", "4"]
    body = res["body"]
    k = next(i for i, n in enumerate(body) if n["type"] == "page" and n["n"] == "3")
    assert body[k + 1] == {"type": "heading", "level": 1, "text": titles[1]}     # 제목이 앞 쪽 끝으로 가지 않음
    assert asks(alerts) == []


@pytest.mark.rule("R01-092")
def test_w23_word_made_of_roman_letters_is_not_a_page_number():
    """쪽 첫 낱말 `Did`(로마 숫자 글자뿐)는 쪽 번호가 아니다 (전: 쪽 번호 Did, 알림 없음)."""
    t = texts(3)
    pages = [f"Did\n{t[0]}\n1", f"{t[1]}\n2", f"{t[2]}\n3"]
    _, nums = pdfpages.strip_furniture(pages)
    assert nums == ["1", "2", "3"]
    body, _ = pdfpages.strip_furniture(pages)
    assert body[0].startswith("Did")


@pytest.mark.rule("R01-092")
def test_w23_lone_year_line_does_not_number_the_whole_document():
    """쪽 번호 없는 문서의 가장자리 연도 한 줄(`2012`) → 그 연도로 전부 세지 않고 「읽지 못함」으로 묻는다
    (실물: 호주 법령 204쪽이 1995~2198, 전엔 알림 없음)."""
    t = texts(4)
    pages = [f"{t[0]}\n2012", t[1], t[2], t[3]]
    res, alerts = pdfpages.place_pages(doc(t), pages)
    assert labels(res) == ["1", "2", "3", "4"]
    assert any("읽지 못해" in a[3] for a in asks(alerts))


@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-013")
def test_w23_page_x_of_n_after_document_name_reads_x():
    """머리글 `COVID-19 vaccine PGD Page 3 of 27` → 3 (전: 끝의 27로 읽혀 모든 쪽이 같아 버려짐),
    쪽 아래에 혼자 남은 표 칸 `2026`은 쪽 번호가 아님."""
    t = texts(4)
    pages = [f"COVID-19 vaccine PGD v1.2 Page {i + 1} of 27\n{x}" + ("\n2026" if i == 1 else "") for i, x in enumerate(t)]
    _, nums = pdfpages.strip_furniture(pages)
    assert nums == ["1", "2", "3", "4"]


@pytest.mark.rule("R01-092")
def test_w23_decorated_number_below_a_four_line_header_is_read():
    """머리말이 4줄이면 그 아래 꾸민 번호도 읽는다(되풀이로 거르므로 위·아래 6줄까지)."""
    t = texts(4)
    head = "Charities Act 2012\nCompilation No. 12\nCompilation date: 1 July 2024\nRegistered: 5 July 2024"
    pages = [f"{head}\n- {i + 1} -\n{x}" for i, x in enumerate(t)]
    body, nums = pdfpages.strip_furniture(pages)
    assert nums == ["1", "2", "3", "4"]
    assert body == t


@pytest.mark.rule("R01-105")
def test_w23_short_document_with_one_small_number_still_implies_front_pages():
    """§1.11.5 b(짧은 글에 번호가 하나만): 쪽 수에 견줄 만한 작은 번호 하나는 받아 앞쪽을 암시 번호로 — 연도와 다름."""
    t = texts(2)
    res, _ = pdfpages.place_pages(doc(t), [t[0], f"{t[1]}\n3"])
    assert labels(res) == ["2", "3"]

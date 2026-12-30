"""인쇄 PDF 머리말 걷기 (12-28 W15 2단계 · W12, R01-013 · R01-092).

W15 2단계: 홀수·짝수 쪽 머리말, 장마다 바뀌는 머리말은 전체 쪽의 60%에 못 미쳐 걷히지 않았다 → 홀수·짝수 쪽 따로,
           잇단 3쪽 이상 되풀이도 머리말로 본다.
W12: 쪽마다 같은 꼴의 본문 제목(`Lesson 1`·`Lesson 2`)·후렴은 머리말로 걷혀 쪽 경계가 밀렸다 → 원고 본문에 옆 줄과
     이어져 있는 줄은 걷지 않는다. 장 제목과 같은 머리말(`Lesson 3`)은 쪽 번호로 읽지 않는다.
"""
import pytest

from en_braille_formats.structure import pdfpages

PARAS = [
    "The explosions were so substantial that they were picked up by local seismographs across the valley.",
    "The factory director told local media that the blasts happened during a routine transfer of materials.",
    "Emergency crews arrived within minutes and began evacuating the nearby villages along the river.",
    "Officials said the cause would be investigated by a special commission appointed by the ministry.",
    "Residents described a column of smoke that could be seen from the capital for most of the afternoon.",
    "By evening the fires were under control and roads into the area had been reopened to traffic.",
]


def _run(body, pages):
    data, _ = pdfpages.place_pages({"body": body}, pages)
    starts, cur = [], None
    for n in data["body"]:
        if n["type"] == "page":
            cur = {"n": n["n"], "text": ""}
            starts.append(cur)
        elif cur is not None and n["type"] in ("para", "heading"):
            cur["text"] += n.get("text", "")
    return starts


def _para(t):
    return {"type": "para", "style": "indented", "text": t}


def _titled(title_of, head_of=lambda k: None, num_of=lambda k: str(k + 1)):
    """쪽마다 제목 하나 + 단락 하나. head_of(k): 그 쪽 머리말(없으면 None)."""
    body, pages = [], []
    for k, p in enumerate(PARAS):
        t = title_of(k)
        if t:
            body.append({"type": "heading", "level": 1, "text": t} if not t.startswith("Brown") else _para(t))
        body.append(_para(p))
        lines = ([head_of(k)] if head_of(k) else []) + ([t] if t else []) + [p[:60], p[60:], num_of(k)]
        pages.append("\n".join(lines))
    return body, pages


def _first_words(pages):
    return [p["text"][:12] for p in pages]


@pytest.mark.rule("R01-092")
@pytest.mark.parametrize("title", ["Lesson {}", "Day {}", "Question {}"])
def test_w12_titles_that_differ_only_by_number_stay_at_the_page_start(title):
    body, pages = _titled(lambda k: title.format(k + 1))
    got = _run(body, pages)
    assert all(got[k]["text"].startswith(title.format(k + 1) + PARAS[k][:10]) for k in range(len(PARAS)))
    assert [p["n"] for p in got] == [str(k + 1) for k in range(len(PARAS))]


@pytest.mark.rule("R01-092")
def test_w12_refrain_line_on_every_page_is_body_not_a_running_head():
    refrain = "Brown Bear, Brown Bear, what do you see?"
    body, pages = _titled(lambda k: refrain)
    got = _run(body, pages)
    assert all(p["text"].startswith(refrain) for p in got)


@pytest.mark.rule("R01-013")
def test_w12_running_head_equal_to_a_title_is_stripped_but_the_title_stays():
    """모든 쪽 머리말이 「The Long Road Home」이고 같은 글의 제목이 4쪽 첫머리 — 머리말만 걷음."""
    body, pages = _titled(lambda k: "The Long Road Home" if k == 3 else None, lambda k: "The Long Road Home")
    got = _run(body, pages)
    assert got[3]["text"].startswith("The Long Road Home" + PARAS[3][:10])
    assert all(not p["text"].startswith("The Long Road Home") for i, p in enumerate(got) if i != 3)


@pytest.mark.rule("R01-013")
def test_w15_odd_and_even_running_heads_are_stripped():
    """짝수 쪽 책 제목, 홀수 쪽 장 제목 — 각자 50%라 전에는 남았다."""
    body, pages = _titled(lambda k: None, lambda k: "The Adventures of Sherlock Holmes" if k % 2 else "A Scandal in Bohemia")
    got = _run(body, pages)
    assert _first_words(got) == [p[:12] for p in PARAS]


@pytest.mark.rule("R01-013")
def test_w15_chapter_running_heads_that_change_by_chapter_are_stripped():
    heads = ["Part One: Arrival"] * 3 + ["Part Two: Departure"] * 3
    body, pages = _titled(lambda k: None, lambda k: heads[k])
    got = _run(body, pages)
    assert _first_words(got) == [p[:12] for p in PARAS]


@pytest.mark.rule("R01-092")
def test_w12_running_head_equal_to_the_chapter_title_is_not_read_as_a_page_number():
    """머리말 「Lesson 3」(장 제목과 같음)은 쪽 번호 꼴(법령 머리말 `… 2012 3`)에 맞아도 쪽 번호가 아니다."""
    lesson = [1, 1, 2, 2, 3, 3]
    body, pages = [], []
    for k, p in enumerate(PARAS):
        t = f"Lesson {lesson[k]}"
        start = k == 0 or lesson[k] != lesson[k - 1]
        if start:
            body.append({"type": "heading", "level": 1, "text": t})
        body.append(_para(p))
        pages.append("\n".join([str(k + 5), t] + ([t] if start else []) + [p[:60], p[60:]]))
    got = _run(body, pages)
    assert [p["n"] for p in got] == [str(k + 5) for k in range(len(PARAS))]
    assert all(got[k]["text"].startswith((f"Lesson {lesson[k]}" if k % 2 == 0 else "") + PARAS[k][:10])
               for k in range(len(PARAS)))


def test_strip_furniture_without_manuscript_text_behaves_as_before():
    """원고 글을 주지 않으면(직접 부른 경우) 전과 같이 60% 되풀이 줄을 걷는다."""
    pages = [f"Lesson {k}\nbody {k} text" for k in range(1, 6)]
    body, _ = pdfpages.strip_furniture(pages)
    assert all(not b.startswith("Lesson") for b in body)

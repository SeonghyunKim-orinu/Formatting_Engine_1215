"""4-2 인쇄 PDF 대조로 원본 쪽 경계 찾기 (2차 기획서 4.7). 글은 모두 지어낸 짧은 글."""
import pytest

from en_braille_formats.model import ir
from en_braille_formats.reader import pdfpages

HEAD = "Sample Book Running Head"


def _ir(body):
    return {"meta": {"language": "en", "title": None, "running_head": None},
            "body": [{"type": "page", "n": "1"}] + body}


def _types(res):
    return [(n["type"], n.get("n") or n.get("text", "")[:12]) for n in res["body"]]


def _pages(*texts, numbers=True):
    """쪽마다 머리말·쪽 번호 줄이 있는 PDF 글."""
    return [f"{HEAD}\n{i + 1 if numbers else ''}\n{t}" for i, t in enumerate(texts)]


@pytest.mark.rule("R01-013")
def test_strip_furniture_drops_running_head_and_reads_page_numbers():
    body, nums = pdfpages.strip_furniture(_pages("alpha beta", "gamma delta", "epsilon"))
    assert body == ["alpha beta", "gamma delta", "epsilon"]
    assert nums == ["1", "2", "3"]


def test_strip_furniture_keeps_a_line_seen_only_once():
    body, _ = pdfpages.strip_furniture(["Title line\n1\nalpha", "x\n2\nbeta"])
    assert body[0].startswith("Title line")


@pytest.mark.rule("R01-091")
def test_page_change_in_the_middle_of_a_paragraph_splits_it_with_cont():
    doc = _ir([{"type": "para", "text": "One two three four. Five six seven."}])
    res, alerts = pdfpages.place_pages(doc, _pages("One two three four. Five", "six seven."))
    body = res["body"]
    assert [n["type"] for n in body] == ["page", "para", "page", "para"]
    assert body[1]["text"] == "One two three four. Five"
    assert body[3] == {"type": "para", "style": "indented", "text": "six seven.", "cont": True, "join": "space"}
    assert body[2]["n"] == "2"
    ir.validate(res)
    assert alerts == []


def test_opening_quote_goes_with_the_new_page():
    doc = _ir([{"type": "para", "text": "He said, “Go now,” and left."}])
    res, _ = pdfpages.place_pages(doc, _pages("He said,", "“Go now,” and left."))
    assert res["body"][3]["text"] == "“Go now,” and left."


@pytest.mark.rule("R01-091")
def test_word_divided_across_print_pages_joins_without_space():
    doc = _ir([{"type": "para", "text": "The explosives factory burned."}])
    res, _ = pdfpages.place_pages(doc, _pages("The explo-", "sives factory burned."))
    front, back = res["body"][1], res["body"][3]
    assert (front["text"], back["text"], back["join"]) == ("The explo", "sives factory burned.", "none")


def test_page_change_before_a_heading_puts_page_node_before_it():
    doc = _ir([{"type": "para", "text": "Last words here."},
               {"type": "heading", "level": 2, "text": "Next Part"},
               {"type": "para", "text": "Body text."}])
    res, _ = pdfpages.place_pages(doc, _pages("Last words here.", "Next Part\nBody text."))
    assert [n["type"] for n in res["body"]] == ["page", "para", "page", "heading", "para"]


def test_list_split_between_items():
    doc = _ir([{"type": "list", "items": [{"text": "red apples"}, {"text": "green pears"},
                                          {"text": "blue plums"}]}])
    res, _ = pdfpages.place_pages(doc, _pages("• red apples\n• green pears", "• blue plums"))
    body = res["body"]
    assert [n["type"] for n in body] == ["page", "list", "page", "list"]
    assert [i["text"] for i in body[3]["items"]] == ["blue plums"]


@pytest.mark.rule("R16-012")
def test_footnote_moves_to_the_print_page_where_it_is_printed():
    doc = _ir([{"type": "para", "text": "Alpha beta* gamma delta epsilon."},
               {"type": "footnote", "mark": "*", "text": "Note about beta."},
               {"type": "para", "text": "Zeta eta."}])
    pdf = _pages("Alpha beta* gamma\n* Note about beta.", "delta epsilon.\nZeta eta.")
    res, _ = pdfpages.place_pages(doc, pdf)
    kinds = [n["type"] for n in res["body"]]
    assert kinds == ["page", "para", "footnote", "page", "para", "para"]
    assert res["body"][4]["cont"] is True
    ir.validate(res)


def test_table_text_is_matched_but_not_split():
    doc = _ir([{"type": "para", "text": "Before the table."},
               {"type": "table", "cells": ["Name", "Count", "Apples", "3"]},
               {"type": "para", "text": "After the table."}])
    res, alerts = pdfpages.place_pages(doc, _pages("Before the table.\nName Count", "Apples 3\nAfter the table."))
    kinds = [n["type"] for n in res["body"]]
    assert kinds.count("page") == 2 and alerts == []


def test_blank_print_page_gives_two_page_nodes_in_a_row():
    doc = _ir([{"type": "para", "text": "First page text."}, {"type": "para", "text": "Third page text."}])
    res, _ = pdfpages.place_pages(doc, _pages("First page text.", "", "Third page text."))
    assert [n["type"] for n in res["body"]] == ["page", "para", "page", "page", "para"]


def test_page_numbers_follow_the_printed_numbers():
    doc = _ir([{"type": "para", "text": "Text on twelve."}, {"type": "para", "text": "Text on thirteen."}])
    pdf = [f"{HEAD}\n12\nText on twelve.", f"{HEAD}\n13\nText on thirteen."]
    res, _ = pdfpages.place_pages(doc, pdf)
    assert [n["n"] for n in res["body"] if n["type"] == "page"] == ["12", "13"]


def test_without_printed_numbers_pages_count_from_the_first_page_node():
    doc = _ir([{"type": "para", "text": "Aa bb."}, {"type": "para", "text": "Cc dd."}])
    doc["body"][0]["n"] = "7"
    res, _ = pdfpages.place_pages(doc, ["Aa bb.", "Cc dd."])
    assert [n["n"] for n in res["body"] if n["type"] == "page"] == ["7", "8"]


def test_old_page_nodes_from_the_document_are_replaced():
    doc = _ir([{"type": "page", "n": "2"}, {"type": "para", "text": "One two. Three four."}])
    res, _ = pdfpages.place_pages(doc, _pages("One two. Three", "four."))
    assert [n["type"] for n in res["body"]] == ["page", "para", "page", "para"]


def test_page_not_found_is_asked():
    doc = _ir([{"type": "para", "text": "Known text only."}])
    res, alerts = pdfpages.place_pages(doc, _pages("Known text only.", "Something else entirely"))
    assert [a[0] for a in alerts] == ["PAGE_COUNT_MISMATCH"]
    ir.validate(res)


def test_page_count_different_from_word_is_asked():
    doc = _ir([{"type": "para", "text": "One. Two."}])
    _, alerts = pdfpages.place_pages(doc, _pages("One.", "Two."), expected=3)
    assert [a[0] for a in alerts] == ["PAGE_COUNT_MISMATCH"]


@pytest.mark.rule("R01-013")
def test_running_lines_that_differ_only_in_numbers_are_furniture():
    """인쇄소 꼬리표·「Chapter 3 · 45」처럼 숫자만 쪽마다 다른 머리말도 걷는다."""
    pages = [f"book.indd {i} 2024-11-19 1:39:0{i}\nBody text {w}." for i, w in enumerate(["one", "two", "three"], 1)]
    body, _ = pdfpages.strip_furniture(pages)
    assert body == ["Body text one.", "Body text two.", "Body text three."]


def test_text_found_far_away_does_not_derail_later_pages():
    """앞부분 쪽 글(책 소개)이 원고 끝에도 있으면 그 자리로 뛰지 않는다 — 쪽 순서와 글 순서가 함께 맞는 것을 고른다."""
    doc = _ir([{"type": "para", "text": "Chapter text one two."}, {"type": "para", "text": "Three four five."},
               {"type": "para", "text": "A short blurb about this story."}])
    pdf = ["A short blurb about this story.", "Chapter text one two.", "Three four five.", "Back matter only"]
    res, alerts = pdfpages.place_pages(doc, pdf)
    body = res["body"]
    kinds = [(n["type"], n.get("n") or n["text"][:5]) for n in body]
    assert kinds[:4] == [("page", "1"), ("page", "2"), ("para", "Chapt"), ("page", "3")]
    assert {a[1] for a in alerts} == {"원본 쪽 1", "원본 쪽 4", "문서 전체"}  # 원고 차례와 맞지 않는 쪽 · 쪽 번호 없는 PDF(W45)
    ir.validate(res)


def test_page_starting_with_words_not_in_manuscript():
    """그림 속 글처럼 원고에 없는 글로 시작하는 쪽은 원고 글이 처음 나오는 자리에서 쪽이 바뀐다."""
    doc = _ir([{"type": "para", "text": "First page story."}, {"type": "para", "text": "Real story continues here today."}])
    res, alerts = pdfpages.place_pages(doc, ["First page story.", "Shop Sign Words\nReal story continues here today."])
    assert [n["type"] for n in res["body"]] == ["page", "para", "page", "para"]
    assert [a for a in alerts if "쪽 번호를 읽지 못해" not in a[3]] == []        # 쪽 번호 없는 PDF 알림(W45)만


def test_picture_words_found_later_in_manuscript_do_not_move_the_boundary():
    """쪽 첫머리 그림 글(간판)이 원고에서는 뒤 문장으로 들어 있어도, 이어지는 본문 글로 경계를 정한다."""
    doc = _ir([{"type": "para", "text": "Page one words are here and continue."},
               {"type": "para", "text": "Molee explained the whole situation to friends."},
               {"type": "para", "text": "Braille Library"},
               {"type": "para", "text": "More text on page two follows."}])
    pdf = ["Page one words are here and continue.",
           "Braille Library\nMolee explained the whole situation to friends. More text on page two follows."]
    res, _ = pdfpages.place_pages(doc, pdf)
    assert [n["type"] for n in res["body"]][:3] == ["page", "para", "page"]

"""4-2 인쇄 PDF 대조로 원본 쪽 경계 찾기 (2차 기획서 4.7). 글은 모두 지어낸 짧은 글."""
import pytest

from en_braille_formats import ir, pdfpages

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

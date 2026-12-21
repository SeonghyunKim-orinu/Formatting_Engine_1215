"""IR 노드와 검증기 (할 일 1-2, 2차 기획서 2.2, 확인 요청 C-3 (안))."""
import copy

import pytest

from en_braille_formats.model import ir

# 2차 기획서 2.2의 예시 IR
EXAMPLE = {
    "meta": {"language": "en", "title": "Exploring Psychology", "running_head": None},
    "body": [
        {"type": "page", "n": "21"},
        {"type": "para", "style": "indented",
         "text": "Each part of the brain has a job. This sentence"},
        {"type": "page", "n": "22"},
        {"type": "para", "style": "indented", "cont": True, "join": "space",
         "text": "continues on the next print page."},
        {"type": "footnote", "mark": "*", "text": "See chapter 3."},
        {"type": "list", "items": [{"text": "first item", "level": 1}]},
    ],
}


def test_example_ir_from_proposal_is_valid():
    doc = ir.validate(EXAMPLE)
    assert doc.meta.title == "Exploring Psychology"
    kinds = [type(n).__name__ for n in doc.body]
    assert kinds == ["Page", "Para", "Page", "Para", "Footnote", "List"]
    assert doc.body[3].cont is True and doc.body[3].join == "space"
    assert doc.body[5].items[0].level == 1


def test_page_number_may_be_int():
    d = copy.deepcopy(EXAMPLE)
    d["body"][0]["n"] = 21
    assert ir.validate(d).body[0].n == "21"


def test_defaults():
    doc = ir.validate({"meta": {}, "body": [{"type": "para", "text": "x"}]})
    p = doc.body[0]
    assert (p.style, p.cont, p.join) == ("indented", False, None)
    assert doc.meta.language == "en"


@pytest.mark.parametrize("node, reason", [
    ({"type": "poem", "text": "x"}, "type"),
    ({"type": "para"}, "text"),
    ({"type": "para", "text": "x", "style": "hanging"}, "style"),
    ({"type": "page"}, "n"),
    ({"type": "page", "n": "4", "kind": "combined"}, "last"),
    ({"type": "page", "n": "4", "kind": "weird"}, "kind"),
    ({"type": "heading", "text": "x", "level": 0}, "level"),
    ({"type": "list", "items": []}, "items"),
    ({"type": "break", "kind": "pause"}, "kind"),
    ({"type": "footnote", "text": "x"}, "mark"),
])
def test_invalid_nodes_are_rejected_with_reason(node, reason):
    with pytest.raises(ir.IRError) as e:
        ir.validate({"meta": {}, "body": [node]})
    assert reason in str(e.value)
    assert "body[0]" in str(e.value)


def test_cont_para_must_follow_page_after_para():
    bad = {"meta": {}, "body": [
        {"type": "para", "text": "a"},
        {"type": "para", "text": "b", "cont": True, "join": "space"},
    ]}
    with pytest.raises(ir.IRError, match="cont"):
        ir.validate(bad)


def test_cont_para_needs_join():
    bad = {"meta": {}, "body": [
        {"type": "para", "text": "a"}, {"type": "page", "n": "2"},
        {"type": "para", "text": "b", "cont": True},
    ]}
    with pytest.raises(ir.IRError, match="join"):
        ir.validate(bad)


def test_all_errors_are_collected():
    with pytest.raises(ir.IRError) as e:
        ir.validate({"meta": {}, "body": [{"type": "para"}, {"type": "page"}]})
    assert len(e.value.reasons) == 2


def test_body_must_be_list():
    with pytest.raises(ir.IRError, match="body"):
        ir.validate({"meta": {}, "body": {}})

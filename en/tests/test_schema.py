"""IR 계약 — docs/contract/ 의 스키마·예시가 ir 패키지와 맞는지 (ko tests/test_schema.py·test_ir_contract.py 와 같은 자리)."""
import copy
import dataclasses
import json
from pathlib import Path

import pytest

import en_braille_formats as en
from en_braille_formats import ir
from en_braille_formats.ir import schema as S

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs" / "contract"
EXAMPLE = json.loads((CONTRACT / "ir_example.json").read_text(encoding="utf-8"))


def test_schema_file_is_generated():
    """ir_schema.json 은 손으로 고치지 않는다 — python -m en_braille_formats.ir.schema 로 만든 것과 같다."""
    assert (CONTRACT / "ir_schema.json").read_text(encoding="utf-8") == S.dumps()


def test_schema_covers_every_dataclass_field():
    """IR 노드에 필드가 늘면 스키마도 늘어야 한다 (FIELDS 에 없으면 schema() 가 KeyError)."""
    s = S.schema()["$defs"]
    for t, cls in S.NODES.items():
        if cls.__name__ in S.DOCS:
            continue
        assert set(s[t]["properties"]) == {"type"} | {f.name for f in dataclasses.fields(cls) if f.name != "raw"}, t
    assert set(s["meta"]["properties"]) == {f.name for f in dataclasses.fields(ir.Meta)}


def test_value_lists_follow_ir_constants():
    d = S.schema()["$defs"]
    assert set(d["page"]["properties"]["kind"]["enum"]) == ir.PAGE_KINDS
    assert set(d["para"]["properties"]["style"]["enum"]) == ir.PARA_STYLES
    assert set(d["break"]["properties"]["kind"]["enum"]) == ir.BREAK_KINDS


def test_example_covers_every_node_type_and_is_valid():
    assert {n["type"] for n in EXAMPLE["body"]} == set(S.NODES)
    ir.validate(EXAMPLE)
    out = en.format_ir(EXAMPLE, lambda t: "⠀".join("⠁" * min(len(w), 5) for w in t.split()))
    assert out["engine_errors"] == [] and out["brf"]


def test_contract_doc_names_every_node_type():
    doc = (CONTRACT / "ir_contract.md").read_text(encoding="utf-8")
    for t in S.NODES:
        assert f"`{t}`" in doc, t


@pytest.fixture(scope="module")
def validator():
    jsonschema = pytest.importorskip("jsonschema")   # ko 와 같이 없으면 건너뜀
    return jsonschema.Draft202012Validator(S.schema())


def test_example_matches_schema(validator):
    assert not list(validator.iter_errors(EXAMPLE))


@pytest.mark.parametrize("broken", [
    {"meta": {}, "body": [{"type": "nope"}]},
    {"meta": {}, "body": [{"type": "para"}]},
    {"meta": {}, "body": [{"type": "para", "text": "x", "style": "wavy"}]},
    {"meta": {}, "body": [{"type": "heading", "text": "x", "level": 0}]},
    {"meta": {}, "body": [{"type": "list", "items": []}]},
    {"meta": {}, "body": [{"type": "break", "kind": "line"}]},
    {"meta": {}, "body": [{"type": "table", "rows": "a"}]},
])
def test_schema_refuses_what_validate_refuses(validator, broken):
    """필드 하나의 형·값 목록 오류는 스키마와 ir.validate 가 함께 거부한다."""
    with pytest.raises(ir.IRError):
        ir.validate(copy.deepcopy(broken))
    assert list(validator.iter_errors(broken))

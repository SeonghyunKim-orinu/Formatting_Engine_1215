"""corpus/rules.jsonl 이 corpus/schema.json 을 따른다 (ko corpus/schema.json 과 같은 꼴, 12-28).

jsonschema 가 있으면 스키마 전체로, 없어도 필수 키·ID 꼴·en 필드 값은 늘 확인한다.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "corpus"
SCHEMA = json.loads((ROOT / "schema.json").read_text(encoding="utf-8"))
RULE = SCHEMA["properties"]["rules.jsonl"]
RULES = [json.loads(l) for l in (ROOT / "rules.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def test_rules_have_required_fields_and_id_form():
    pat = re.compile(RULE["properties"]["id"]["pattern"])
    for r in RULES:
        assert set(RULE["required"]) <= set(r), r["id"]
        assert pat.match(r["id"]), r["id"]
        assert r["doc"] == RULE["properties"]["doc"]["const"]
        assert r["source_text"] is None, r["id"]                          # BANA 원문은 싣지 않는다
        assert r["level"] in RULE["properties"]["level"]["enum"] and r["decision"] in RULE["properties"]["decision"]["enum"]
        assert r["active"] is (r["decision"] == "활용"), r["id"]
    assert len({r["id"] for r in RULES}) == len(RULES)


def test_rules_validate_against_schema():
    jsonschema = pytest.importorskip("jsonschema")
    v = jsonschema.Draft202012Validator(RULE | {"$defs": SCHEMA["$defs"]})
    bad = [(r["id"], e.message) for r in RULES for e in v.iter_errors(r)]
    assert bad == []

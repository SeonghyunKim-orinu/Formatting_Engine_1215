"""IR JSON 스키마 — ir 패키지(ir/__init__.py)의 dataclass 필드와 값 목록에서 만든다. 손으로 고치지 않는다 (ko ir.schema 와 같은 자리).

    python -m en_braille_formats.ir.schema > docs/contract/ir_schema.json      (en/ 에서)

검사는 ir.validate 가 한다. 스키마는 필드 이름·형·값 목록을 옮긴 것이고, 필드 사이 제약(page.kind 가 unnumbered 가
아니면 n 이 있어야 함, combined·facing 이면 last, cont 단락에는 join, 수식 구간 \\( \\) 짝, 로마·아라비아 숫자 결합 금지,
cont 단락 앞에는 page 노드)은 담지 않는다 — ir.validate 가 받는 IR 은 스키마도 받는다 (tests/test_schema.py).
"""
from __future__ import annotations

import dataclasses
import json
import sys

from .. import ir

# 노드 type → dataclass, 필드마다 JSON 형 (필드 이름은 dataclass 에서 — 필드가 늘면 여기 형이 없어 KeyError)
NODES = {"page": ir.Page, "para": ir.Para, "heading": ir.Heading, "list": ir.List, "footnote": ir.Footnote,
         "break": ir.Break, "table": ir.Table, "image": ir.Image, "box": ir.Box}
_STR, _NSTR = {"type": "string", "minLength": 1}, {"type": ["string", "null"]}
_LEVEL = {"type": "integer", "minimum": 1, "default": 1}
FIELDS = {
    ("Meta", "language"): {"type": "string", "default": "en", "description": "문서 언어"},
    ("Meta", "title"): {**_NSTR, "description": "서명(본문 1쪽 1줄, R01-064)·running head 바탕"},
    ("Meta", "running_head"): {**_NSTR, "description": "running head 글 (R01-070, 설정 page.running_head 를 켰을 때)"},
    ("Meta", "technical"): {"type": "boolean", "default": False, "description": "기술 자료(수학·과학 등)인가 — 화살표·도형 점역자 주를 둘지 (UEB 3.2.1·3.22.1)"},
    ("Page", "n"): {"type": ["string", "integer", "null"], "description": "인쇄 쪽 번호 표기 (unnumbered 가 아니면 필수)"},
    ("Page", "kind"): {"enum": sorted(ir.PAGE_KINDS), "default": "normal", "description": "쪽 종류 — 결합·마주 보는 쪽·번호 없는 쪽"},
    ("Page", "last"): {"type": ["string", "integer", "null"], "description": "결합·마주 보는 쪽의 끝 번호 (combined·facing 이면 필수)"},
    ("Page", "implied"): {"type": "boolean", "default": False, "description": "인쇄에 번호가 찍히지 않았지만 앞뒤로 정해지는 번호"},
    ("Para", "text"): {**_STR, "description": "단락 글. 수식은 \\( … \\) 구간"},
    ("Para", "style"): {"enum": sorted(ir.PARA_STYLES), "default": "indented", "description": "들여쓴 단락 3-1 · 블록 단락 1-1 (R01-079·080)"},
    ("Para", "cont"): {"type": "boolean", "default": False, "description": "앞 원본 쪽에서 이어지는 단락의 뒷부분"},
    ("Para", "join"): {"enum": sorted(ir.JOINS) + [None], "description": "cont 일 때 앞부분과 잇는 법 (cont 이면 필수)"},
    ("Heading", "text"): {**_STR, "description": "제목 글"},
    ("Heading", "level"): {**_LEVEL, "description": "1 가운데 · 2 cell-5 · 3 cell-7 (설정 blocks.heading_*)"},
    ("List", "items"): {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/list_item"}, "description": "목록 항목"},
    ("ListItem", "text"): {**_STR, "description": "항목 글"},
    ("ListItem", "level"): {**_LEVEL, "description": "항목 수준 (2 이상은 1단계로 내고 NESTED_LIST)"},
    ("Footnote", "mark"): {**_STR, "description": "각주 표시 (본문 글 속 표시와 같은 글자)"},
    ("Footnote", "text"): {**_STR, "description": "각주 글. 단락이 여럿이면 \\n 으로 나눈다 (둘째 단락부터 5-3, R16-021)"},
    ("Break", "kind"): {"enum": sorted(ir.BREAK_KINDS), "description": "context 문맥 전환(R01-084~086) · termination 종결선(R01-028)"},
    ("Break", "symbol"): {**_NSTR, "description": "문맥 전환 기호. context 에서 없으면 빈 줄"},
    ("Table", "rows"): {"type": ["array", "null"], "items": {"type": "array", "items": {"type": "string"}},
                        "description": "행마다 칸 글(2행·2칸 이상, 행마다 칸 수 같음). 칸 안 줄바꿈은 칸 안 단락. 없으면 TABLE_SKIPPED (12-24 표 1단계)"},
    ("Box", "children"): {"type": "array", "minItems": 1,
                          "items": {"type": "object", "description": "본문 노드(page·para·heading·list·footnote·break·table·image·box)"},
                          "description": f"상자 안 노드 (R07-014). 상자 안 상자는 {ir.BOX_DEPTH}단계까지(R07-040). "
                                         "맨 앞·맨 뒤 page 는 상자 밖으로 뺀다"},
    ("Box", "title"): {**_NSTR, "description": "딸린 제목 — 위 상자선 바로 위에 빈 줄 없이, 제목 서식은 title_level (R07-009, R04-019)"},
    ("Box", "title_level"): {**_LEVEL, "description": "딸린 제목의 제목 수준 (heading.level 과 같음)"},
    ("Box", "caption"): {**_NSTR, "description": "캡션·출처 — 아래 상자선 바로 아래 5-5에 빈 줄 없이 (R07-009, §9.5.3)"},
    ("Box", "color"): {**_NSTR, "description": "상자 색 — 문서의 상자 색이 서로 다를 때만 여는 상자선 앞에 전사자 주로 (R07-036~038)"},
    ("Box", "note"): {**_NSTR, "description": "상자 앞 전사자 주 글 (§7.4.1 c·d 자리 안내, §7.6.1 상자 관계 — R07-032·035·039)"},
    ("Table", "header_rows"): {"type": ["integer", "null"], "minimum": 0,
                               "description": "열 제목 행 수. 없으면 모름 — 첫 행을 열 제목으로 보고 알림"},
    ("Table", "spans"): {"type": "array", "items": {"type": "array", "items": {"type": "integer", "minimum": 0}}, "description": "복합 표 상위 열 제목이 아우르는 열 수 — rows와 같은 모양, 가려진 칸 0, 1보다 큰 값은 header_rows 2인 표의 첫 행에만 (§11.4.3)"},
}
REQUIRED = {"Para": ["text"], "Heading": ["text"], "List": ["items"], "Footnote": ["mark", "text"], "Break": ["kind"],
            "Box": ["children"]}
DOCS = {"Image": "그림 — 1차 범위 밖이라 놓지 않고 IMAGE_SKIPPED. 다른 필드는 그대로 둔다"}


def _object(cls, extra: dict | None = None) -> dict:
    name = cls.__name__
    props = dict(extra or {})
    for f in dataclasses.fields(cls):
        if f.name == "raw":   # 노드 dict 그대로 — 필드로 드러내지 않는다
            continue
        props[f.name] = FIELDS[(name, f.name)]
    out = {"type": "object", "description": DOCS.get(name) or (cls.__doc__ or "").strip().splitlines()[0],
           "properties": props, "additionalProperties": True}
    req = (["type"] if extra else []) + REQUIRED.get(name, [])
    if req:
        out["required"] = req
    return out


def schema() -> dict:
    defs = {"meta": _object(ir.Meta), "list_item": _object(ir.ListItem),
            "alert": {"type": "object", "description": "원고 읽기 알림 (parse_file·read 가 담고 format_ir 의 findings·asks 로 이어짐)",
                      "properties": {"code": {"type": "string"}, "where": {"type": "string"},
                                     "rules": {"type": "array", "items": {"type": "string"}}, "message": {"type": "string"}},
                      "required": ["code"]}}
    for t, cls in NODES.items():
        defs[t] = _object(cls, {"type": {"const": t}})
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "en_braille_formats IR",
        "description": "영어 서식 엔진 IR {meta, body} — docs/contract/ir_contract.md. 만드는 법: python -m en_braille_formats.ir.schema",
        "type": "object",
        "properties": {"meta": {"$ref": "#/$defs/meta"},
                       "body": {"type": "array", "items": {"oneOf": [{"$ref": f"#/$defs/{t}"} for t in NODES]}},
                       "alerts": {"type": "array", "items": {"$ref": "#/$defs/alert"}}},
        "required": ["body"],
        "$defs": defs,
    }


def dumps() -> str:
    return json.dumps(schema(), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(dumps())

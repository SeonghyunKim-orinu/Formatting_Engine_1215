"""골든 정답 파일 형식 검사 (할 일 1-5a). 형식 설명은 tests/golden/README.md.

정답의 내용이 맞는지는 사람이 PDF와 대조해 확인합니다(review.verified).
이 시험은 파일이 형식을 지키는지, 같은 파일 안의 BRF와 유니코드 정답이 서로 맞는지만 봅니다.
"""
import json
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

import pytest

from en_braille_formats import ir

GOLDEN = Path(__file__).resolve().parent / "golden"
FILES = sorted(GOLDEN.glob("*.toml"))

# North American Braille ASCII(BRF) 64자 → U+2800~U+283F (점 1~6). 정답 파일 검사용.
# 엔진의 BRF 문자표는 출력 직전 변환용으로 따로 둡니다(en_braille_formats/brf.py).
_NABASCII = " A1B'K2L@CIF/MSP\"E3H9O6R^DJG>NTQ,*5<-U8V.%[$+X!&;:4\\0Z7(_?W]#Y)="
_BRF_TO_UNI = {c: chr(0x2800 + i) for i, c in enumerate(_NABASCII)}

KINDS = {"numbers", "layout"}
SOURCE_KEYS = {"example", "compiled", "pdf", "pdf_page", "pdf_check"}
REVIEW_KEYS = {"verified", "checked_by", "checked_on"}


def brf_to_unicode(brf: str) -> str:
    """BRF 문자열을 유니코드 점자로 바꾼다(소문자는 대문자로 보고 바꿈)."""
    return "".join(_BRF_TO_UNI[c] for c in brf.upper())


def _load(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def _is_braille(s: str) -> bool:
    return all(0x2800 <= ord(c) <= 0x28FF for c in s)


def test_golden_files_exist():
    names = {p.stem for p in FILES}
    assert {"example_1_12", "example_1_13"} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_golden_header(path):
    g = _load(path)
    assert g.get("schema") == 1
    assert g.get("kind") in KINDS
    assert g.get("rules"), "검증하는 규칙 번호(rules)가 있어야 합니다"
    assert SOURCE_KEYS <= g.get("source", {}).keys()
    assert REVIEW_KEYS <= g.get("review", {}).keys()
    assert isinstance(g["review"]["verified"], bool)
    if g["review"]["verified"]:
        assert g["review"]["checked_by"] and g["review"]["checked_on"], "확인자·확인일이 필요합니다"


@pytest.mark.parametrize("path", [p for p in FILES if _load(p).get("kind") == "numbers"], ids=lambda p: p.stem)
def test_numbers_cases(path):
    g = _load(path)
    cases = g.get("cases")
    assert cases, "numbers 정답에는 cases가 있어야 합니다"
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "case id가 겹칩니다"
    file_rules = set(g["rules"])
    for c in cases:
        assert {"id", "print", "label", "brf", "expected", "rules"} <= c.keys(), c["id"]
        assert _is_braille(c["expected"]), f"{c['id']}: 정답은 유니코드 점자여야 합니다"
        assert brf_to_unicode(c["brf"]) == c["expected"], f"{c['id']}: brf와 expected가 다릅니다"
        assert set(c["rules"]) <= file_rules, f"{c['id']}: 파일 rules에 없는 규칙 번호"


@pytest.mark.parametrize("path", [p for p in FILES if _load(p).get("kind") == "layout"], ids=lambda p: p.stem)
def test_layout_shape(path):
    g = _load(path)
    ir.validate(json.loads(g["ir"]))                     # 입력 IR이 검증을 통과
    for d in g.get("dictionary", []):
        assert {"text", "brf", "expected"} <= d.keys()
        assert brf_to_unicode(d["brf"]) == d["expected"], d["text"]
    seen = set()
    for ln in g["lines"]:
        assert {"page", "line", "brf", "expected"} <= ln.keys()
        assert 1 <= ln["line"] <= 25 and ln["page"] >= 1
        assert (ln["page"], ln["line"]) not in seen, "같은 줄이 두 번 나옴"
        seen.add((ln["page"], ln["line"]))
        assert brf_to_unicode(ln["brf"]) == ln["expected"]
        assert len(ln["expected"]) <= 40

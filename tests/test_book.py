"""한 권 끝까지 (할 일 4-4): 동화책 「보이지 않아도 괜찮아」 이야기 쪽을 IR로 만들어 BRF까지 낸다.

점자는 정렬 CSV(ueb 점역 결과)를 사전 번역기로 돌려준다. parse_file은 extract 태그(0-4) 뒤에 만들므로
IR은 tests/data/book_pages.toml(쪽 → 문장 번호)과 CSV로 만든다. CSV가 없으면 건너뛴다(저장소에 복사하지 않음).
"""
import csv
import tomllib
from pathlib import Path

import pytest

from en_braille_formats import api, config, ueb
from en_braille_formats.brf import BLANK, to_brf

HERE = Path(__file__).parent
CSV = HERE.parents[1] / "data" / "보이지 않아도 괜찮아_점자정렬.csv"
MAP = tomllib.loads((HERE / "data" / "book_pages.toml").read_text(encoding="utf-8"))

pytestmark = pytest.mark.skipif(not CSV.exists(), reason="동화책 정렬 CSV 없음")


@pytest.fixture(scope="module")
def book():
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    entries, body = {}, []
    title = rows[MAP["title"]]
    entries[title["text"]] = title["uni_brl"]
    for pg in MAP["pages"]:
        sent = rows[pg["first"]: pg["last"] + 1]
        text = " ".join(r["text"] for r in sent)
        entries[text] = BLANK.join(ueb.normalize(r["uni_brl"]) for r in sent)   # 단락 = 문장 점자를 빈칸 하나로
        body += [{"type": "page", "n": pg["n"]}, {"type": "para", "style": "indented", "text": text}]
    data = {"meta": {"language": "en", "title": title["text"]}, "body": body}
    return api.format_ir(data, ueb.DictTranslator(entries)), MAP["pages"]


@pytest.fixture(scope="module")
def cfg():
    return config.load()


def test_book_comes_out_whole(book, cfg):
    res, _ = book
    assert res.engine_errors == []
    assert res.lint == []
    assert res.preserve_ok, res.preserve_problems


@pytest.mark.rule("R01-051")
def test_every_line_and_page_fits(book, cfg):
    res, _ = book
    for page in res.pages:
        assert len(page) <= cfg.lines_per_page
        assert all(len(ln) <= cfg.cells_per_line for ln in page)


@pytest.mark.rule("R01-092")
@pytest.mark.rule("R01-095")
def test_every_print_page_number_is_in_braille_in_order(book):
    res, pages = book
    found = []
    for p in res.pages:
        for k, ln in enumerate(to_brf(x) for x in p):
            if ln.startswith("---"):                                  # 쪽 바뀜 표시 줄
                found.append(ln.lstrip("-"))
            elif k == 0 and ln.rstrip().split(" ")[-1].startswith("#"):   # 1줄에서 시작한 원본 쪽
                found.append(ln.rstrip().split(" ")[-1])
    want = ["#" + "".join("JABCDEFGHI"[int(d)] for d in pg["n"]) for pg in pages]
    assert found == want


@pytest.mark.rule("R01-064")
def test_title_on_first_braille_page(book):
    res, _ = book
    assert to_brf(res.pages[0][0]).strip().startswith(",X'S ,OKAY")
    assert res.pages[0][1] == ""


def test_brf_text_shape(book):
    res, _ = book
    assert res.brf.count("\f") == len(res.pages)
    assert res.brf.endswith("\r\n\f")
    assert all(ch in "\r\n\f" or " " <= ch <= "_" for ch in res.brf)     # NABASCII 대문자 범위
    assert "\n" not in res.brf.replace("\r\n", "")

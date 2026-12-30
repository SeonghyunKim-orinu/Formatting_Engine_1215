"""한 권 끝까지 (할 일 4-4): 동화책 「보이지 않아도 괜찮아」 이야기 쪽을 IR로 만들어 BRF까지 낸다.

점자는 정렬 CSV(ueb 점역 결과)를 사전 번역기로 돌려준다. parse_file은 extract 태그(0-4) 뒤에 만들므로
IR은 tests/data/book_pages.toml(쪽 → 문장 번호)과 CSV로 만든다. CSV가 없으면 건너뛴다(저장소에 복사하지 않음).
"""
import csv
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from pathlib import Path

import pytest

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats import translate as translators
from en_braille_formats.brf import BLANK, to_brf

import workspace

HERE = Path(__file__).parent
CSV = workspace.book_csv()   # EN_BF_DATA_PATH, 없으면 ../data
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
        entries[text] = BLANK.join(translators.normalize(r["uni_brl"]) for r in sent)   # 단락 = 문장 점자를 빈칸 하나로
        body += [{"type": "page", "n": pg["n"]}, {"type": "para", "style": "indented", "text": text}]
    data = {"meta": {"language": "en", "title": title["text"]}, "body": body}
    return api.run(data, translators.DictTranslator(entries)), MAP["pages"]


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


PDF = workspace.book_pdf()


@pytest.mark.rule("R01-092")
@pytest.mark.skipif(not PDF.exists(), reason="동화책 인쇄 PDF 없음")
def test_print_pdf_page_boundaries_match_page_map():
    """4-2를 실제 인쇄 PDF(InDesign, 32쪽)로: 문장마다 놓인 원본 쪽이 손으로 만든 쪽 지도와 같다.

    인쇄소 꼬리표 줄은 걷히고, 앞뒤 부속 쪽(PDF 1~4·30~32쪽)은 원고에 글이 없어 PAGE_COUNT_MISMATCH로 묻는다.
    쪽 번호가 인쇄되지 않은 그림책이라 「쪽 번호를 읽지 못해 셈」도 묻는다(12-23 W45).
    문장 68 「Roxy!」는 PDF에서 뽑히는 글이 아니지만(그림 속 글), 앞 쪽(19쪽) 글이 문장 67에서 끝나므로 쪽 경계를
    앞 쪽 끝에 맞추면(12-23 W40) 쪽 지도대로 20쪽에 놓인다(전에는 이 문장 하나만 달랐음).
    """
    from en_braille_formats.structure import pdfpages
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    first, last = MAP["pages"][0]["first"], MAP["pages"][-1]["last"]
    body = [{"type": "page", "n": "0"}] + [{"type": "para", "text": rows[i]["text"], "src": i}
                                            for i in range(first, last + 1)]     # 쪽 번호 = PDF 쪽 − 1 (indd)
    res, alerts = pdfpages.place_pages({"meta": {}, "body": body}, pdfpages.read_pdf_pages(PDF))
    want = {i: pg["n"] for pg in MAP["pages"] for i in range(pg["first"], pg["last"] + 1)}
    got, cur = {}, None
    for n in res["body"]:
        if n["type"] == "page":
            cur = n["n"]
        elif "src" in n:
            got[n["src"]] = cur
    assert [i for i in want if got.get(i) != want[i]] == []
    assert {a[1] for a in alerts} == {f"원본 쪽 {k}" for k in (1, 2, 3, 4, 30, 31, 32)} | {"문서 전체"}
    assert [a[3] for a in alerts if a[1] == "문서 전체"][0].startswith("인쇄 PDF에서 쪽 번호를 읽지 못해")  # 쪽 번호 없는 그림책 (W45)

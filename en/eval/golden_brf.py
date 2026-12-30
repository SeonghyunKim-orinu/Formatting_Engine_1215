"""골든 정답 ↔ BANA 공식 BRF 대조표 (ROADMAP 24 GB, docs/golden_basis.md 4절).

실행: python eval/golden_brf.py   →  out/golden_brf_대조.md

공식 BRF(01·04·08·16장)는 보조 증인입니다. 기준은 원본 PDF이고, 이 표는 정답 파일·verified를 고치지 않습니다.
- 예시: 제목 줄(`,EXAMPLE #A-#I3`) 뒤의 `7777…` 줄과 `GGGG…` 줄 사이를 예시 구간으로 봅니다.
- 견본: 1줄에 `,SAMPLE #A-#A3`가 있는 BRF 쪽과, 25줄에 같은 견본 이름이 있는 다음 쪽을 구간으로 봅니다.
- 골든의 쪽마다 「골든 줄 번호 + 어긋남 = 구간 줄」의 어긋남 하나를 골라(같은 줄이 가장 많은 것) 줄끼리 맞춥니다.
  BRF는 예시를 본문 쪽 안에 넣었으므로 줄 번호가 다르고, 이 어긋남은 그 차이입니다.
- 줄은 오른쪽 빈칸을 빼고 대문자로 비교합니다(BRF는 대소문자 구별 없음). `cells`가 있는 줄은 그 칸만.
- numbers 골든: 정답 BRF가 예시 구간 안에 낱말(빈칸으로 나뉜 덩이)로 있는지 봅니다.
- 엔진 열은 지금 엔진 결과가 골든과 같은지(골든 시험과 같은 비교)입니다.

자료 폴더는 tests/workspace.py(`EN_BF_DATA_PATH`, 없으면 작업 공간 data/).
"""
import json
import re
import sys
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats.brf import to_brf
from en_braille_formats.layout import numbers
from en_braille_formats import translate as translators

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
sys.path.insert(0, str(ROOT / "tests"))
import workspace  # noqa: E402
from test_golden import _numbers_input  # noqa: E402

FORMATS = "Braille Formats Principles of Print-to-Braille Transcription, 2016"
BRF_FILES = {"01": "01_Basic Principles and General Formats.brf", "04": "04_Headings.brf",
             "08": "08_Lists.brf", "16": "16_Notes.brf"}
BLANK = "⠀"
DIGITS = "JABCDEFGHI"  # BRF 숫자 0~9 (숫자 표시 # 뒤)


@dataclass
class Row:
    """구간의 한 줄: BRF 쪽(1부터)·줄(1부터)·글."""
    page: int
    line: int
    text: str
    tn: bool = False  # BRF 전사자 주(`@.<` … `@.>`) 안의 줄


def mark_tn(rows: list[Row]) -> list[Row]:
    """전사자 주 줄에 표시. 견본의 전사자 주는 BRF 쪽 안에 실제 쪽을 흉내 내려고 넣은 설명이라 골든과 줄이 맞지 않음."""
    inside = False
    for r in rows:
        if "@.<" in r.text:
            inside = True
        r.tn = inside
        if "@.>" in r.text:
            inside = False
    return rows


def brf_num(s: str) -> str:
    """'1-10' → '#A-#AJ' (BRF 숫자 표기)."""
    return "-".join("#" + "".join(DIGITS[int(d)] for d in part) for part in s.split("-"))


def load_pages(path: Path) -> list[list[str]]:
    raw = path.read_bytes().decode("ascii").replace("\r\n", "\n")
    return [p.split("\n") for p in raw.split("\f")]


def example_region(pages: list[list[str]], num: str) -> list[Row] | None:
    """제목 줄 뒤 첫 `7777…`부터 `GGGG…`까지(쪽을 넘으면 그 쪽의 1·25줄은 뺌)."""
    title = f",EXAMPLE {brf_num(num)}3"
    for pi, lines in enumerate(pages):
        for li, text in enumerate(lines):
            if title in text.upper():
                rows, inside = [], False
                for pj in range(pi, len(pages)):
                    for lj, t in enumerate(pages[pj]):
                        if pj == pi and lj <= li:
                            continue
                        if pj > pi and lj in (0, 24):  # 다음 쪽의 쪽 번호 줄
                            continue
                        u = t.upper()
                        if not inside:
                            if u.startswith("7777777777"):
                                inside = True
                            continue
                        if u.startswith("GGGGGGGGGG"):
                            return mark_tn(rows)
                        rows.append(Row(pj + 1, lj + 1, t.rstrip().upper()))
                return rows or None
    return None


def sample_region(pages: list[list[str]], num: str) -> list[Row] | None:
    """1줄에 견본 제목이 있는 쪽 + 25줄에 같은 이름이 이어지는 다음 쪽."""
    name = f",SAMPLE {brf_num(num)}"
    for pi, lines in enumerate(pages):
        if lines and (name + "3") in lines[0].upper():
            rows = [Row(pi + 1, i + 1, t.rstrip().upper()) for i, t in enumerate(lines[:25])]
            nxt = pi + 1
            if nxt < len(pages) and len(pages[nxt]) >= 25 and name in pages[nxt][24].upper():
                rows += [Row(nxt + 1, i + 1, t.rstrip().upper()) for i, t in enumerate(pages[nxt][:25])]
            return mark_tn(rows)
    return None


def region_for(stem: str, pages_by_ch: dict) -> tuple[list[Row] | None, str]:
    m = re.match(r"(example|sample)_(\d+)_(\d+)", stem)
    kind, ch, n = m.groups()
    num = f"{ch}-{n}"
    chapter = f"{int(ch):02d}"
    pages = pages_by_ch[chapter]
    rows = example_region(pages, num) if kind == "example" else sample_region(pages, num)
    return rows, BRF_FILES[chapter]


def want_text(ln: dict, width: int) -> tuple[str, tuple[int, int] | None]:
    rng = ln.get("cells")
    text = to_brf(ln["expected"].replace(BLANK, " ")).upper().rstrip()
    if rng:
        a, b = (int(x) for x in rng.split("-"))
        return text, (a, b)
    return text, None


def same(region_text: str, want: str, cells: tuple[int, int] | None, width: int) -> bool:
    if cells:
        a, b = cells
        return region_text.ljust(width)[a - 1:b] == want.ljust(b - a + 1)[: b - a + 1]
    return region_text == want


def align(lines: list[dict], rows: list[Row], width: int) -> dict[int, Row | None]:
    """골든 줄들(한 쪽)에 맞는 구간 줄. 같은 줄이 가장 많은 어긋남 하나."""
    best, best_hits = None, -1
    for off in range(-25, len(rows) + 25):
        hits = 0
        for ln in lines:
            k = ln["line"] - 1 + off
            if 0 <= k < len(rows):
                w, c = want_text(ln, width)
                hits += same(rows[k].text, w, c, width)
        if hits > best_hits:
            best, best_hits = off, hits
    out = {}
    for ln in lines:
        k = ln["line"] - 1 + best
        out[id(ln)] = rows[k] if 0 <= k < len(rows) else None
    return out


def engine_lines(g: dict) -> list[list[str]]:
    tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
    res = api.run(json.loads(g["ir"]), tr, overrides=g.get("config"),
                        end_statement=g.get("options", {}).get("end_statement", False))
    return res.pages


def engine_same(pages: list[list[str]], ln: dict, width: int) -> bool:
    try:
        got = pages[ln["page"] - 1][ln["line"] - 1]
    except IndexError:
        return False
    want = ln["expected"]
    if ln.get("cells"):
        a, b = (int(x) for x in ln["cells"].split("-"))
        return got.ljust(width, BLANK)[a - 1:b] == want.ljust(b - a + 1, BLANK)
    return got.ljust(width, BLANK) == want.ljust(width, BLANK)


def show(text: str, cells: tuple[int, int] | None, width: int) -> str:
    return ((" " * (cells[0] - 1)) + text if cells else text).ljust(width)


def layout_section(g: dict, rows: list[Row], width: int) -> tuple[list[str], dict]:
    eng = engine_lines(g)
    count = {"same": 0, "diff": 0, "tn": 0, "none": 0, "eng_diff": 0}
    out = ["```text", f"{'':>12} |" + "".join(str(i // 10) if i % 10 == 0 else " " for i in range(1, width + 1)) + "|",
           f"{'':>12} |" + "".join(str(i % 10) for i in range(1, width + 1)) + "|"]
    for page in sorted({ln["page"] for ln in g["lines"]}):
        lines = [ln for ln in g["lines"] if ln["page"] == page]
        match = align(lines, rows, width)
        for ln in lines:
            w, c = want_text(ln, width)
            r = match[id(ln)]
            e_ok = engine_same(eng, ln, width)
            if r is None:
                mark, count["none"] = "BRF 줄 없음", count["none"] + 1
            elif same(r.text, w, c, width):
                mark, count["same"] = "= BRF", count["same"] + 1
            elif r.tn:
                mark, count["tn"] = "BRF 전사자 주 자리(비교 안 함)", count["tn"] + 1
            else:
                mark, count["diff"] = "≠ BRF", count["diff"] + 1
            count["eng_diff"] += not e_ok
            where = f"BRF {r.page}쪽 {r.line}줄" if r else "-"
            note = f"  {mark} · {where} · 엔진 {'=' if e_ok else '≠'}"
            if ln.get("skip"):
                note += " · 시험 제외(skip)"
            out.append(f"골든 {ln['page']}쪽{ln['line']:>3}줄 |{show(w, c, width)}|{note}")
            if r is not None and mark == "≠ BRF":
                out.append(f"{'BRF':>12} |{r.text.ljust(width)}|" + (f"  (칸 {c[0]}~{c[1]}만 비교)" if c else ""))
    out.append("```")
    return out, count


def numbers_section(g: dict, rows: list[Row]) -> tuple[list[str], dict]:
    tokens = {}
    for r in rows:
        for t in r.text.split():
            tokens.setdefault(t, r)
    count = {"same": 0, "diff": 0, "tn": 0, "none": 0, "eng_diff": 0}
    out = ["| 칸 | 인쇄 | 정답 BRF | 공식 BRF | 엔진 |", "|---|---|---|---|---|"]
    for c in g["cases"]:
        want = to_brf(c["expected"]).upper()
        r = tokens.get(want)
        first, last, cont = _numbers_input(c)
        e_ok = numbers.print_label(first, last, cont=cont) == c["expected"]
        count["same" if r else "diff"] += 1
        count["eng_diff"] += not e_ok
        hit = f"있음 ({r.page}쪽 {r.line}줄)" if r else "**없음**"
        skip = " · 시험 제외" if c.get("skip") else ""
        out.append(f"| {c['id']} | {c['print']} | `{want}` | {hit} | {'=' if e_ok else '≠'}{skip} |")
    return out, count


def main() -> None:
    width = config.load().cells_per_line
    base = workspace.data_dir() / FORMATS / FORMATS
    pages_by_ch = {ch: load_pages(base / name) for ch, name in BRF_FILES.items()}
    files = sorted(GOLDEN.glob("*.toml"))
    head = [f"# 골든 정답 ↔ BANA 공식 BRF 대조 ({date.today().isoformat()} 만듦)", "",
            "공식 BRF는 **보조 증인**입니다(기준은 원본 PDF, `docs/golden_basis.md` 4절). 이 표는 정답 파일과 `verified`를 고치지 않습니다.",
            "`= BRF`: 골든 줄이 공식 BRF의 예시 줄과 칸까지 같음 · `≠ BRF`: 다름(아래 줄에 BRF) · 엔진 `=`/`≠`: 지금 엔진 결과와 골든.",
            "BRF는 예시를 본문 쪽 안에 넣어 줄 번호가 다르므로, 골든 쪽마다 같은 줄이 가장 많은 어긋남으로 맞췄습니다.",
            "`전사자 주 자리`: 골든 줄이 BRF의 전사자 주(`@.<…@.>`, 견본 쪽을 설명하는 글) 줄에 맞닿아 비교할 수 없음.",
            "`BRF 줄 없음`: 골든 줄이 BRF 예시 구간(`7777…`~`GGGG…`) 밖 — 예: 목록 앞뒤 빈 줄은 PDF에는 있고 BRF 구간에는 없음.", "",
            "| 골든 | 예시 | PDF 쪽 | 공식 BRF | 줄 = BRF | ≠ BRF | 전사자 주 자리 | BRF 줄 없음 | 엔진 ≠ 골든 | verified |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    body, total = [], {"same": 0, "diff": 0, "tn": 0, "none": 0, "eng_diff": 0}
    for path in files:
        g = tomllib.loads(path.read_text(encoding="utf-8"))
        src = g["source"]
        rows, brf_name = region_for(path.stem, pages_by_ch)
        if not rows:
            head.append(f"| {path.stem} | {src['example']} | {src.get('pdf_page', '')} | **구간 못 찾음** | | | | | | |")
            continue
        sec, cnt = (layout_section(g, rows, width) if g["kind"] == "layout" else numbers_section(g, rows))
        for k in total:
            total[k] += cnt[k]
        span = sorted({r.page for r in rows})
        where = f"{brf_name[:2]}장 {span[0]}쪽" + (f"~{span[-1]}쪽" if len(span) > 1 else "")
        ver = "true" if g["review"].get("verified") else "false"
        head.append(f"| [{path.stem}](#{path.stem}) | {src['example']} | {src.get('pdf_page', '')} | {where} | "
                    f"{cnt['same']} | {cnt['diff']} | {cnt['tn']} | {cnt['none']} | {cnt['eng_diff']} | {ver} |")
        body += ["", f"## {path.stem}", "", f"- {src['example']} · PDF {src.get('pdf_page', '')}쪽 · 공식 BRF `{brf_name}` {where}",
                 f"- 정답 파일: `tests/golden/{path.name}` · 규칙: {', '.join(g['rules'])}", ""] + sec
    head += ["", f"합계: 줄 = BRF {total['same']} · ≠ BRF {total['diff']} · 전사자 주 자리 {total['tn']} · BRF 줄 없음 {total['none']} · 엔진 ≠ 골든 {total['eng_diff']}"]
    dest = ROOT / "out" / "golden_brf_대조.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(head + body) + "\n", encoding="utf-8")
    print(f"골든 {len(files)}개 → {dest.relative_to(ROOT)}")
    print(f"줄 = BRF {total['same']} · ≠ BRF {total['diff']} · 전사자 주 자리 {total['tn']} · BRF 줄 없음 {total['none']} · 엔진 ≠ 골든 {total['eng_diff']}")


if __name__ == "__main__":
    main()

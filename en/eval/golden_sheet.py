"""골든 정답 대조표 만들기: 작성자가 원본 PDF와 나란히 놓고 정답을 확인하기 위한 보기 파일 (ROADMAP 「함께」).

실행: python eval/golden_sheet.py   →  out/golden_대조.md
골든 하나마다: 예시 이름, 통합본 줄, 원본 PDF 파일·쪽(링크), 검증 규칙, 대조 상태,
정답 줄(BRF, 칸 눈금 40칸)과 지금 엔진 결과가 같은지(✓/✗/비교 안 함). numbers 골든은 칸마다 정답과 결과.
확인한 골든은 tests/golden/<파일>.toml 의 [review]에 verified = true, checked_by, checked_on 을 적는다.
"""
import json
import sys
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from datetime import date
from pathlib import Path
from urllib.parse import quote

from en_braille_formats import pipeline as api
from en_braille_formats import config
from en_braille_formats.layout import numbers
from en_braille_formats import translate as translators
from en_braille_formats.brf import to_brf

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
REF = ("docs/reference/BANA 영어 점자 지침/English Braille Formats - 영어 점자 도서 제작 지침 원문/"
       "English Braille Formats - 복사본")
PDF_DIR = REF + "/Braille Formats Principles of Print-to-Braille Transcription, 2016"
COMPILED = REF + "/Braille Formats Compile Version.md"
sys.path.insert(0, str(ROOT / "tests"))
from test_golden import _numbers_input  # noqa: E402  (시험과 같은 입력 변환)

BLANK = "⠀"


def link(path: str, label: str, frag: str = "") -> str:
    return f"[{label}](../../{quote(path)}{frag})"


def ruler(width: int) -> list[str]:
    tens = "".join(str(i // 10 % 10) if i % 10 == 0 else " " for i in range(1, width + 1))
    ones = "".join(str(i % 10) for i in range(1, width + 1))
    return [f"{'cell':>9} |{tens}|", f"{'':>9} |{ones}|"]


def layout(g: dict, width: int) -> tuple[list[str], int, int]:
    tr = translators.DictTranslator({d["text"]: d["expected"] for d in g.get("dictionary", [])})
    res = api.run(json.loads(g["ir"]), tr, overrides=g.get("config"),
                        end_statement=g.get("options", {}).get("end_statement", False))
    rows, ok, bad = ruler(width), 0, 0
    for ln in g["lines"]:
        try:
            got = res.pages[ln["page"] - 1][ln["line"] - 1]
        except IndexError:
            got = None
        rng = ln.get("cells")
        want = ln["expected"]
        if rng:
            a, b = (int(x) for x in rng.split("-"))
            same = got is not None and got.ljust(width, BLANK)[a - 1:b] == want.ljust(b - a + 1, BLANK)
            shown = " " * (a - 1) + ln["brf"]
        else:
            same = got is not None and got.ljust(width, BLANK) == want.ljust(width, BLANK)
            shown = ln["brf"]
        mark = "비교 안 함 — " + ln["skip"] if ln.get("skip") else ("✓" if same else "✗")
        ok += mark == "✓"
        bad += mark == "✗"
        rows.append(f"쪽{ln['page']:>2} 줄{ln['line']:>2} |{shown.ljust(width)}|  {mark}")
        if mark == "✗" or (ln.get("skip") and got is not None and not same):
            rows.append(f"{'엔진':>9} |{(to_brf(got) if got is not None else '(줄 없음)').ljust(width)}|")
    return rows, ok, bad


def main() -> None:
    width = config.load().cells_per_line
    files = sorted(GOLDEN.glob("*.toml"))
    out = [f"# 골든 정답 대조표 ({date.today().isoformat()} 만듦)", "",
           "원본 PDF를 옆에 열고 **정답 줄(BRF)이 PDF와 칸까지 같은지** 확인합니다. ✓/✗는 지금 엔진 결과와의 비교입니다(정답 확인과는 별개).",
           "확인했으면 `tests/golden/<파일>.toml`의 `[review]`에 `verified = true`, `checked_by`, `checked_on`을 적습니다.", "",
           "| 파일 | 예시 | PDF 쪽 | 대조 |", "|---|---|---|---|"]
    body = []
    for path in files:
        g = tomllib.loads(path.read_text(encoding="utf-8"))
        src, rv = g["source"], g["review"]
        state = f"확인 {rv['checked_by']} {rv['checked_on']}" if rv.get("verified") else "**대조 전**"
        out.append(f"| [{path.stem}](#{path.stem}) | {src['example']} | {src.get('pdf_page', '')} | {state} |")
        line = src["compiled"].split(":")[-1]
        body += ["", f"## {path.stem}", "",
                 f"- 예시: {src['example']}",
                 f"- 원문: {link(COMPILED, src['compiled'], '#L' + line)} · PDF: "
                 f"{link(PDF_DIR + '/' + src['pdf'], src['pdf'])} **{src.get('pdf_page', '')}쪽**",
                 f"- 정답 파일: [tests/golden/{path.name}](../tests/golden/{quote(path.name)}) · 규칙: {', '.join(g['rules'])}",
                 f"- 대조: {state}" + (f" · 대조 기록: {src['pdf_check']}" if src.get("pdf_check") else "")]
        if g.get("ir_note"):
            body.append(f"- 입력 메모: {g['ir_note']}")
        if g["kind"] == "layout":
            rows, ok, bad = layout(g, width)
            body += [f"- 엔진 비교: ✓ {ok} · ✗ {bad}", "", "```text", *rows, "```"]
        else:
            body += ["", "| 칸 | 인쇄 | 정답 BRF | 엔진 | |", "|---|---|---|---|---|"]
            for c in g["cases"]:
                first, last, cont = _numbers_input(c)
                got = numbers.print_label(first, last, cont=cont)
                mark = "비교 안 함 — " + c["skip"] if c.get("skip") else ("✓" if got == c["expected"] else "✗")
                body.append(f"| {c['column']} | {c['print']} | `{c['brf']}` | `{to_brf(got).lower()}` | {mark} |")
    dest = ROOT / "out" / "golden_대조.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(out + body) + "\n", encoding="utf-8")
    print(f"골든 {len(files)}개 → {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

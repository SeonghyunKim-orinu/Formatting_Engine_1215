"""다시 놓아 보기: BANA 공식 BRF 예시의 점자를 걷어내 블록으로 되찾고, 엔진으로 다시 놓아 같은 줄이 나오는지 본다 (12-21).

실행: uv run python scripts/relayout.py   →  out/relayout_대조.md

- 대상: 01·04·08·16장 BRF의 예시(`7777…`~`GGGG…` 구간). 범위 판정은 scripts/relayout_catalog.toml (「밖」은 놓지 않음).
- 걷어내기는 check.unformat(설정만 읽는 독립 파서), 번역기는 걷어낸 점자를 그대로 돌려주는 사전 번역기.
  그래서 점역은 빼고 **줄 만들기·쪽 채우기·블록 서식만** 봅니다.
- 비교: 예시 줄(전사자 주 줄은 뺌)과 엔진 결과 줄(쪽 번호 자리는 뺌)을 앞뒤 빈 줄을 떼고 차례대로.
  예시는 쪽 안의 조각이라 쪽 안 자리(25줄, 1줄 쪽 번호)에 달린 서식은 같게 나오지 않을 수 있습니다(「부분」).
- 공식 BRF는 보조 증인입니다(docs/golden_basis.md). 다르다고 바로 엔진 결함이 아니고, 원본 PDF·규칙 문장으로 따집니다.

자료 폴더는 tests/workspace.py(`EN_BF_DATA_PATH`). 정답 파일·verified는 건드리지 않습니다.
"""
import difflib
import re
import sys
import tomllib
from datetime import date
from pathlib import Path

from en_braille_formats import api
from en_braille_formats.check import unformat as uf
from en_braille_formats.common import config
from en_braille_formats.common.brf import BLANK, to_brf, to_unicode
from en_braille_formats.translate import translators

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import workspace  # noqa: E402

FORMATS = "Braille Formats Principles of Print-to-Braille Transcription, 2016"
CHAPTERS = {"1": "01_Basic Principles and General Formats.brf", "4": "04_Headings.brf",
            "8": "08_Lists.brf", "16": "16_Notes.brf"}
DIGITS = "JABCDEFGHI"
TAIL_KEY, TAIL = "[비교하지 않음]", "⠭⠭⠭"
_TAIL_NUMBER = re.compile(f"{BLANK}{{3,}}[⠁-⠿]*⠼[⠁-⠿⠤]+$")   # 줄 오른쪽 끝 쪽 번호(앞 빈칸 3칸 이상)


def brf_num(s: str) -> str:
    return "-".join("#" + "".join(DIGITS[int(d)] for d in part) for part in s.split("-"))


def load_pages(path: Path) -> list[list[str]]:
    raw = path.read_bytes().decode("ascii").replace("\r\n", "\n")
    return [p.split("\n")[:25] for p in raw.split("\f")]


def example_regions(pages: list[list[str]], ch: str) -> dict[str, tuple[int, list[str]]]:
    """예시 번호 → (BRF 쪽, 구간 줄 BRF 글). 제목 뒤, 다음 예시 제목 전의 첫 `7777…`부터 `GGGG…`까지.

    구간이 BRF 쪽을 넘으면 넘어간 쪽의 1·25줄(BRF 자체 쪽 번호 줄)은 뺍니다.
    """
    flat = [(pi + 1, li + 1, t.upper().rstrip()) for pi, p in enumerate(pages) for li, t in enumerate(p)]
    out = {}
    for n in range(1, 40):
        num = f"{ch}-{n}"
        title = f",EXAMPLE {brf_num(num)}3"
        hit = next((k for k, (_, _, t) in enumerate(flat) if title in t), None)
        if hit is None:
            continue
        rows, inside = [], False
        for p, line, t in flat[hit + 1:]:
            if not inside:
                if ",EXAMPLE #" in t:
                    break
                inside = t.startswith("7777777777")
                continue
            if t.startswith("GGGGGGGGGG"):
                break
            if p != flat[hit][0] and line in (1, 25):
                continue
            rows.append(t)
        if rows:
            out[num] = (flat[hit][0], rows)
    return out


def engine_lines(pages: list[list[str]]) -> list[str]:
    """엔진 쪽들을 한 줄 목록으로: 쪽 번호 자리(1줄 둘째 쪽부터·25줄 오른쪽 끝 번호)는 떼고 오른쪽 빈칸도 뗌."""
    out = []
    for pi, page in enumerate(pages):
        for li, line in enumerate(page):
            line = line.rstrip(BLANK)
            if li == len(page) - 1 or (li == 0 and pi > 0):
                line = _TAIL_NUMBER.sub("", line).rstrip(BLANK)
            out.append(line)
    return out


def trim(lines: list[str]) -> list[str]:
    while lines and not lines[0]:
        lines = lines[1:]
    while lines and not lines[-1]:
        lines = lines[:-1]
    return lines


def relayout(rows: list[str], cfg) -> dict:
    uni = [to_unicode(r) for r in rows]
    r = uf.unformat(uni, cfg)
    skip = {i for i, _ in r.skipped}
    want = trim([u.rstrip(BLANK) for i, u in enumerate(uni) if i not in skip])
    data, entries = uf.to_ir(r)
    # 시험 장치: 들여쓴 단락이 하나도 없으면 엔진이 문서 전체를 3-1로 바꾸므로(R01-082) 비교하지 않는 들여쓴 단락을 맨 앞에 둠.
    # 맨 끝에 두면 원본 쪽 끝에 놓이는 각주가 그 뒤로 가므로 앞에 둔다.
    lead = not any(n.get("style") == "indented" for n in data["body"])
    if lead:
        data["body"].insert(0, {"type": "para", "style": "indented", "text": TAIL_KEY})
        entries[TAIL_KEY] = TAIL
    if not any(b["type"] != "page" for b in data["body"]):
        return {"status": "블록 없음", "r": r, "want": want, "got": [], "errors": []}
    try:
        res = api.format_ir(data, translators.DictTranslator(entries), cfg, end_statement=False)
    except ValueError as e:                      # IRError 등: 되찾은 블록이 IR 약속에 맞지 않음
        return {"status": "IR 오류", "r": r, "want": want, "got": [], "errors": [str(e)]}
    if res.engine_errors:
        return {"status": "엔진 오류", "r": r, "want": want, "got": [], "errors": res.engine_errors}
    got = engine_lines(res.pages)
    if lead:
        got = got[got.index(BLANK * 2 + TAIL) + 1:]
    got = trim(got)
    status = "일치" if got == want else "다름"
    return {"status": status, "r": r, "want": want, "got": got, "errors": [],
            "same": sum(m.size for m in difflib.SequenceMatcher(a=want, b=got, autojunk=False).get_matching_blocks())}


def show(lines: list[str], width: int) -> list[str]:
    return [to_brf(x).ljust(width) for x in lines]


def main() -> None:
    cfg = config.load()
    width = cfg.cells_per_line
    catalog = tomllib.loads((ROOT / "scripts" / "relayout_catalog.toml").read_text(encoding="utf-8"))["example"]
    base = workspace.data_dir() / FORMATS / FORMATS
    regions = {}
    for ch, name in CHAPTERS.items():
        for num, v in example_regions(load_pages(base / name), ch).items():
            regions[num] = (name[:2], *v)
    order = sorted(set(regions) | set(catalog), key=lambda s: tuple(int(x) for x in s.split("-")))
    count: dict[str, int] = {}
    table = ["| 예시 | 범위 | 공식 BRF | 결과 | 같은 줄 | 모호 | 메모 |", "|---|---|---|---|---|---|---|"]
    body = []
    for num in order:
        cat = catalog.get(num, {"scope": "?", "note": "목록에 없음 — relayout_catalog.toml에 더할 것"})
        if num not in regions:
            status, where = "BRF 구간 없음", "-"
            table.append(f"| {num} | {cat['scope']} | {where} | {status} | | | {cat['note']} |")
            count[status] = count.get(status, 0) + 1
            continue
        ch, page, rows = regions[num]
        where = f"{ch}장 {page}쪽"
        if cat["scope"] == "밖":
            table.append(f"| {num} | 밖 | {where} | 놓지 않음 | | | {cat['note']} |")
            count["밖"] = count.get("밖", 0) + 1
            continue
        out = relayout(rows, cfg)
        status = out["status"]
        key = f"{cat['scope']}·{status}"
        count[key] = count.get(key, 0) + 1
        same = f"{out.get('same', 0)}/{len(out['want'])}" if out["want"] else ""
        amb = len(out["r"].ambiguous)
        table.append(f"| [{num}](#example-{num}) | {cat['scope']} | {where} | {status} | {same} | {amb or ''} | {cat['note']} |")
        body += ["", f"## Example {num}", "", f"- 범위: {cat['scope']} — {cat['note']} · 공식 BRF {where}",
                 "- 되찾은 블록: " + ", ".join(b.kind + (f"({b.page.get('n')})" if b.page else "") for b in out["r"].blocks)]
        if out["r"].skipped:
            body.append(f"- 건너뛴 줄: {len(out['r'].skipped)}줄(전사자 주 — 엔진이 만들지 않음)")
        for i, why in out["r"].ambiguous:
            body.append(f"- 모호: 구간 {i + 1}줄 — {why}")
        for e in out["errors"]:
            body.append(f"- 엔진 오류: {e}")
        if status == "다름":
            body += ["", "```text", f"{'':>6} |{'공식 BRF 예시'.ljust(width - 6)}|  |엔진 다시 놓기", ]
            w, g = show(out["want"], width), show(out["got"], width)
            for k in range(max(len(w), len(g))):
                a = w[k] if k < len(w) else " " * width
                b = g[k] if k < len(g) else " " * width
                mark = "  " if a == b else "≠ "
                body.append(f"{k + 1:>6} |{a}|{mark}|{b}|")
            body.append("```")
    head = [f"# 다시 놓아 보기 — BANA 공식 BRF 예시 ({date.today().isoformat()} 만듦)", "",
            "공식 BRF 예시의 점자를 `check.unformat`으로 걷어내 블록으로 되찾고, 그 점자를 그대로 돌려주는 번역기로 엔진에 다시 놓았습니다.",
            "점역은 빼고 줄 만들기·쪽 채우기·블록 서식만 봅니다. 공식 BRF는 보조 증인입니다(`docs/golden_basis.md`).",
            "`같은 줄`은 차례를 지키며 같은 줄 수 / 예시 줄 수(전사자 주 줄 뺌), `모호`는 걷어내기가 정하지 못한 곳 수.", "",
            "합계: " + " · ".join(f"{k} {v}" for k, v in sorted(count.items())), ""]
    dest = ROOT / "out" / "relayout_대조.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(head + table + body) + "\n", encoding="utf-8")
    print(f"예시 {len(order)}개 → {dest.relative_to(ROOT)}")
    print("합계: " + " · ".join(f"{k} {v}" for k, v in sorted(count.items())))


if __name__ == "__main__":
    main()

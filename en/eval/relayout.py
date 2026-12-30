"""다시 놓아 보기: BANA 공식 BRF 예시의 점자를 걷어내 블록으로 되찾고, 엔진으로 다시 놓아 같은 줄이 나오는지 본다 (12-21).

실행: python eval/relayout.py   →  out/relayout_대조.md

- 대상: 01·04·08·16장 BRF의 예시(`7777…`~`GGGG…` 구간)와 견본(목록에 적은 BRF 쪽 범위).
  범위 판정은 eval/relayout_catalog.toml (「밖」은 놓지 않음).
- 견본은 지침서 쪽 틀(1줄 견본 제목·쪽 번호, 다음 줄 부제, 25줄 지침서 점자 쪽 번호)을 떼고, BRF 쪽마다와
  「NEW BRL PAGE」 전사자 주마다 조각으로 나눠 조각마다 따로 다시 놓습니다. 조각 첫·끝 줄 오른쪽 끝의 흉내 낸
  쪽 번호도 뗍니다(엔진은 다시 놓을 때 제 쪽 번호를 붙이므로 비교에서 뺌).
- 걷어내기는 review.unformat(설정만 읽는 독립 파서), 번역기는 걷어낸 점자를 그대로 돌려주는 사전 번역기.
  그래서 점역은 빼고 **줄 만들기·쪽 채우기·블록 서식만** 봅니다.
- 비교: 예시 줄(전사자 주 줄은 뺌)과 엔진 결과 줄(쪽 번호 자리는 뺌)을 앞뒤 빈 줄을 떼고 차례대로.
  예시는 쪽 안의 조각이라 쪽 안 자리(25줄, 1줄 쪽 번호)에 달린 서식은 같게 나오지 않을 수 있습니다(「부분」).
- 공식 BRF는 보조 증인입니다(docs/golden_basis.md). 다르다고 바로 엔진 결함이 아니고, 원본 PDF·규칙 문장으로 따집니다.

자료 폴더는 tests/workspace.py(`EN_BF_DATA_PATH`). 정답 파일·verified는 건드리지 않습니다.
"""
import difflib
import re
import sys
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from datetime import date
from pathlib import Path

from en_braille_formats import pipeline as api
from en_braille_formats.review import unformat as uf
from en_braille_formats import config
from en_braille_formats.brf import BLANK, to_brf, to_unicode
from en_braille_formats import translate as translators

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


# BRF 글 줄 오른쪽 끝 쪽 번호(앞 빈칸 3칸 이상): #BA · A#A#BA(장-쪽) · #A#BE-#BF(결합) · #,-(번호 자리 흉내)
_FRAME_TAIL = re.compile(r" {3,}[A-Z]?#[A-J#,\-]+$")
_NEW_PAGE = re.compile(r"NEW ,?BRL ,?PAGE")


def sample_segments(pages: list[list[str]], num: str, spec: dict) -> list[tuple[int, list[str], bool]]:
    """견본 하나 → 조각 목록 [(BRF 쪽, 줄 BRF 글, 각주 구역 안에서 시작하는가)].

    지침서 쪽 틀·견본 제목·부제를 떼고, 쪽마다·「NEW BRL PAGE」마다 나눔. 앞 조각이 각주 구분선 뒤에서 끝났으면
    이 조각의 첫머리는 각주인데 구분선이 앞 조각에 있어 걷어내기가 각주로 알 수 없음(조각 경계).
    """
    title = f",SAMPLE {brf_num(num)}3"
    first, last = spec["pages"]
    segs: list[tuple[int, list[str]]] = []
    seen_title = False
    for pg in range(first, last + 1):
        lines = [t.upper().rstrip() for t in pages[pg - 1][:25]]
        lo = spec.get("from_line", 1) if pg == first else 1
        hi = spec.get("to_line", 25) if pg == last else 25
        rows = list(enumerate(lines, 1))[lo - 1:hi]
        if not seen_title:                                   # 제목 줄과 이어지는 부제(빈 줄 전까지)를 뗌
            k = next((i for i, (_, t) in enumerate(rows) if title in t), None)
            if k is not None:
                seen_title = True
                k += 1
                while k < len(rows) and rows[k][1].strip():
                    k += 1
                rows = rows[k:]
        cur: list[str] = []
        for line, t in rows:
            if line == 25 and (",SAMPLE #" in t or re.fullmatch(r" *(#[A-J]+4[A-J]+ +)?#[A-J]+", t) or "@.<" in t):
                continue                                    # 지침서 점자 쪽 번호 줄(견본 표시·쪽 번호뿐)
            if _NEW_PAGE.search(t):
                if cur:
                    segs.append((pg, cur))
                cur = []
                continue
            cur.append(t)
        if cur:
            segs.append((pg, cur))
    out = []
    in_note = False                                          # 앞 조각이 각주 구분선 뒤에서 끝났는가
    for pg, rows in segs:
        starts_in_note = in_note
        for t in rows:
            if t.strip() == '"333333':
                in_note = True
            elif re.match(r"-{3,}", t):
                in_note = False
        rows = trim_brf(rows)
        body = [k for k in range(len(rows)) if rows[k].strip() and k not in _tn_rows(rows)]
        if body:                                             # 전사자 주가 아닌 첫·끝 줄의 흉내 낸 쪽 번호
            for k in (body[0], body[-1]):
                rows[k] = _FRAME_TAIL.sub("", rows[k])
        if any(r.strip() for r in rows):
            out.append((pg, rows, starts_in_note))
    return out


def _tn_rows(rows: list[str]) -> set[int]:
    """전사자 주(`@.<` … `@.>`) 줄 번호."""
    out, inside = set(), False
    for k, t in enumerate(rows):
        if inside or t.lstrip().startswith("@.<"):
            out.add(k)
            inside = "@.>" not in t
    return out


def trim_brf(rows: list[str]) -> list[str]:
    while rows and not rows[0].strip():
        rows = rows[1:]
    while rows and not rows[-1].strip():
        rows = rows[:-1]
    return rows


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
        res = api.run(data, translators.DictTranslator(entries), cfg, end_statement=False)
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


def report(label: str, anchor: str, title: str, cat: dict, where: str, rows: list[str], cfg,
           count: dict, table: list, body: list, width: int, edge: str = "") -> None:
    """구간 하나를 다시 놓고 표 한 줄과 본문 절을 더함. edge는 조각 경계 때문에 걷어내기가 모르는 것(있으면 결과에 붙임)."""
    out = relayout(rows, cfg)
    status = out["status"] if out["want"] else "전사자 주뿐"     # 견본 조각이 「다음 쪽에 있음」 같은 주뿐
    if edge and status == "다름":
        status = "다름(조각 경계)"
    key = f"{cat['scope']}·{status}"
    count[key] = count.get(key, 0) + 1
    same = f"{out.get('same', 0)}/{len(out['want'])}" if out["want"] else ""
    amb = len(out["r"].ambiguous)
    table.append(f"| [{label}](#{anchor}) | {cat['scope']} | {where} | {status} | {same} | {amb or ''} | {cat['note']} |")
    body += ["", f"## {title}", "", f"- 범위: {cat['scope']} — {cat['note']} · 공식 BRF {where}",
             "- 되찾은 블록: " + ", ".join(b.kind + (f"({b.page.get('n')})" if b.page else "") for b in out["r"].blocks)]
    if out["r"].skipped:
        body.append(f"- 건너뛴 줄: {len(out['r'].skipped)}줄(전사자 주 — 엔진이 만들지 않음)")
    for i, why in out["r"].ambiguous:
        body.append(f"- 모호: 구간 {i + 1}줄 — {why}")
    if edge:
        body.append(f"- 조각 경계: {edge}")
    for e in out["errors"]:
        body.append(f"- 엔진 오류: {e}")
    if status.startswith("다름"):
        body += ["", "```text", f"{'':>6} |{'공식 BRF'.ljust(width - 6)}|  |엔진 다시 놓기", ]
        w, g = show(out["want"], width), show(out["got"], width)
        for k in range(max(len(w), len(g))):
            a = w[k] if k < len(w) else " " * width
            b = g[k] if k < len(g) else " " * width
            mark = "  " if a == b else "≠ "
            body.append(f"{k + 1:>6} |{a}|{mark}|{b}|")
        body.append("```")


def _key(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in s.split("-"))


def main() -> None:
    cfg = config.load()
    width = cfg.cells_per_line
    cat_all = tomllib.loads((ROOT / "eval" / "relayout_catalog.toml").read_text(encoding="utf-8"))
    catalog, samples = cat_all["example"], cat_all.get("sample", {})
    base = workspace.data_dir() / FORMATS / FORMATS
    regions, chapter_pages = {}, {}
    for ch, name in CHAPTERS.items():
        chapter_pages[ch] = load_pages(base / name)
        for num, v in example_regions(chapter_pages[ch], ch).items():
            regions[num] = (name[:2], *v)
    head_row = ["| {} | 범위 | 공식 BRF | 결과 | 같은 줄 | 모호 | 메모 |", "|---|---|---|---|---|---|---|"]

    count: dict[str, int] = {}
    table = [head_row[0].format("예시"), head_row[1]]
    body = ["", "# 예시"]
    for num in sorted(set(regions) | set(catalog), key=_key):
        cat = catalog.get(num, {"scope": "?", "note": "목록에 없음 — relayout_catalog.toml에 더할 것"})
        if num not in regions:
            table.append(f"| {num} | {cat['scope']} | - | BRF 구간 없음 | | | {cat['note']} |")
            count["BRF 구간 없음"] = count.get("BRF 구간 없음", 0) + 1
            continue
        ch, page, rows = regions[num]
        where = f"{ch}장 {page}쪽"
        if cat["scope"] == "밖":
            table.append(f"| {num} | 밖 | {where} | 놓지 않음 | | | {cat['note']} |")
            count["밖"] = count.get("밖", 0) + 1
            continue
        report(num, f"example-{num}", f"Example {num}", cat, where, rows, cfg, count, table, body, width)

    scount: dict[str, int] = {}
    stable = [head_row[0].format("견본 조각"), head_row[1]]
    body += ["", "# 견본"]
    for num in sorted(samples, key=_key):
        cat = samples[num]
        ch = num.split("-")[0]
        a, b = cat["pages"]
        span = f"{int(ch):02d}장 {a}쪽" + (f"~{b}쪽" if b != a else "")
        if cat["scope"] == "밖":
            stable.append(f"| {num} | 밖 | {span} | 놓지 않음 | | | {cat['note']} |")
            scount["밖"] = scount.get("밖", 0) + 1
            continue
        segs = sample_segments(chapter_pages[ch], num, cat)
        if not segs:
            stable.append(f"| {num} | {cat['scope']} | {span} | 조각 없음 | | | {cat['note']} |")
            scount["조각 없음"] = scount.get("조각 없음", 0) + 1
            continue
        for k, (pg, rows, in_note) in enumerate(segs, 1):
            label = f"{num}·{k}"
            edge = "앞 조각의 각주 구분선 뒤에서 시작 — 첫머리 각주를 각주로 되찾지 못함" if in_note else ""
            report(label, f"sample-{num}-{k}", f"Sample {num} 조각 {k}", cat, f"{int(ch):02d}장 {pg}쪽",
                   rows, cfg, scount, stable, body, width, edge)

    total = lambda c: " · ".join(f"{k} {v}" for k, v in sorted(c.items()))
    head = [f"# 다시 놓아 보기 — BANA 공식 BRF 예시·견본 ({date.today().isoformat()} 만듦)", "",
            "공식 BRF의 점자를 `review.unformat`으로 걷어내 블록으로 되찾고, 그 점자를 그대로 돌려주는 번역기로 엔진에 다시 놓았습니다.",
            "점역은 빼고 줄 만들기·쪽 채우기·블록 서식만 봅니다. 공식 BRF는 보조 증인입니다(`docs/golden_basis.md`).",
            "`같은 줄`은 차례를 지키며 같은 줄 수 / 공식 BRF 줄 수(전사자 주 줄 뺌), `모호`는 걷어내기가 정하지 못한 곳 수.",
            "견본은 BRF 쪽마다·「NEW BRL PAGE」마다 조각으로 나눠 따로 놓았으므로, 조각 첫머리가 단락 중간이면 그 줄을 엔진이 다르게 볼 수 있습니다.", "",
            "예시 합계: " + total(count), "", "견본 조각 합계: " + total(scount), "", "## 예시", ""]
    dest = ROOT / "out" / "relayout_대조.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(head + table + ["", "## 견본", ""] + stable + body) + "\n", encoding="utf-8")
    print(f"예시 {len(regions)}개·견본 {len(samples)}개 → {dest.relative_to(ROOT)}")
    print("예시 합계: " + total(count))
    print("견본 조각 합계: " + total(scount))


if __name__ == "__main__":
    main()

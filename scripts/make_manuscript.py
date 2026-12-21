"""4단계 시험 원고 만들기: CNN 기사 txt → DOCX + 인쇄 PDF + 정답 (2차 기획서 5.4, ROADMAP 다음 할 일 1).

실행 (Windows, Word 필요):  uv run python scripts/make_manuscript.py
  1. data/sample/cnn_01_*.txt 를 읽어 원고 설계(spec)를 만든다. 기사 글은 고치지 않고, 시험에 필요한
     서식 요소(소제목·목록·문맥 전환·각주·표·머리말·꼬리말)만 더한다.
  2. scripts/make_manuscript.ps1 이 Word로 DOCX·PDF를 만들고, Word가 계산한 쪽 정보를 정답 재료로 낸다
     (문단마다 시작·끝 쪽, 쪽이 바뀌는 낱말). 엔진 코드와 무관한 정답이다.
  3. tests/data/manuscript_expect.json 에 정답(블록 목록, 쪽 경계, 기대 알림)을 쓴다.
원고 파일(DOCX·PDF)은 기사 글이라 저장소 밖 data/sample/manuscript/ 에 둔다(동화책 CSV와 같은 방식).
정답 파일에는 쪽 경계 자리를 찾는 짧은 머리 글(낱말 4개)만 둔다.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import workspace  # noqa: E402  작업 공간 자료 경로(EN_BF_DATA_PATH, 없으면 ../data)
SAMPLE = workspace.data_dir() / "sample"
OUT = SAMPLE / "manuscript"
EXPECT = ROOT / "tests" / "data" / "manuscript_expect.json"
NAME = "serbia_test_manuscript"


def article_paragraphs() -> list[str]:
    src = next(SAMPLE.glob("cnn_01_*.txt"))
    return [ln.strip() for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]


def spec(paras: list[str]) -> list[dict]:
    """원고 설계. kind: title | heading | para(indent) | list | break | table. note: 각주를 붙일 낱말."""
    p = {i + 1: t for i, t in enumerate(paras)}          # 기사 문단 번호(1부터)
    out: list[dict] = [{"kind": "title", "text": p[1]}]
    for i in range(2, 8):
        out.append({"kind": "para", "indent": i != 5, "text": p[i]})    # 5번 인용문은 들여쓰지 않은 문단
    out.append({"kind": "list", "items": ["At least 14 people killed",
                                          "More than 1,700 people injured",
                                          "Three days of national mourning"]})
    out.append({"kind": "heading", "text": p[8]})
    for i in range(9, 16):
        d = {"kind": "para", "indent": True, "text": p[i]}
        if i == 9:
            d["note"] = {"after": "Barič,", "mark": "*",
                         "paras": ["Barič is a suburban settlement in the municipality of Obrenovac."]}
        out.append(d)
    out.append({"kind": "heading", "text": "Casualties"})
    for i in range(16, 29):
        d = {"kind": "para", "indent": True, "text": p[i]}
        if i == 16:
            d["note"] = {"after": "RTS", "mark": "†",
                         "paras": ["RTS is Radio Television of Serbia, the public broadcaster.",
                                   "Its figures were updated several times over the weekend."]}
        out.append(d)
        if i == 21:
            out.append({"kind": "table", "rows": [["Reported toll", "Number"], ["Killed", "14"],
                                                  ["Sought medical help", "1,772"],
                                                  ["Children treated", "About 90"]]})
    out.append({"kind": "heading", "text": "Warnings for residents"})
    out += [{"kind": "para", "indent": True, "text": p[i]} for i in range(29, 36)]
    out.append({"kind": "heading", "text": "The investigation"})
    out += [{"kind": "para", "indent": True, "text": p[i]} for i in range(36, 41)]
    out.append({"kind": "break", "text": "* * *"})
    out += [{"kind": "para", "indent": True, "text": p[i]} for i in range(41, 46)]
    return out


def ir_kind(d: dict) -> list[dict]:
    """설계 한 칸 → 기대 IR 블록 (쪽 노드 제외)."""
    k = d["kind"]
    if k == "title":
        return [{"type": "heading", "level": 1}]
    if k == "heading":
        return [{"type": "heading", "level": 2}]
    if k == "para":
        out = [{"type": "para", "style": "indented" if d["indent"] else "blocked"}]
        if "note" in d:
            out.append({"type": "footnote", "mark": d["note"]["mark"], "paras": len(d["note"]["paras"])})
        return out
    if k == "list":
        return [{"type": "list", "items": len(d["items"])}]
    if k == "break":
        return [{"type": "break", "kind": "context", "symbol": d["text"]}]
    if k == "table":
        return [{"type": "table"}]
    raise ValueError(k)


def head(text: str, n: int = 4) -> str:
    return " ".join(text.split()[:n])


def main() -> None:
    OUT.mkdir(exist_ok=True)
    sp = spec(article_paragraphs())
    spec_path = OUT / f"{NAME}.spec.json"
    spec_path.write_text(json.dumps(sp, ensure_ascii=False, indent=1), encoding="utf-8")
    ps1 = ROOT / "scripts" / "make_manuscript.ps1"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
                        "-Spec", str(spec_path), "-OutDir", str(OUT), "-Name", NAME],
                       capture_output=True, text=True, encoding="cp949", errors="replace")
    if r.returncode != 0:
        sys.exit(f"Word 단계 실패:\n{r.stdout}\n{r.stderr}")
    oracle = json.loads((OUT / f"{NAME}.oracle.json").read_text(encoding="utf-8-sig"))

    # 블록 목록과 쪽 경계 정답 — Word가 잰 쪽 정보로
    blocks, pages = [], [{"n": "1", "at": 0, "split": None}]
    cur = 1
    assert len(oracle["blocks"]) == len(sp), "Word 블록 수가 설계와 다름"
    for d, o in zip(sp, oracle["blocks"]):
        first, last = o["first"], o["last"]
        if first > cur:                                     # 블록 앞에서 쪽이 바뀜
            for n in range(cur + 1, first + 1):
                pages.append({"n": str(n), "at": len(blocks), "split": None, "head": head(o["text"])})
            cur = first
        start = len(blocks)
        blocks += ir_kind(d)
        if last > cur:                                      # 블록 안에서 쪽이 바뀜 (문단 중간 쪽 바뀜)
            words = d["text"].split()
            for w in o["splits"]:
                rest = w["rest"].split()
                k = len(words) - len(rest)                  # 새 쪽 첫 낱말의 번호 (0부터)
                assert words[k:] == [x for x in rest if x not in ("*", "†")], (words[k:], rest)
                pages.append({"n": str(w["page"]), "at": start, "split": {
                    "word": k, "before": " ".join(words[max(0, k - 3):k]), "head": head(" ".join(words[k:])),
                    "join": "space"}})
            cur = last
    expect = {
        "source": "data/sample/cnn_01_*.txt (CNN, 2026-12-12) — 원고 파일은 저장소 밖 data/sample/manuscript/",
        "made_by": "scripts/make_manuscript.py + Word (정답은 Word가 잰 쪽 정보)",
        "docx": f"{NAME}.docx", "pdf": f"{NAME}.pdf",
        "word_pages": oracle["pages"],
        "meta": {"title": sp[0]["text"]},
        "blocks": blocks,
        "pages": pages,
        "footnote_pages": oracle["notes"],
        "alerts": {"findings": ["FOOTNOTE_PLACED"], "asks": ["TABLE_SKIPPED"]},
        "dropped": {"header": oracle["header"], "footer": "PAGE"},
    }
    EXPECT.write_text(json.dumps(expect, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"원고 {oracle['pages']}쪽, 블록 {len(blocks)}개, 쪽 경계 {len(pages) - 1}곳 "
          f"(문단 중간 {sum(1 for p in pages if p['split'])}곳) → {EXPECT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

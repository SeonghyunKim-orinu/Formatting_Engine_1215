"""[층 6] 전체 파이프라인 — 원고 읽기 → 점역 → 블록 목록 → 쪽 채우기 ⇄ 줄 만들기 → 쪽 틀 → 검사.

진입점은 ko 와 같다. parse_file(원본 바이트 → IR)과 format_ir(IR → BRF, 파일 쓰지 않음)는 라이브러리 공개 계약이고
(dict 를 주고받는다), read(파일 경로 → IR)와 run(IR → Result)은 시험·평가·도구가 쓰는 개발용 입구다(바뀔 수 있다).
run: ① 점역 ② 블록 목록 ③ 쪽 채우기 ⇄ ④ 줄 만들기 ⑤ 쪽 틀 ⑥ 검사 (README 처리 흐름).
번역기는 인자로 받습니다. 어느 번역기인지 확인하는 분기를 두지 않습니다.
"""
from __future__ import annotations

import copy
import os
import tempfile
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from braille_formats_extract.common import ParseError
from braille_formats_extract.parsing import file_kind

from . import __version__
from . import lint, preserve
from .review import trace as tracing
from .alerts import Alert, Alerts
from .brf import to_brf
from .config import Config, load
from .layout import blocks, frame, lines, paginator
from . import ir
from . import document
from .structure import pdfpages
from .translate import TranslationMissing, Translator, TranslatorError, as_translator, default_gateway, guarded, normalize
from .layout.braille_text import translate_blocks


@dataclass
class Result:
    """run의 결과: BRF 글, 쪽별 유니코드 줄, 알림(findings·asks), 엔진 오류, lint 위반·점자 보존 문제, 번역기 버전."""
    brf: str
    pages: list[list[str]]
    findings: list[Alert]
    asks: list[Alert]
    engine_errors: list[str]
    version: str
    lint: list[str] = field(default_factory=list)
    preserve_problems: list[str] = field(default_factory=list)
    translator_version: Any = None
    trace: tracing.Trace | None = None     # format_ir(trace=True)일 때만: 결과 칸 → 블록 점자 → 원문 낱말 (12-18 대시보드)
    # ueb-api 점역자 주 알림(자리 붙임)과 기호 목록 — 설정 transcriber_notes.mode가 off거나 번역기가 알려 주지 않으면 빈 목록 (12-29)
    transcriber_notes: list[dict] = field(default_factory=list)
    special_symbols: list[dict] = field(default_factory=list)

    @property
    def preserve_ok(self) -> bool:
        """점자 보존 검사를 통과했는가 (preserve_problems가 비었는가)."""
        return not self.preserve_problems


def to_brf_text(pages: list[list[str]]) -> str:
    """유니코드 쪽 목록 → BRF(NABASCII 대문자, 줄 끝 CRLF, 쪽 끝 FF) (2차 기획서 2.3)."""
    out = []
    for page in pages:
        out.append("".join(to_brf(line) + "\r\n" for line in page) + "\f")
    return "".join(out)


def run(data: dict | ir.Document, translator: Translator, cfg: Config | None = None, *,
        overrides: dict | None = None, sentence_mapping: bool = False,
        divide: Callable | None = None, end_statement: bool = True,
        hyphenation: dict[str, list[str]] | None = None, trace: bool = False,
        raise_translator_errors: bool = False) -> Result:
    """IR을 점자 쪽과 BRF로 만든다 (개발용 — 공개 계약은 format_ir).

    raise_translator_errors: 참이면 번역기 장애(TranslatorError)를 engine_errors 로 바꾸지 않고 올린다 — format_ir 가
    ko 실패 규약(장애는 예외, 조각 실패는 데이터)을 따르려고 쓴다. 사전에 없는 글(TranslationMissing)은 그대로 engine_errors.

    hyphenation: 긴 낱말을 나눌 자리 후보(원문 낱말 → 음절 목록). C-7 하이픈 사전이 정해지기 전 임시.
    trace: 참이면 Result.trace에 추적 기록(review.trace)을 담는다. 결과 쪽·BRF·알림은 바뀌지 않는다(읽기 전용, 12-18).
    """
    cfg = cfg or load(overrides=overrides)
    # 번역기는 블록 점역·버전 확인·긴 낱말 나누기(만들 때와 쪽 채우기 중)에서 불린다. 감싸 두면 어디서 실패하든
    # TranslationMissing·TranslatorError 둘 중 하나로만 나오므로 아래 두 경계에서 모두 engine_errors가 된다.
    translator = guarded(translator)
    doc = data if isinstance(data, ir.Document) else ir.validate(data)
    if not any(not isinstance(n, ir.Page) for n in doc.body):
        return Result("", [], [], [], ["본문이 비어 있습니다: IR body에 원본 쪽 말고 내용이 없음"], __version__)
    alerts = Alerts()
    if isinstance(data, dict):                  # parse_file이 담은 원고 읽기 알림 (쪽 경계 등)
        for a in data.get("alerts", []):
            alerts.add(a["code"], a.get("where", ""), tuple(a.get("rules", ())), a.get("message", ""))
    tver = None
    mode = cfg.tnotes.mode
    # 점역자 주 (12-29): report면 ueb가 본문 주석을 넣고 알림만 받음, engine이면 ueb 본문 주석을 끄고 이 엔진이 넣음.
    # 번역기가 이 선택을 모르면(False) 요청은 예전 그대로이고, engine이어도 주석을 넣지 않는다(중복을 막음)
    asked = mode != "off" and translator.request_notes(inline=mode != "engine")
    try:
        return _run(doc, data, translator, cfg, alerts, mode, asked, sentence_mapping, divide, end_statement,
                    hyphenation, trace, raise_translator_errors)
    finally:
        if asked:
            translator.request_notes(inline=None)        # 번역기 객체를 받은 그대로 돌려놓는다


def _run(doc, data, translator, cfg: Config, alerts: Alerts, mode: str, asked: bool, sentence_mapping: bool,
         divide, end_statement: bool, hyphenation, trace: bool, raise_translator_errors: bool) -> Result:
    """run의 본체 (① 점역 ~ ⑥ 검사)."""
    tver = None
    try:
        tver = translator.version()
        tr = translate_blocks(doc, translator, sentence_mapping=sentence_mapping, math_mode=cfg.math_mode)
    except (TranslationMissing, TranslatorError) as e:
        if raise_translator_errors and isinstance(e, TranslatorError):
            raise
        return Result("", [], alerts.findings(), alerts.asks(), [str(e)], __version__, translator_version=tver)
    alerts.extend(tr.alerts)
    note_tr = lambda texts: [normalize(r) for r in translator.translate(list(texts))]   # noqa: E731
    found = tr.notes if asked and tr.notes is not None else []
    symbols, inline = blocks.plan_notes(found, doc.meta.technical)
    try:
        notes_inline = ({i: [blocks.note_text(n, cfg, note_tr) for n in ns] for i, ns in inline.items()}
                        if mode == "engine" and asked else None)
        items = paginator.build_blocks(doc, tr, cfg, alerts, note_tr=note_tr, notes_inline=notes_inline)
        if not any(isinstance(it, paginator.Block) for it in items):     # 그림·표만 있어 놓을 글이 없음
            return Result("", [], alerts.findings(), alerts.asks(),
                          ["본문이 비어 있습니다: 건너뛴 그림·표 말고 놓을 글이 없음"], __version__,
                          translator_version=tver)
        if divide is None:                          # 긴 낱말은 원문을 나눠 다시 점역 (12-17 L1)
            # 원고 소프트 하이픈 자리(인쇄본의 음절 나눔, §1.10.1·R01-090, 12-17 N6)가 사전 후보보다 앞선다
            divide = lines.make_divider(translator, {**(hyphenation or {}), **tr.syllables}, sources=tr.sources)
        rh = (tr.running_head or tr.title) if cfg.running_head else None   # R01-070, RB-004 기본 끔
        res = paginator.fill(items, cfg, title=tr.title, running_head=rh, alerts=alerts, divide=divide,
                             end_statement_braille=paginator.end_statement(cfg) if end_statement else None)
        pages = [frame.apply(p, cfg, rh, alerts) for p in res.pages]
        problems = preserve.check(res.blocks, pages, res.placements)
        violations = lint.check(pages, cfg, [p.print_label for p in res.pages])
        kinds = [b.kind for b in res.blocks if isinstance(b, paginator.Block) and b.kind != "footnote"]
        violations += lint.check_headings(kinds, [p.tags for p in res.pages])
        violations += lint.check_boxes([p.tags for p in res.pages])
        violations += lint.check_line_ends(res.placements)
        traced = tracing.build(doc, res.blocks, pages, [p.tags for p in res.pages], res.placements,
                               [p.print_label for p in res.pages]) if trace else None
    except (TranslationMissing, TranslatorError, ValueError) as e:
        if raise_translator_errors and isinstance(e, TranslatorError):
            raise
        # 쪽 채우기 중 긴 낱말 나누기의 번역기 실패, 엔진 안에서 배치할 수 없음 → 결과 대신 engine_errors (2차 2.3)
        return Result("", [], alerts.findings(), alerts.asks(), [f"{type(e).__name__}: {e}"], __version__,
                      translator_version=tver)
    return Result(
        brf=to_brf_text(pages), pages=pages, findings=alerts.findings(), asks=alerts.asks(),
        engine_errors=[], version=__version__, lint=violations, preserve_problems=problems,
        translator_version=tver, trace=traced, transcriber_notes=found, special_symbols=symbols,
    )


def read(path: str | Path, pdf: str | Path | None = None, *, html_entities: bool = False) -> dict:
    """원고(DOCX) 파일 + 인쇄 PDF 파일 → IR (할 일 4-1·4-2, 개발용 — 공개 계약은 parse_file).

    구조는 원고에서(document), 원본 쪽 경계는 인쇄 PDF에서(pdfpages, 2차 기획서 4.7). PDF가 없으면 Word가
    마지막 저장 때 남긴 쪽 흔적을 문단 단위로 쓰고(문단 중간 쪽 바뀜은 못 찾음), 그렇게 정했다는 것을
    PAGE_COUNT_MISMATCH 하나로 묻는다(흔적 없음·Word 기록 쪽 수와 다름은 그 까닭을 적어, 12-28 W39).
    쪽 경계 알림은 IR의 "alerts"에 담겨 run·format_ir 결과(findings·asks)로 이어진다.
    html_entities: 글의 HTML 엔티티(`&amp;` 등)를 푼다 — DOCX 기본은 끔(12-17 I2). IR을 직접 만들면 ir.clean_text로.
    """
    data, info = document.read_document(path, use_doc_pages=pdf is None, html_entities=html_entities)
    if pdf is not None:
        data, found = pdfpages.place_pages(data, pdfpages.read_pdf_pages(pdf), expected=info.pages)
        data["alerts"] = data.get("alerts", []) + [{"code": c, "where": w, "rules": list(r), "message": m}
                                                   for c, w, r, m in found]   # 원고 읽기 알림(MATH_UNREAD 등) 뒤에
    elif (a := document.doc_page_alert(data, info)) is not None:      # PDF 없이 DOCX만 (12-28 W39)
        data["alerts"] = data.get("alerts", []) + [a]
    return data


# ---- 공개 계약 (ko 와 같은 모양) ------------------------------------------------------------------

PARSE_FORMATS = ("docx",)
MAX_UNZIPPED = 500 * 1024 * 1024   # docx 압축을 푼 크기 상한 (압축 폭탄) — ko 와 같은 값


class UnsupportedFormat(ParseError):
    """parse_file 이 받지 않는 형식 (PARSE_FORMATS 밖)."""


def _save(d: str, blob: bytes, name: str) -> str:
    path = os.path.join(d, name)
    with open(path, "wb") as f:
        f.write(blob)
    return path


def parse_file(blob: bytes, name: str, max_unzipped: int = MAX_UNZIPPED, *, pdf: bytes | None = None,
               html_entities: bool = False) -> dict:
    """원본 바이트 → {"ir", "warnings"}. 형식은 확장자, 내용이 다르면 내용대로 (ko 와 같은 계약).

    PARSE_FORMATS 밖이면 UnsupportedFormat, 깨진 파일·압축 푼 크기 초과는 ParseError. 그림 바이트는 싣지 않는다.
    영어만 더 받는 것: pdf — 같은 원고의 인쇄 PDF 바이트. 주면 원본 쪽 경계를 PDF 에서 찾는다(read 와 같음).
    원고 읽기 알림(쪽 경계 등)은 IR 의 "alerts" 에 담겨 format_ir 의 findings·asks 로 이어진다."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    ext = ext if ext.isalnum() else ""   # 임시 파일 이름에 쓰므로 경로 문자를 막는다
    with tempfile.TemporaryDirectory() as d:
        path = _save(d, blob, f"src.{ext}")
        try:
            kind, mismatch = file_kind(path)
        except Exception as e:   # 앞부분만 맞고 깨진 zip — 파일 문제
            raise ParseError(f"파일 형식을 읽지 못함: {type(e).__name__}: {e}") from e
        if kind not in PARSE_FORMATS:
            raise UnsupportedFormat(f"지원하지 않는 형식: {kind or '확장자 없음'} (지원: {', '.join(PARSE_FORMATS)})")
        try:
            with zipfile.ZipFile(path) as z:
                size = sum(i.file_size for i in z.infolist())
        except (zipfile.BadZipFile, OSError, EOFError, ValueError) as e:   # 깨진 파일
            raise ParseError(f"파일을 읽지 못함: {type(e).__name__}: {e}") from e
        if size > max_unzipped:
            raise ParseError(f"압축을 푼 크기가 {max_unzipped} 바이트를 넘습니다")
        src = path if ext == kind else _save(d, blob, f"src.{kind}")   # 내용대로 읽는다 (read 는 확장자를 본다)
        pdf_path = _save(d, pdf, "print.pdf") if pdf is not None else None
        try:
            doc = read(src, pdf_path, html_entities=html_entities)
        except ParseError:
            raise
        except Exception as e:   # 확장자는 맞지만 내용이 깨진 원고·PDF
            raise ParseError(f"원고를 읽지 못함: {type(e).__name__}: {e}") from e
    return {"ir": doc, "warnings": [mismatch] if mismatch else []}


def _alert(a: Alert) -> dict:
    d = asdict(a)
    d["rules"] = list(d["rules"])
    return d


def format_ir(doc: dict, translator=None, overrides: dict | None = None) -> dict:
    """IR dict → BRF·쪽·판단 질문·확인할 곳. 파일을 쓰지 않는다. doc 는 바꾸지 않는다 (ko 와 같은 계약).

    translator: translate(texts) 를 가진 번역기, 또는 callable(text) → 점자 글(또는 {"braille_text"} dict).
    주지 않으면 default_gateway() — .env 의 ueb-api.
    overrides: 설정(data/standard.toml) 덮어쓰기. ko 의 kind·line_break·reader·profile·volumes 에 해당하는 선택은 영어에 아직 없다.
    반환 dict: ir · pages · brf · asks · findings · engine_errors · version (ko 와 같은 열쇠) +
    영어 검사 결과 lint · preserve_problems · translator_version.
    실패 규약 (ko 와 같음): IR 형식이 틀리면 위치가 붙은 ValueError(ir.IRError), 번역기 장애는 TranslatorError 로 멈춘다.
    사전에 없는 글·놓을 수 없는 블록처럼 결과를 만들지 못한 이유는 engine_errors 에 담고 brf 는 빈 글이다."""
    doc = copy.deepcopy(doc)     # 제자리 수정이 호출자 dict 에 닿지 않게
    tr = as_translator(translator if translator is not None else default_gateway())
    res = run(doc, tr, overrides=overrides, raise_translator_errors=True)
    return {"ir": doc, "pages": [list(p) for p in res.pages], "brf": res.brf,
            "asks": [_alert(a) for a in res.asks], "findings": [_alert(a) for a in res.findings],
            "engine_errors": list(res.engine_errors), "version": res.version,
            "lint": list(res.lint), "preserve_problems": list(res.preserve_problems),
            "translator_version": res.translator_version,
            "transcriber_notes": list(res.transcriber_notes), "special_symbols": list(res.special_symbols)}


# ---- 파일 하나 → 산출물 (ko 의 process·main 과 같은 자리) -------------------------------------------

def slug(path: str) -> str:
    """산출물 파일 이름 바탕 — 확장자 뺀 파일 이름에서 글자·숫자만 (ko slug 와 같은 규칙)."""
    import re
    from braille_formats_extract.parsing import file_title
    return re.sub(r"[^0-9A-Za-z가-힣]+", "_", file_title(path)).strip("_")[:40]


def process(path: str, out_dir: str = ".", translator=None, pdf: str | None = None,
            overrides: dict | None = None) -> dict:
    """원고 파일 하나(+ 인쇄 PDF) → `<slug>.brf` + `<slug>.report.json`. 반환: 요약 dict (ko process 와 같은 자리).

    translator: format_ir 와 같음(없으면 default_gateway()). 번역기 장애는 TranslatorError 로 멈춘다.
    report.json: format_ir 결과에서 BRF·쪽을 뺀 것(asks·findings·engine_errors·lint·preserve_problems·version …)과 warnings."""
    import json
    import time
    t0 = time.time()
    with open(path, "rb") as f:
        blob = f.read()
    pdf_blob = Path(pdf).read_bytes() if pdf else None
    parsed = parse_file(blob, os.path.basename(path), pdf=pdf_blob)
    out = format_ir(parsed["ir"], translator, overrides=overrides)
    name = slug(path)
    os.makedirs(out_dir, exist_ok=True)
    brf_path = os.path.join(out_dir, f"{name}.brf")
    if out["brf"]:
        Path(brf_path).write_bytes(out["brf"].encode("ascii"))
    report = {k: v for k, v in out.items() if k not in ("brf", "pages", "ir")}
    report["warnings"] = parsed["warnings"]
    Path(out_dir, f"{name}.report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"slug": name, "pages": len(out["pages"]), "asks": out["asks"], "findings": out["findings"],
            "engine_errors": out["engine_errors"], "lint": out["lint"], "preserve_problems": out["preserve_problems"],
            "warnings": parsed["warnings"], "brf": brf_path if out["brf"] else None, "sec": time.time() - t0}


def main(argv=None) -> int:
    """파일 하나를 BRF 로 — ko 의 `python -m ko_braille_formats.pipeline` 과 같은 자리.

        python -m en_braille_formats.pipeline 원고.docx [출력폴더=reports] [--pdf 인쇄.pdf] [--local]

    --pdf: 같은 원고의 인쇄 PDF (원본 쪽 경계). 없으면 Word 가 남긴 쪽 흔적.
    --local: 번역기를 ueb-api 대신 이 컴퓨터의 ueb 엔진(LocalUebTranslator, .env UEB_BRAILLE_PATH)으로.
    """
    import argparse
    import sys
    ap = argparse.ArgumentParser(prog="python -m en_braille_formats.pipeline", usage=main.__doc__.strip())
    ap.add_argument("path")
    ap.add_argument("out", nargs="?", default="reports")   # ko 와 같은 출력 폴더 (.gitignore reports/)
    ap.add_argument("--pdf")
    ap.add_argument("--local", action="store_true")
    try:
        a = ap.parse_intermixed_args(argv)
    except SystemExit as e:   # 인자 오류(2)·도움말(0) — argparse 가 이미 찍었다
        return e.code
    try:
        tr = None
        if a.local:
            from .translate import LocalUebTranslator, load_env
            load_env()
            tr = LocalUebTranslator()
        r = process(a.path, a.out, translator=tr, pdf=a.pdf)
    except (ParseError, ValueError, FileNotFoundError, TranslatorError) as e:   # 형식·없는 파일·IR·번역기 장애 — 한 줄로
        print(f"오류: {e}", file=sys.stderr)
        return 2
    print(f"  쪽 {r['pages']} · 질문 {len(r['asks'])} · 확인할 곳 {len(r['findings'])} · lint {len(r['lint'])}"
          f" · 보존 문제 {len(r['preserve_problems'])} · {r['sec']:.1f}초")
    for e in r["engine_errors"]:
        print(f"  엔진 오류: {e}")
    for w in r["warnings"]:
        print(f"  안내: {w}")
    print(f"\n→ {r['brf'] or '(BRF 없음 — 엔진 오류)'}  ·  {os.path.join(a.out, r['slug'] + '.report.json')}")
    return 1 if r["engine_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

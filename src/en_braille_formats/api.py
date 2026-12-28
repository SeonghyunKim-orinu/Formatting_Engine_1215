"""[층 5] 공개 API — parse_file(문서 → IR), format_ir(IR → BRF·pages·findings·asks·engine_errors).

format_ir: ① 점역 ② 블록 목록 ③ 쪽 채우기 ⇄ ④ 줄 만들기 ⑤ 쪽 틀 ⑥ 검사 (README 처리 흐름).
번역기는 인자로 받습니다. 어느 번역기인지 확인하는 분기를 두지 않습니다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .check import lint, preserve, trace as tracing
from .common.alerts import Alert, Alerts
from .common.brf import to_brf
from .common.config import Config, load
from .layout import frame, lines, paginator
from .model import ir
from .reader import document, pdfpages
from .translate.translators import TranslationMissing, Translator, TranslatorError, guarded, normalize
from .translate.ueb import translate_blocks


@dataclass
class Result:
    """format_ir의 결과: BRF 글, 쪽별 유니코드 줄, 알림(findings·asks), 엔진 오류, lint 위반·점자 보존 문제, 번역기 버전."""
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


def format_ir(data: dict | ir.Document, translator: Translator, cfg: Config | None = None, *,
              overrides: dict | None = None, sentence_mapping: bool = False,
              divide: Callable | None = None, end_statement: bool = True,
              hyphenation: dict[str, list[str]] | None = None, trace: bool = False) -> Result:
    """IR을 점자 쪽과 BRF로 만든다.

    hyphenation: 긴 낱말을 나눌 자리 후보(원문 낱말 → 음절 목록). C-7 하이픈 사전이 정해지기 전 임시.
    trace: 참이면 Result.trace에 추적 기록(check.trace)을 담는다. 결과 쪽·BRF·알림은 바뀌지 않는다(읽기 전용, 12-18).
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
    try:
        tver = translator.version()
        tr = translate_blocks(doc, translator, sentence_mapping=sentence_mapping, math_mode=cfg.math_mode)
    except (TranslationMissing, TranslatorError) as e:
        return Result("", [], alerts.findings(), alerts.asks(), [str(e)], __version__, translator_version=tver)
    alerts.extend(tr.alerts)
    try:
        items = paginator.build_blocks(doc, tr, cfg, alerts, note_tr=lambda texts: [normalize(r) for r in translator.translate(list(texts))])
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
        violations += lint.check_line_ends(res.placements)
        traced = tracing.build(doc, res.blocks, pages, [p.tags for p in res.pages], res.placements,
                               [p.print_label for p in res.pages]) if trace else None
    except (TranslationMissing, TranslatorError, ValueError) as e:
        # 쪽 채우기 중 긴 낱말 나누기의 번역기 실패, 엔진 안에서 배치할 수 없음 → 결과 대신 engine_errors (2차 2.3)
        return Result("", [], alerts.findings(), alerts.asks(), [f"{type(e).__name__}: {e}"], __version__,
                      translator_version=tver)
    return Result(
        brf=to_brf_text(pages), pages=pages, findings=alerts.findings(), asks=alerts.asks(),
        engine_errors=[], version=__version__, lint=violations, preserve_problems=problems,
        translator_version=tver, trace=traced,
    )


def parse_file(path: str | Path, pdf: str | Path | None = None, *, html_entities: bool = False) -> dict:
    """원고(DOCX) + 인쇄 PDF → IR (할 일 4-1·4-2).

    구조는 원고에서(document), 원본 쪽 경계는 인쇄 PDF에서(pdfpages, 2차 기획서 4.7). PDF가 없으면 Word가
    마지막 저장 때 남긴 쪽 흔적을 문단 단위로 쓰고(문단 중간 쪽 바뀜은 못 찾음), 그렇게 정했다는 것을
    PAGE_COUNT_MISMATCH 하나로 묻는다(흔적 없음·Word 기록 쪽 수와 다름은 그 까닭을 적어, 12-28 W39).
    쪽 경계 알림은 IR의 "alerts"에 담겨 format_ir 결과로 이어진다.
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

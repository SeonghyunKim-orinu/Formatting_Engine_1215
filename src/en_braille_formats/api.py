"""[층 5] 공개 API — parse_file(문서 → IR), format_ir(IR → BRF·pages·findings·asks·engine_errors).

format_ir: ① 점역 ② 블록 목록 ③ 쪽 채우기 ⇄ ④ 줄 만들기 ⑤ 쪽 틀 ⑥ 검사 (README 처리 흐름).
번역기는 인자로 받습니다. 어느 번역기인지 확인하는 분기를 두지 않습니다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import __version__, frame, ir, lines, lint, paginator, preserve
from .alerts import Alert, Alerts
from .brf import to_brf
from .config import Config, load
from .ueb import TranslationMissing, Translator, TranslatorError, translate_blocks


@dataclass
class Result:
    brf: str
    pages: list[list[str]]
    findings: list[Alert]
    asks: list[Alert]
    engine_errors: list[str]
    version: str
    lint: list[str] = field(default_factory=list)
    preserve_problems: list[str] = field(default_factory=list)
    translator_version: Any = None

    @property
    def preserve_ok(self) -> bool:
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
              hyphenation: dict[str, list[str]] | None = None) -> Result:
    """IR을 점자 쪽과 BRF로 만든다.

    hyphenation: 긴 낱말을 나눌 자리 후보(원문 낱말 → 음절 목록). C-7 하이픈 사전이 정해지기 전 임시.
    """
    cfg = cfg or load(overrides=overrides)
    doc = data if isinstance(data, ir.Document) else ir.validate(data)
    if not any(not isinstance(n, ir.Page) for n in doc.body):
        return Result("", [], [], [], ["본문이 비어 있습니다: IR body에 원본 쪽 말고 내용이 없음"], __version__)
    alerts = Alerts()
    tver = translator.version() if hasattr(translator, "version") else None
    try:
        tr = translate_blocks(doc, translator, sentence_mapping=sentence_mapping)
    except (TranslationMissing, TranslatorError) as e:
        return Result("", [], [], [], [str(e)], __version__, translator_version=tver)
    alerts.extend(tr.alerts)
    try:
        items = paginator.build_blocks(doc, tr, cfg, alerts)
        if not any(isinstance(it, paginator.Block) for it in items):     # 그림·표만 있어 놓을 글이 없음
            return Result("", [], alerts.findings(), alerts.asks(),
                          ["본문이 비어 있습니다: 건너뛴 그림·표 말고 놓을 글이 없음"], __version__,
                          translator_version=tver)
        if divide is None and hyphenation:
            divide = lines.make_divider(translator, hyphenation)
        rh = (tr.running_head or tr.title) if cfg.running_head else None   # R01-070, RB-004 기본 끔
        res = paginator.fill(items, cfg, title=tr.title, running_head=rh, alerts=alerts, divide=divide,
                             end_statement_braille=paginator.end_statement(cfg) if end_statement else None)
        pages = [frame.apply(p, cfg, rh, alerts) for p in res.pages]
        problems = preserve.check(res.blocks, pages, res.placements)
        violations = lint.check(pages, cfg, [p.print_label for p in res.pages])
        kinds = [b.kind for b in res.blocks if isinstance(b, paginator.Block) and b.kind != "footnote"]
        violations += lint.check_headings(kinds, [p.tags for p in res.pages])
    except ValueError as e:                  # 엔진 안에서 배치할 수 없음 → 결과 대신 engine_errors (2차 2.3)
        return Result("", [], alerts.findings(), alerts.asks(), [f"{type(e).__name__}: {e}"], __version__,
                      translator_version=tver)
    return Result(
        brf=to_brf_text(pages), pages=pages, findings=alerts.findings(), asks=alerts.asks(),
        engine_errors=[], version=__version__, lint=violations, preserve_problems=problems,
        translator_version=tver,
    )


def parse_file(path: str | Path, pdf: str | Path | None = None) -> dict:
    """원고(DOCX·HWPX) + 인쇄 PDF → IR. extract 태그 확인(0-4) 전에는 쓸 수 없다."""
    raise NotImplementedError("parse_file은 extract 패키지(할 일 0-4, 4-1) 설치 뒤에 만듭니다")

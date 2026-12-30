"""설정 읽기 — 지면, 블록 서식 표, 빈 줄 우선순위 (층 0, 할 일 1-1).

규칙 값은 config/standard.toml에서만 읽습니다(2차 기획서 2.4, 피드백 B-12).
"""
from __future__ import annotations

import copy
import dataclasses
import difflib
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10 (ko 와 같은 최소 버전) — tomli 로 대신
    import tomli as tomllib
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Iterable
from typing import Any

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "standard.toml"   # 패키지 데이터 (pyproject package-data)


MATH_MODES = ("nemeth", "ueb_technical")     # translate.math_mode 값 (12-17 M2)


class ConfigError(ValueError):
    """설정 파일이 잘못되었거나 없는 키를 찾을 때."""


@dataclass(frozen=True)
class BlockFormat:
    """블록 하나의 서식: 시작 칸-이월 칸, 정렬, 앞뒤 빈 줄 (2차 기획서 4.3)."""

    kind: str
    first: int = 1
    runover: int = 1
    align: str = "left"
    blank_before: bool = False
    blank_after: bool = False
    next_para_first: int | None = None
    next_para_runover: int | None = None
    line: str | None = None       # 줄 전체에 긋는 BRF 글자 한 칸 — 상자선 (R07-003·015, 12-29)


@dataclass(frozen=True)
class TableFormat:
    """표 서식 값 (11장, 12-24 사용자 결정 — 1단계는 병합 없는 단순 표만). 키마다 규칙 번호는 standard.toml."""
    column_gap: int = 2
    entry_runover: int = 2
    max_lines: int = 2
    note_first: int = 7
    note_runover: int = 5
    listed_note: str = ""
    listed_blank_note: str = ""
    column_blank_note: str = ""


TNOTE_MODES = ("off", "report", "engine")    # transcriber_notes.mode 값 (12-29)


@dataclass(frozen=True)
class NoteFormat:
    """점역자 주 알림 다루기 (ueb-api transcriber_notes, 12-29). mode: off = 요청하지 않음(지금까지와 같음),
    report = 받아서 결과에 담기만(본문 주석은 ueb가 넣음), engine = ueb 본문 주석을 끄고 서식 엔진이 넣음."""
    mode: str = "off"
    sentence: str = "is used for {what}."              # 주석 문장: 언급 표시 ⠨⠿ + 점자 + 이 문장 (UEB 3.13.1)
    what: tuple[tuple[str, str], ...] = ()             # print 값 → 낱말

    def words(self, print_value: str) -> str:
        """print 값을 주석에 쓸 낱말로. 표에 없으면 U+XXXX는 유니코드 이름, 그 밖은 밑줄을 빈칸으로."""
        table = dict(self.what)
        if print_value in table:
            return table[print_value]
        if print_value.upper().startswith("U+"):
            import unicodedata
            try:
                return "the print symbol " + unicodedata.name(chr(int(print_value[2:], 16))).lower()
            except (ValueError, OverflowError):
                pass
        return print_value.replace("_", " ")


@dataclass(frozen=True)
class Config:
    """엔진 설정 한 벌. load()로 만듭니다."""

    cells_per_line: int
    lines_per_page: int
    running_head: bool
    hyphen_break: bool
    min_blank_before_number: int
    end_statement: str
    volume_number: int
    heading_levels: tuple[str, ...]
    blocks: dict[str, BlockFormat]
    no_blank_pairs: frozenset[tuple[str, str]]
    math_mode: str = "nemeth"    # 수식 구간 점역 모드 (12-17 M2): nemeth | ueb_technical
    no_blank_after: frozenset[str] = frozenset()     # 바로 뒤에 빈 줄을 두지 않는 종류 (위 상자선 R07-007·041)
    no_blank_before: frozenset[str] = frozenset()    # 바로 앞에 빈 줄을 두지 않는 종류 (아래 상자선 R07-008·042)
    blank_by_indicator: frozenset[str] = frozenset()  # 쪽 바뀜 표시와 사이에 빈 줄을 두는 종류 (상자선 R07-006)
    # 이어짐 전사자 주 문장 (§3.3.3, R07-022·023): (끊긴 본문 끝 「… 45.」, 다시 시작 「… b43.」) — 쪽 번호는 엔진이 붙임
    notes: tuple[str, str] = ("Text continues on page", "Text continued from page")
    table: TableFormat = TableFormat()   # 표 서식 (12-24)
    tnotes: NoteFormat = NoteFormat()    # 점역자 주 알림 (12-29)

    def block(self, kind: str) -> BlockFormat:
        """블록 종류의 서식을 돌려준다. 없으면 ConfigError."""
        try:
            return self.blocks[kind]
        except KeyError:
            raise ConfigError(f"블록 서식이 없습니다: {kind}") from None

    def blank_between(self, prev: str, nxt: str) -> bool:
        """두 블록 사이에 빈 줄을 둘지 정한다: ① 「없음」 조합·종류 우선 ② 하나라도 요구하면 하나."""
        if (prev, nxt) in self.no_blank_pairs or prev in self.no_blank_after or nxt in self.no_blank_before:
            return False
        return self.block(prev).blank_after or self.block(nxt).blank_before

    def heading_kind(self, level: int) -> str:
        """원고 제목 수준(1부터)을 제목 서식 종류로 바꾼다 (할 일 5-1)."""
        if level < 1:
            raise ConfigError(f"제목 수준은 1 이상이어야 합니다: {level}")
        return self.heading_levels[min(level, len(self.heading_levels)) - 1]

    def heading_kinds(self, levels: Iterable[int]) -> dict[int, str]:
        """문서에 쓰인 제목 수준 → 제목 서식 종류 (R04-004·R04-005, §4.2.1, 12-28 W44).

        쓰인 수준이 표(`headings.levels`) 길이 이하면 수준 번호대로(heading_kind). 그보다 많으면 cell-7(표의 마지막)은
        가장 낮은 수준에만, 그 위로 표의 서식을 차례로 거슬러 올리고, 남은 위 수준은 모두 표의 첫 서식(가운데)으로
        넓힌다 — 「셋보다 많으면 cell-7은 가장 낮은 수준에만, 가운데를 하위 수준까지 넓힌다」.
        """
        used = sorted(set(levels))
        k = len(self.heading_levels)
        if len(used) <= k:
            return {lv: self.heading_kind(lv) for lv in used}
        top = len(used) - k + 1                      # 가운데로 넓힐 수준 수(표의 첫 서식 포함)
        return {lv: self.heading_levels[max(0, r - top + 1)] for r, lv in enumerate(used)}


_BLOCK_KEYS = frozenset(f.name for f in dataclasses.fields(BlockFormat)) - {"kind"}


def _check_overrides(base: dict, extra: dict, path: str = "") -> None:
    """덮어쓰기가 설정 파일에 있는 키만 쓰는지 확인한다. 블록 서식은 BlockFormat이 아는 키 모두 (12-16).

    오타 키가 조용히 무시되면 기본값으로 조판되므로, 모르는 키와 모양이 다른 값(절 ↔ 값)은 ConfigError.
    """
    for k, v in extra.items():
        where = f"{path}.{k}" if path else str(k)
        in_block = path.startswith("blocks.") and path.count(".") == 1        # blocks.<종류>의 키
        known = _BLOCK_KEYS if in_block else base.keys()
        if k not in known:
            near = difflib.get_close_matches(str(k), [str(x) for x in known], n=1)
            hint = f" — {near[0]}?" if near else ""
            raise ConfigError(f"설정 덮어쓰기에 모르는 키: {where}{hint} (쓸 수 있는 키: {', '.join(sorted(map(str, known)))})")
        cur = base.get(k)
        if in_block:
            if isinstance(v, dict):
                raise ConfigError(f"설정 덮어쓰기 모양이 다릅니다: {where}는 값이어야 합니다")
            continue
        if isinstance(cur, dict) != isinstance(v, dict):
            want = "절(dict)" if isinstance(cur, dict) else "값"
            raise ConfigError(f"설정 덮어쓰기 모양이 다릅니다: {where}는 {want}이어야 합니다")
        if isinstance(v, dict):
            _check_overrides(cur, v, where)


def _merge(base: dict, extra: dict) -> dict:
    """설정 덮어쓰기를 기본 설정 위에 합친다. 절(dict)은 재귀로, 값은 바꿔 넣는다(원본은 고치지 않음)."""
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: str | Path | None = None, overrides: dict[str, Any] | None = None) -> Config:
    """설정 파일을 읽어 Config를 만든다. overrides는 같은 모양의 dict로 값을 덮어쓴다(모르는 키는 ConfigError)."""
    p = Path(path) if path else DEFAULT_PATH
    try:
        with p.open("rb") as f:
            raw = tomllib.load(f)
    except FileNotFoundError:
        raise ConfigError(f"설정 파일이 없습니다: {p}") from None
    if overrides:
        _check_overrides(raw, overrides)
        raw = _merge(raw, overrides)
    try:
        page = raw["page"]
        blocks = {
            kind: BlockFormat(kind=kind, **vals) for kind, vals in raw["blocks"].items()
        }
        blank_lines = raw.get("blank_lines", {})
        pairs = frozenset(tuple(x) for x in blank_lines.get("none", []))
        for a, b in pairs:
            if a not in blocks or b not in blocks:
                raise ConfigError(f"blank_lines.none에 없는 블록 종류: {a}, {b}")
        kinds = {}
        for name in ("none_after", "none_before", "by_indicator"):
            kinds[name] = frozenset(blank_lines.get(name, []))
            for k in kinds[name]:
                if k not in blocks:
                    raise ConfigError(f"blank_lines.{name}에 없는 블록 종류: {k}")
        for b in blocks.values():
            if b.line is not None and (not isinstance(b.line, str) or len(b.line) != 1):
                raise ConfigError(f"blocks.{b.kind}.line={b.line!r}: BRF 글자 한 칸이어야 합니다")
        levels = tuple(raw.get("headings", {}).get("levels", ["heading_center"]))
        for kind in levels:
            if kind not in blocks:
                raise ConfigError(f"headings.levels에 없는 블록 종류: {kind}")
        vol = raw.get("volume", {})
        end = vol.get("end_statement", "end_of_volume")
        if end not in ("end_of_volume", "the_end"):
            raise ConfigError(f"volume.end_statement 값이 잘못되었습니다: {end}")
        math_mode = raw.get("translate", {}).get("math_mode", "nemeth")
        if math_mode not in MATH_MODES:
            raise ConfigError(f"translate.math_mode 값이 잘못되었습니다: {math_mode} ({', '.join(MATH_MODES)} 중 하나)")
        cells, lines_n = int(page["cells_per_line"]), int(page["lines_per_page"])
        if cells < 1 or lines_n < 2:
            raise ConfigError(f"지면 설정이 잘못되었습니다: cells_per_line={cells}, lines_per_page={lines_n}")
        if int(page.get("min_blank_before_number", 3)) < 0:
            raise ConfigError("min_blank_before_number는 0 이상이어야 합니다")
        table = TableFormat(**raw.get("table", {}))
        tn = raw.get("transcriber_notes", {})
        tnotes = NoteFormat(mode=str(tn.get("mode", "off")), sentence=str(tn.get("sentence", NoteFormat.sentence)),
                            what=tuple((str(k), str(v)) for k, v in tn.get("what", {}).items()))
        if tnotes.mode not in TNOTE_MODES:
            raise ConfigError(f"transcriber_notes.mode 값이 잘못되었습니다: {tnotes.mode} ({', '.join(TNOTE_MODES)} 중 하나)")
        if "{what}" not in tnotes.sentence:
            raise ConfigError("transcriber_notes.sentence에 {what} 자리가 없습니다")
        for name in ("column_gap", "entry_runover", "max_lines", "note_first", "note_runover"):
            if not 1 <= int(getattr(table, name)) <= cells:
                raise ConfigError(f"table.{name}={getattr(table, name)}: 1~{cells} 안이어야 합니다")
        for b in blocks.values():
            for name in ("first", "runover", "next_para_first", "next_para_runover"):
                v = getattr(b, name)
                if v is not None and not 1 <= int(v) <= cells:
                    raise ConfigError(f"blocks.{b.kind}.{name}={v}: 1~{cells}칸 안이어야 합니다")
        return Config(
            cells_per_line=int(page["cells_per_line"]),
            lines_per_page=int(page["lines_per_page"]),
            running_head=bool(page.get("running_head", False)),
            hyphen_break=bool(page.get("hyphen_break", False)),
            min_blank_before_number=int(page.get("min_blank_before_number", 3)),
            end_statement=end,
            volume_number=int(vol.get("number", 1)),
            heading_levels=levels,
            blocks=blocks,
            no_blank_pairs=pairs,
            no_blank_after=kinds["none_after"],
            no_blank_before=kinds["none_before"],
            blank_by_indicator=kinds["by_indicator"],
            notes=(str(raw.get("notes", {}).get("text_continues", "Text continues on page")),
                   str(raw.get("notes", {}).get("text_continued", "Text continued from page"))),
            math_mode=math_mode,
            table=table,
            tnotes=tnotes,
        )
    except (KeyError, TypeError) as e:
        raise ConfigError(f"설정 파일 형식이 잘못되었습니다: {e}") from None

"""설정 읽기 — 지면, 블록 서식 표, 빈 줄 우선순위 (층 0, 할 일 1-1).

규칙 값은 config/standard.toml에서만 읽습니다(2차 기획서 2.4, 피드백 B-12).
"""
from __future__ import annotations

import copy
import dataclasses
import difflib
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "config" / "standard.toml"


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
    table: TableFormat = TableFormat()   # 표 서식 (12-24)

    def block(self, kind: str) -> BlockFormat:
        """블록 종류의 서식을 돌려준다. 없으면 ConfigError."""
        try:
            return self.blocks[kind]
        except KeyError:
            raise ConfigError(f"블록 서식이 없습니다: {kind}") from None

    def blank_between(self, prev: str, nxt: str) -> bool:
        """두 블록 사이에 빈 줄을 둘지 정한다: ① 「없음」 조합 우선 ② 하나라도 요구하면 하나."""
        if (prev, nxt) in self.no_blank_pairs:
            return False
        return self.block(prev).blank_after or self.block(nxt).blank_before

    def heading_kind(self, level: int) -> str:
        """원고 제목 수준(1부터)을 제목 서식 종류로 바꾼다 (할 일 5-1)."""
        if level < 1:
            raise ConfigError(f"제목 수준은 1 이상이어야 합니다: {level}")
        return self.heading_levels[min(level, len(self.heading_levels)) - 1]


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
        pairs = frozenset(tuple(x) for x in raw.get("blank_lines", {}).get("none", []))
        for a, b in pairs:
            if a not in blocks or b not in blocks:
                raise ConfigError(f"blank_lines.none에 없는 블록 종류: {a}, {b}")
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
            math_mode=math_mode,
            table=table,
        )
    except (KeyError, TypeError) as e:
        raise ConfigError(f"설정 파일 형식이 잘못되었습니다: {e}") from None

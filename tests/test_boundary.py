"""층 경계 시험 — 모듈은 자기보다 아래 층만 import한다 (계획서 4.1, 완료 기준 5).

모듈은 역할별 폴더(common · model · translate · layout · reader · check)에 있습니다(12-16).
폴더는 역할, 층은 의존 순서입니다. 한 폴더 안에도 층이 다른 모듈이 있을 수 있습니다.
LAYER의 키는 패키지 안의 점 경로입니다. 파일이 여럿인 패키지(layout.paginator, _vendor)는 한 단위로 보고,
그 안의 파일끼리는 서로 import할 수 있습니다.
"""
import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "en_braille_formats"

LAYER = {
    "common.config": 0, "common.brf": 0, "common.alerts": 0, "_vendor": 0,
    "model.ir": 1, "layout.numbers": 1, "translate.translators": 1,
    "translate.ueb": 2, "layout.lines": 2,
    "layout.paginator": 3, "layout.frame": 3,
    "reader.document": 4, "reader.pdfpages": 4, "check.lint": 4, "check.preserve": 4, "check.trace": 4,
    "check.unformat": 4,
    "check.roundtrip": 4,
    "api": 5,
}

# 역할 폴더: 설명만 담은 __init__.py. 아무것도 import하지 않아야 한다
ROLE_PACKAGES = {"common", "model", "translate", "layout", "reader", "check"}


def _module_name(path: Path) -> str:
    """파일 → 패키지 안 점 경로 (layout/paginator/state.py → layout.paginator.state)."""
    parts = list(path.relative_to(PKG).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _unit(name: str) -> str | None:
    """점 경로가 속한 LAYER 단위 (가장 긴 앞부분이 맞는 키)."""
    parts = name.split(".")
    for k in range(len(parts), 0, -1):
        key = ".".join(parts[:k])
        if key in LAYER:
            return key
    return None


def _imported_modules(path: Path):
    """파일이 import하는 엔진 모듈의 점 경로들 (상대 import를 풀어서)."""
    name = _module_name(path)
    is_pkg = path.name == "__init__.py"
    package = name.split(".") if is_pkg else name.split(".")[:-1]
    if name == "":
        package = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)] if node.level > 1 else package
                target = base + (node.module.split(".") if node.module else [])
            elif node.module and node.module.startswith("en_braille_formats"):
                target = node.module.split(".")[1:]
            else:
                continue
            yield ".".join(target)
            for alias in node.names:                       # from ..layout import lines
                yield ".".join(target + [alias.name])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("en_braille_formats."):
                    yield ".".join(alias.name.split(".")[1:])


def _engine_files():
    return [p for p in PKG.rglob("*.py") if "__pycache__" not in p.parts]


def test_every_module_has_a_layer():
    """모든 파일이 LAYER의 단위에 속해야 층 검사에서 빠지지 않는다 (패키지 맨 위와 역할 폴더 설명 파일 제외)."""
    missing = []
    for p in _engine_files():
        name = _module_name(p)
        if name in ("",) or name in ROLE_PACKAGES:
            continue
        if _unit(name) is None:
            missing.append(name)
    assert not missing, "tests/test_boundary.py의 LAYER에 층을 등록하세요: " + ", ".join(sorted(missing))


def test_role_packages_import_nothing():
    """역할 폴더의 __init__.py는 설명만 담는다 — 폴더를 import하는 것만으로 의존이 생기지 않게."""
    bad = [r for r in ROLE_PACKAGES if list(_imported_modules(PKG / r / "__init__.py"))]
    assert not bad, "역할 폴더 __init__.py에 import가 있습니다: " + ", ".join(sorted(bad))


def test_modules_import_only_lower_layers():
    problems = []
    for p in _engine_files():
        own = _unit(_module_name(p))
        if own is None:
            continue
        for dep in _imported_modules(p):
            unit = _unit(dep)
            if unit is None or unit == own:
                continue
            if LAYER[unit] >= LAYER[own]:
                problems.append(f"{_module_name(p)}(층 {LAYER[own]}) → {dep}(층 {LAYER[unit]})")
    assert not problems, "아래 층만 import해야 합니다: " + ", ".join(sorted(set(problems)))


def test_boundary_check_sees_relative_imports():
    """검사기 자체 확인: 하위 폴더의 상대 import를 실제로 풀어 읽는다 (빈틈 없는지)."""
    deps = set(_imported_modules(PKG / "translate" / "ueb.py"))
    assert {"common.alerts", "common.brf", "model.ir", "translate.translators"} <= deps
    deps = set(_imported_modules(PKG / "layout" / "paginator" / "state.py"))
    assert "layout.numbers" in deps and "layout.paginator.records" in deps


def test_unformat_reads_only_settings():
    """서식 걷어내기는 엔진의 줄 만들기·쪽 채우기·기록을 쓰지 않는다 — 결과 BRF만 보고 읽는 독립 확인 (12-21)."""
    deps = {_unit(d) for d in _imported_modules(PKG / "check" / "unformat.py")} - {None}
    assert deps <= {"common.config", "common.brf"}, sorted(deps)

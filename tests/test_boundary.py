"""층 경계 시험 — 모듈은 자기보다 아래 층만 import한다 (계획서 4.1, 완료 기준 5)."""
import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "en_braille_formats"

LAYER = {
    "config": 0, "_vendor": 0,
    "ir": 1, "numbers": 1,
    "ueb": 2, "lines": 2,
    "paginator": 3, "frame": 3,
    "document": 4, "pdfpages": 4, "lint": 4, "preserve": 4,
    "api": 5,
}


def _imported_modules(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            name = node.module
            if node.level and node.level > 0:
                yield name.split(".")[0]
            elif name.startswith("en_braille_formats."):
                yield name.split(".")[1]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("en_braille_formats."):
                    yield alias.name.split(".")[1]


def test_modules_import_only_lower_layers():
    problems = []
    for name, layer in LAYER.items():
        path = PKG / (name if name == "_vendor" else f"{name}.py")
        files = path.rglob("*.py") if path.is_dir() else [path]
        for f in files:
            for dep in _imported_modules(f):
                if dep in LAYER and LAYER[dep] >= layer and dep != name:
                    problems.append(f"{name}(층 {layer}) → {dep}(층 {LAYER[dep]})")
    assert not problems, "아래 층만 import해야 합니다: " + ", ".join(problems)

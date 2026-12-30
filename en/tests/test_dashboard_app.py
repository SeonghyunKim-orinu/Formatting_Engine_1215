"""확인 대시보드 화면(dashboard/, Vite) 구조 시험 (12-21).

화면을 골격(index.html) · 디자인(src/styles/) · 동작(src/js/)으로 나눴으므로, 나눈 자리에서 끊긴 곳이 없는지 본다:
- JS가 찾는 요소 id가 골격(또는 JS가 만드는 글)에 있는지
- 모듈 사이 import가 있는 파일·있는 이름을 가리키는지
- main.js가 디자인 파일을 모두 불러오는지
- 파이썬이 쓰는 data.json 모양(문서 목록 + 점자 → BRF 표)
브라우저 동작 자체는 시험하지 않는다(사람이 npm run dev로 확인).
"""
import json
import re
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dashboard"
if not APP.is_dir():   # en/dashboard/ (12-24 braille_formats 로 옮김)
    pytest.skip("en/dashboard/ 없음", allow_module_level=True)
JS = sorted((APP / "src").rglob("*.js"))
CSS = sorted((APP / "src" / "styles").glob("*.css"))


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_element_ids_exist():
    """$("id")·getElementById로 찾는 id는 골격 index.html이나 JS가 만드는 글(id="…")에 있다."""
    ids = set(re.findall(r'id="([^"$]+)"', _read(APP / "index.html")))
    for p in JS:
        ids |= set(re.findall(r'id="([A-Za-z]\w*)"', _read(p)))
    missing = set()
    for p in JS:
        for a, b in re.findall(r'\$\("([^"]+)"\)|getElementById\("([^"]+)"\)', _read(p)):
            if (a or b) not in ids:
                missing.add((p.name, a or b))
    assert not missing, missing


def test_imports_resolve_to_exported_names():
    """`import {a, b} from "./x.js"` — 파일이 있고 그 이름을 export한다."""
    bad = []
    for p in JS:
        for names, rel in re.findall(r'import\s*\{([^}]*)\}\s*from\s*"(\.[^"]+)"', _read(p)):
            target = (p.parent / rel).resolve()
            if not target.exists():
                bad.append((p.name, rel, "파일 없음"))
                continue
            src = _read(target)
            exported = set(re.findall(r'export\s+(?:async\s+)?(?:function|const|let|class)\s+([\w$]+)', src))
            for n in (x.strip() for x in names.split(",")):
                if n and n not in exported:
                    bad.append((p.name, rel, n))
    assert not bad, bad


def test_main_imports_every_stylesheet():
    """디자인 파일을 더하면 main.js에서 불러와야 화면에 나온다."""
    main = _read(APP / "src" / "main.js")
    imported = set(re.findall(r'import\s+"\./styles/([\w-]+\.css)"', main))
    assert imported == {p.name for p in CSS}


def test_skeleton_has_no_inline_style_or_script():
    """역할 나누기: 골격에는 <style>·인라인 <script>를 두지 않는다(모듈 진입점 하나만)."""
    html = _read(APP / "index.html")
    assert "<style" not in html
    scripts = re.findall(r"<script([^>]*)>(.*?)</script>", html, flags=re.S)
    assert scripts == [(' type="module" src="/src/main.js"', "")]


def test_write_data_shape(tmp_path):
    """data.json = {docs: [...], brf: 유니코드 점자 64자 → BRF}. 화면이 fetch로 받는다."""
    dash = runpy.run_path(str(ROOT / "tools" / "dashboard_data.py"), run_name="dashboard_app_test")
    out = dash["write_data"]([{"meta": {"name": "x"}}], tmp_path / "public" / "data.json")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["docs"] == [{"meta": {"name": "x"}}]
    assert len(data["brf"]) == 64 and data["brf"]["⠀"] == " " and data["brf"]["⠁"] == "A"
    assert dash["OUT"] == ROOT / "dashboard" / "public" / "data.json"

"""원고(DOCX + 인쇄 PDF)를 이 컴퓨터의 ueb 엔진으로 끝까지 조판해 out/에 BRF와 보기 파일을 쓴다.

실행: uv run --group ueb-local python scripts/render_manuscript.py [원고.docx 인쇄.pdf 이름]
  인자가 없으면 시험 원고(data/sample/manuscript/serbia_test_manuscript.*).
out/<이름>.brf        BRF (NABASCII, CRLF, FF)
out/<이름>_보기.txt    쪽마다 줄 번호 | BRF(40칸 틀) | 유니코드 점자, 맨 끝에 findings·asks·lint·보존 검사
out/<이름>.ir.json    parse_file이 만든 IR (쪽 경계 확인용)
"""
import json
import sys
from pathlib import Path

from en_braille_formats import api
from en_braille_formats.common import config
from en_braille_formats.translate import translators
from en_braille_formats.common.brf import to_brf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import workspace  # noqa: E402  작업 공간 자료 경로(EN_BF_DATA_PATH, 없으면 ../data)
sys.stdout.reconfigure(encoding="utf-8")

if len(sys.argv) == 4:
    docx, pdf, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
else:
    d = workspace.manuscript_dir()
    docx, pdf, name = d / "serbia_test_manuscript.docx", d / "serbia_test_manuscript.pdf", "manuscript"

cfg = config.load()
data = api.parse_file(docx, pdf)
res = api.format_ir(data, translators.LocalUebTranslator(), cfg)
out = ROOT / "out"
out.mkdir(exist_ok=True)
(out / f"{name}.brf").write_bytes(res.brf.encode("ascii"))
(out / f"{name}.ir.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
rows = []
for pi, page in enumerate(res.pages, 1):
    rows.append(f"===== 점자 쪽 {pi} =====")
    for li, ln in enumerate(page, 1):
        rows.append(f"{li:2d} |{to_brf(ln).ljust(cfg.cells_per_line)}|  {ln}")
rows += ["", "findings:"] + [f"  {a.code} {a.where} {a.message}" for a in res.findings]
rows += ["asks:"] + [f"  {a.code} {a.where} {a.message}" for a in res.asks]
rows += [f"lint: {res.lint or '없음'}", f"보존 검사: {'통과' if res.preserve_ok else res.preserve_problems}",
         f"engine_errors: {res.engine_errors or '없음'}", f"번역기: {res.translator_version}"]
(out / f"{name}_보기.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
print(f"{len(res.pages)}쪽 → out/{name}.brf, out/{name}_보기.txt  "
      f"(findings {len(res.findings)}, asks {len(res.asks)}, lint {len(res.lint)}, 보존 {res.preserve_ok})")

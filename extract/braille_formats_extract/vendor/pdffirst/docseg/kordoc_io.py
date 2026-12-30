"""kordoc 실행과 결과 펼치기·좌표 변환. kordoc 은 판 고정 설치(extract/pyproject.toml 안내, 선택 의존 중 zxing-wasm 만 직접 의존으로 고정)를
KORDOC_BIN 으로 가리킨다(hwp.converter 와 같은 실행 파일). OCR 은 켜지 않는다."""
import json
import os
import subprocess
import tempfile

from ....formats.hwp import converter


def kordoc(pdf):
    """kordoc JSON (blocks 는 읽는 순서). 그림 속 QR 값은 그림 블록 qr 에 든다.
    그림 블록은 쪽 위 자리대로 글 사이에 두고 bbox 를 받는다(flow, 기본은 쪽 끝에 몰아 둔다)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "out.json")
        exe = converter()
        if not exe:
            raise RuntimeError("kordoc 이 없다 (extract/pyproject.toml 안내대로 설치하고 KORDOC_BIN 을 그 실행 파일로)")
        # 절대 경로 — 「-」로 시작하는 이름이 옵션으로 읽히지 않게
        p = subprocess.run([exe, os.path.abspath(pdf), "--format", "json", "--qr-codes", "--image-placement", "flow", "-o", out], capture_output=True, text=True, timeout=600)
        if p.returncode or not os.path.exists(out):
            raise RuntimeError(f"kordoc 실패 ({p.returncode}): {p.stderr.strip()[-500:]}")
        with open(out) as f:
            kd = json.load(f)
    if not kd.get("success", True):
        raise RuntimeError(f"kordoc 실패: {kd.get('warnings')}")
    if any("zxing-wasm" in (w.get("message") or "") for w in kd.get("warnings") or []):
        raise RuntimeError("kordoc QR 읽기 불가: kordoc 설치 폴더에 zxing-wasm 이 없다")   # 조용히 QR 값을 잃지 않게
    return kd


def rect(bbox, page):
    """kordoc 좌표(CropBox 기준·회전 전·왼쪽 아래 원점, x·y·폭·높이) → PyMuPDF 회전 전 좌표 [x0, y0, x1, y1]."""
    h = page.cropbox.height
    return [bbox["x"], h - bbox["y"] - bbox["height"], bbox["x"] + bbox["width"], h - bbox["y"]]


def flat(bs):
    """kordoc 블록 → 읽는 순서대로 펼친 목록. 쪽을 넘어 이어진 목록은 앞 블록 children, 표 제목은 captionBlocks 에 든다."""
    for b in bs:
        yield b
        yield from flat(b.get("captionBlocks") or [])
        yield from flat(b.get("children") or [])

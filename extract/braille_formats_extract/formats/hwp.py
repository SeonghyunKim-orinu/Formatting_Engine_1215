"""HWP(구 바이너리) 파서 — kordoc 으로 .hwpx 로 바꾼 뒤 hwpx.extract 로 읽는다. HWP 전용 규칙은 두지 않는다.

변환 명령: `kordoc to-hwpx <입력.hwp> -o <출력.hwpx> --json` (Node 20). 실행 파일은 환경변수 KORDOC_BIN, 없으면 PATH 의 kordoc.

사용: src = hwp.extract("문서.hwp") — 결과 꼴은 hwpx.extract 와 같고, 원본 구조 태그 수 raw 와
표 칸 글 크기 분포 cell_weights 를 더한다.
"""
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

from . import hwpx
from ..common import ParseError, converter, env, parse_errors
from ..parsing import local_name

_TIMEOUT_BASE = 120     # 초
_TIMEOUT_PER_MB = 10    # ponytail: 넉넉히 잡은 값. 큰 문서가 이보다 느리게 변환되면 올린다


def _timeout(path) -> float:
    """변환 시간 제한(초) — 병적인 파일이 작업자를 무한정 붙잡지 않게. 큰 문서가 고정 제한에 걸리지 않게
    기본에 MB당 시간을 더한다. KO_HWP_TIMEOUT 으로 덮어쓴다."""
    t = env("KO_HWP_TIMEOUT")
    if t:
        return float(t)
    return _TIMEOUT_BASE + _TIMEOUT_PER_MB * os.path.getsize(path) / 1_000_000


def _cell_weights(path) -> dict:
    """변환한 .hwpx 의 표 칸 글 {글자 크기: 글자 수} — 서식 문서의 본문 크기 추정용(build_body cell_weights).
    칸마다 직속 문단의 글만 센다. 중첩 표의 칸은 그 칸대로 따로 센다."""
    import xml.etree.ElementTree as etree
    out = {}
    with zipfile.ZipFile(path) as z:
        sizes = hwpx.header_maps(etree.parse(z.open("Contents/header.xml")).getroot())[0]
        for nm in (n for n in z.namelist() if n.startswith("Contents/section") and n.endswith(".xml")):
            for p in _cell_paras(etree.parse(z.open(nm)).getroot()):
                _count_text(out, hwpx.para_pieces(p, hwpx.Ctx(sizes), labels=False))
    return out


def _cell_paras(root):
    """표 칸(tc)마다 직속 문단(subList 아래 p). 중첩 표의 칸은 iter 가 따로 만난다."""
    return (p for tc in root.iter() if local_name(tc) == "tc"
            for sub in tc if local_name(sub) == "subList" for p in sub if local_name(p) == "p")


def _count_text(out, pieces):
    """글 조각의 글자 수를 out[글자 크기] 에 더한다."""
    for k, v in pieces:
        if k == "text":
            out[v[1]] = out.get(v[1], 0) + len(v[0])


def _failure(r) -> str:
    """kordoc 실패 까닭 한 줄 — 변환본이 HWPX 검사를 통과하지 못하면(--json 의 valid false) stderr 는 비고 까닭은
    stdout JSON 의 warnings 에만 있다. JSON 이 아니면 stderr 마지막 줄."""
    try:
        res = json.loads(r.stdout)
    except ValueError:
        return (r.stderr.strip().splitlines() or ["?"])[-1]
    return "; ".join(res.get("warnings") or []) or ("변환본이 HWPX 검사를 통과하지 못함" if res.get("valid") is False else "?")


@parse_errors("HWP")
def extract(path, images=True):
    """HWP 파일 → 추출 결과 {meta, items, notes, raw, cell_weights}. images=False 면 그림 바이트를 싣지 않는다(그림 속 QR 은 읽는다)."""
    exe = converter()
    if not exe:
        raise ParseError("HWP 변환기 kordoc 이 없습니다 (Node 20, extract/kordoc 에서 `npm ci --omit=optional` 뒤 "
                         "KORDOC_BIN=<그 폴더>/node_modules/.bin/kordoc)")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, Path(str(path)).stem + ".hwpx")   # 제목(file_title)이 원본 이름을 따르게
        try:   # 절대 경로 — 「-」로 시작하는 이름이 옵션으로 읽히지 않게
            r = subprocess.run([exe, "to-hwpx", os.path.abspath(path), "-o", out, "--json"], capture_output=True,
                               text=True, timeout=_timeout(path))
        except subprocess.TimeoutExpired as e:
            raise ParseError(f"HWP 변환 시간 초과 ({e.timeout:.0f}초)") from e
        if r.returncode or not os.path.exists(out):
            raise ParseError(f"HWP 변환 실패: {_failure(r)}")
        # HWP 3.x·HWPML 은 글·표만 기본 서식으로 옮긴다(mode content) — 서식·글상자·그림이 빠진 채 읽지 않게 멈춘다
        res = json.loads(r.stdout)
        if res.get("mode") != "preserve":
            raise ParseError(f"HWP 변환이 서식을 옮기지 못함 (HWP 5.x 가 아님): {'; '.join(res.get('warnings') or []) or res.get('mode')}")
        src = hwpx.extract(out, images=images)
        src["raw"], src["cell_weights"] = hwpx.raw_counts(out), _cell_weights(out)
    return src

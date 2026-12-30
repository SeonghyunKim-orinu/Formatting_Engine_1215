"""OCR 클라이언트 — PaddleVL.

역할 경계(ko/docs/ocr_flows.md): 본문 텍스트·구조는 네이티브 파서가 소유하고,
OCR은 ① 텍스트 레이어 없는 스캔본의 폴백(scan.extract_scanned)과 ② pdf 하이브리드의
표 후보 힌트(pdf._table_hints)에만 쓴다. 문서 속 그림은 OCR 하지 않는다.
이 모듈은 순수 I/O + 정규화만 담당한다. 스캔본은 주 OCR 단독이라 OCR 텍스트가 바로
본문이 되고, 잔여 오류는 전체 점역자 주가 고지한다(사람 승인 관문 없음).

접속 정보는 .env: PADDLEVL_OCR= / PADDLEVL_OCR_API_KEY= (x-api-key)
"""
import difflib
import json
import re
import urllib.request
import uuid
from html.parser import HTMLParser
from typing import List

from ..common import env

# 시각 자료로 다루는 블록 라벨 (PaddleVL /parse 가 내는 라벨 집합 기준)
IMAGE_LABELS = {"image", "header_image", "figure", "seal", "chart"}


def _multipart(fields: dict, file_field: str, filename: str, blob: bytes) -> tuple:
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    parts.append((f"--{b}\r\nContent-Disposition: form-data; name=\"{file_field}\";"
                  f" filename=\"{filename}\"\r\nContent-Type: image/png\r\n\r\n").encode())
    parts.append(blob)
    parts.append(f"\r\n--{b}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={b}"


def _post(url: str, fields: dict, filename: str, blob: bytes,
          headers: dict = None, timeout: int = 600) -> dict:
    body, ctype = _multipart(fields, "file", filename, blob)
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": ctype, **(headers or {})})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def blocks_from(page: dict) -> List[dict]:
    """/parse 응답의 페이지 dict → reading_order로 정렬·정규화한 블록 목록.

    블록: {"label", "bbox" [x,y,w,h] (제출 이미지 픽셀), "content"}.
    표(label=table)의 content는 HTML 원문 그대로 둔다 — html_table_rows가 파싱."""
    blocks = page.get("blocks", [])
    order = page.get("reading_order") or range(len(blocks))
    out = []
    for i in order:
        if not 0 <= i < len(blocks):
            continue
        b = blocks[i]
        c = str(b.get("content") or "")
        if c == "None":
            c = ""
        if b.get("label") != "table":
            c = re.sub(r"^#{1,6}\s*", "", c.replace("\\n", " "))
            c = " ".join(c.split())
        out.append({"label": b.get("label", "text"), "bbox": b.get("bbox"), "content": c})
    return out


def parse(png: bytes, name: str = "page.png") -> List[dict]:
    """PaddleVL /parse — 정규화 블록 목록. 네트워크 호출(오프라인 테스트는 blocks_from).
    극단 가로비 이미지에서 PaddleVL이 bbox·읽기순서를 상하 반전해 돌려주는 오류(문서 전체가 역순 조판됨)를
    바로잡는다 (쪽당 소형 재인식 1~2회 추가)."""
    base = env("PADDLEVL_OCR", "").rstrip("/")
    r = _post(f"{base}/api/paddle-vl/parse", {}, name, png,
              headers={"x-api-key": env("PADDLEVL_OCR_API_KEY", "")})
    return _fix_orientation(png, blocks_from(r["pages"][0]), _probe_text)


def _probe_text(png: bytes, bbox) -> str:
    """원본에서 bbox 영역을 잘라 PaddleVL /ocr(텍스트 전용, 빠름)로 재인식. 자르기만 하고 해상도는 원본 그대로."""
    import io
    from PIL import Image
    x, y, bw, bh = bbox
    im = Image.open(io.BytesIO(png))
    box = (max(0, round(x)), max(0, round(y)), min(im.width, round(x + bw)), min(im.height, round(y + bh)))
    if box[0] >= box[2] or box[1] >= box[3]:
        return ""
    buf = io.BytesIO()
    im.crop(box).save(buf, format="PNG")
    crop = buf.getvalue()
    base = env("PADDLEVL_OCR", "").rstrip("/")
    r = _post(f"{base}/api/paddle-vl/ocr", {}, "crop.png", crop,
              headers={"x-api-key": env("PADDLEVL_OCR_API_KEY", "")}, timeout=120)
    return r.get("text", "")


def _sim(a: str, b: str) -> float:
    """포함률 유사도 — 짧은 쪽이 긴 쪽에 얼마나 들어 있나 (0~1).

    반전 bbox는 정확한 거울이 아니라 이웃 줄이 딸려 오거나 앞머리가 잘릴 수 있다.
    그래서 대칭 ratio 대신 매칭량/짧은쪽 길이를 쓴다."""
    a, b = _norm(a).replace(" ", ""), _norm(b).replace(" ", "")
    if not a or not b:
        return 0.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    matched = sum(bl.size for bl in m.get_matching_blocks())
    return matched / min(len(a), len(b))


def _fix_orientation(png: bytes, blocks: List[dict], probe) -> List[dict]:
    """대표 블록의 bbox를 재인식해 좌표 신뢰를 검증, 반전이면 y뒤집기+재정렬.

    probe(png, bbox)->text 를 주입받아 오프라인 테스트 가능. 판정: 가장 긴 텍스트
    블록의 원 bbox 재인식이 content와 안 맞고(<0.5) y반전 bbox가 맞으면 전 블록을
    y' = H - y - h 로 뒤집고 (y행, x)로 재정렬한다 — 그 외에는 원본 그대로."""
    import struct
    cand = max((b for b in blocks if b.get("bbox") and len(b.get("content") or "") >= 10),
               key=lambda b: len(b["content"]), default=None)
    if cand is None:
        return blocks
    try:
        H = struct.unpack(">II", png[16:24])[1]
        s0 = _sim(probe(png, cand["bbox"]), cand["content"])
        if s0 >= 0.5:
            return blocks
        x, y, w, h = cand["bbox"]
        s1 = _sim(probe(png, [x, H - y - h, w, h]), cand["content"])
        # 반전이 원좌표보다 뚜렷이 나을 때만 뒤집는다 — 절대 임계는 이웃 줄 혼입
        # 때문에 진짜 반전에서도 미달할 수 있다
        if s1 < 0.5 or s1 <= s0 + 0.15:
            return blocks  # 반전 근거 부족 — 임의 수정은 더 위험
    except Exception:
        return blocks  # 검증 실패 시 원본 유지 (가드는 가드일 뿐)
    flipped = [dict(b, bbox=[b["bbox"][0], H - b["bbox"][1] - b["bbox"][3],
                             b["bbox"][2], b["bbox"][3]] if b.get("bbox") else None)
               for b in blocks]
    flipped.sort(key=lambda b: (round((b["bbox"] or [0, 0])[1] / 40), (b["bbox"] or [0, 0])[0]))
    return flipped


class _TableHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._cells, self._buf, self._span = [], None, None, (1, 1)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self._cells = []
        elif tag in ("td", "th") and self._cells is not None:
            self._buf = []
            self._span = (int(a.get("colspan") or 1), int(a.get("rowspan") or 1))

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._buf is not None:
            self._cells.append((" ".join("".join(self._buf).split()), *self._span))
            self._buf = None
        elif tag == "tr" and self._cells is not None:
            self.rows.append(self._cells)
            self._cells = None


def html_table_rows(src: str) -> List[List[str]]:
    """OCR 표 HTML → rows. colspan/rowspan은 셀 복제로 평탄화 (점자 표는 격자 필요)."""
    p = _TableHTML()
    p.feed(src)
    grid = {}
    for r, cells in enumerate(p.rows):
        c = 0
        for text, cs, rs in cells:
            while (r, c) in grid:  # rowspan이 차지한 자리 건너뛰기
                c += 1
            for dr in range(rs):
                for dc in range(cs):
                    grid[(r + dr, c + dc)] = text
            c += cs
    if not grid:
        return []
    nr = max(k[0] for k in grid) + 1
    nc = max(k[1] for k in grid) + 1
    return [[grid.get((r, c), "") for c in range(nc)] for r in range(nr)]


def _norm(s: str) -> str:
    """엔진 산출의 장식(HTML·markdown)을 벗기고 공백을 접는다 — 문자 대조용."""
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = s.replace("\\n", " ")
    s = re.sub(r"[#*|`>‾]+", " ", s)
    s = re.sub(r"^[-·•\s]+", "", s, flags=re.M)  # 글머리 기호는 서식이지 글자가 아님
    return re.sub(r"\s+", " ", s).strip()

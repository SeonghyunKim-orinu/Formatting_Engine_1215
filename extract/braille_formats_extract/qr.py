"""그림 속 QR — 값 읽기(attach)와 웹 주소를 그림 정보에 싣기(put_urls).

pdf 는 kordoc 이 읽은 값을 put_urls 에 넘기고, hwpx(hwp 포함)는 attach 가 그림을 문서에 보이는 모습대로 만들어(Pillow)
qr.mjs(Node, zxing-wasm)로 읽는다.
"""
import json
import math
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from .common import converter, tally
from .equations.mathtex import escape_dollar

_URL = re.compile(r"https?://[^\s<>\x00-\x1f\x7f]+", re.I)   # QR 값 가운데 웹 주소 (kordoc 마크다운의 QR 링크와 같은 꼴)
_MAX_PIXELS = 36_000_000   # 이보다 큰 그림은 읽지 않는다 — 푸는 데 드는 메모리를 막는다 (kordoc 의 QR 읽기 상한과 같은 값)
_TIMEOUT = 120             # 초. 문서 하나의 그림 전체
_FORMATS = ("PNG", "JPEG", "GIF", "BMP", "DIB", "WEBP", "TIFF")   # 푸는 형식 (parsing.MIMES) — 이름만 그림인 다른 형식에 바깥 도구를 부르지 않게
_UNREAD = "그림 속 QR — 읽지 못함"


def put_urls(info, values, notes):
    """QR 값 가운데 웹 주소를 그림 안 원본 내용(content, 3장 2절 1. 4))으로 싣는다 — 점역자 설명(desc)이 아니다.
    여럿이면 빈칸으로 잇는다(웹 주소 안에는 빈칸이 없다).
    지침 밖 판단: 웹 주소가 아닌 값(앱 인증 토큰·숫자열)은 독자가 읽을 내용이 아니라 싣지 않고 notes 에 센다."""
    values = [v.strip() for v in values]
    urls = [v for v in values if _URL.fullmatch(v)]
    if urls:
        info["content"] = escape_dollar(" ".join(urls))
    if len(urls) < len(values):
        tally(notes, "그림 속 QR 값 — 웹 주소 아님, 싣지 않음", len(values) - len(urls))


def _visible(f, clip):
    """그림 파일 → 문서에 보이는 모습의 회색 그림: 잘라 낸 부분(clip, hwpx._pic_clip)을 빼고 투명한 곳은 흰 바탕으로.
    풀 수 없거나 너무 크면 None."""
    from PIL import Image
    try:
        im = Image.open(f, formats=_FORMATS)
        w, h = im.size
        if w * h > _MAX_PIXELS:
            return None
        if clip:
            x0, y0, x1, y1 = clip
            im = im.crop((math.floor(x0 * w), math.floor(y0 * h), math.ceil(x1 * w), math.ceil(y1 * h)))
        im = im.convert("RGBA")
        out = Image.new("L", im.size, "white")
        out.paste(im.convert("L"), mask=im.getchannel("A"))
        return out
    except Exception:   # 그림이 아니거나 깨짐 — Pillow 는 형식마다 다른 예외를 낸다
        return None


def _read(keys, opener) -> dict:
    """(그림 이름, 보이는 부분) 목록 → {그것: QR 값 목록}. 풀지 못한 그림은 빠진다. 그림은 하나씩 열고 Node 는 한 번만 띄운다."""
    exe = converter()
    if not exe:
        raise FileNotFoundError("kordoc")
    end, names = time.monotonic() + _TIMEOUT, []
    with tempfile.TemporaryDirectory() as tmp:
        for k in keys:
            if time.monotonic() > end:
                raise TimeoutError
            with opener(k[0]) as f:
                im = _visible(f, k[1])
            if im:
                im.save(Path(tmp, str(len(names))), "PNG", compress_level=1)
                names.append(k)
        if not names:
            return {}
        r = subprocess.run(["node", str(Path(__file__).with_name("qr.mjs")), os.path.realpath(exe), tmp, str(len(names))],
                           capture_output=True, encoding="utf-8", timeout=max(end - time.monotonic(), 1), check=True)
    return dict(zip(names, json.loads(r.stdout)))


def attach(pics, opener, notes):
    """(그림 정보, 그림 이름) 마다 보이는 부분(clip)의 QR 을 읽어 웹 주소를 싣는다. 같은 그림의 같은 부분은 한 번만 읽는다.
    opener(이름) 이 그림 파일을 연다 — 크기를 먼저 보고, 상한을 넘는 그림은 여기서 풀지 않는다.
    못 읽어도 추출은 이어 가고, 못 읽은 그림 수를 까닭과 함께 notes 에 남긴다."""
    pics = [(v, (name, v.get("clip"))) for v, name in pics]
    got, why = {}, "그림을 풀 수 없거나 너무 큼"
    try:
        if pics:
            got = _read(dict.fromkeys(k for _, k in pics), opener)
    except (ImportError, OSError, subprocess.SubprocessError, ValueError) as e:
        why = f"Pillow·Node·zxing-wasm 실행 실패, {type(e).__name__}"
    for v, k in pics:
        values = got.get(k)
        if values is None:
            tally(notes, f"{_UNREAD} ({why})")
        else:
            put_urls(v, values, notes)

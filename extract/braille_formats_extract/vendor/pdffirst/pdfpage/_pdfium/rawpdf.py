"""PDF 원본 읽기 — pdfium 이 내주지 않는 것(글자 출력 명령의 글자 코드, ToUnicode, 글자 폭)을 파일에서 직접 읽는다.

쓰는 곳은 text.py 하나: 쪽마다 빈 문자열이 아닌 글자 출력 명령(Tj TJ ' ")을 찍은 차례(폼 XObject 재귀)대로 내며,
pdfium 은 이 명령마다 글자 개체를 하나씩 만든다. 명령마다 글자 코드별 (유니코드, 앞 간격, 진행 폭)을 글자 공간 단위로 준다.
암호화·읽지 못하는 필터·모르는 CMap 은 None — 부르는 쪽은 pdfium 결과를 그대로 쓴다."""
import base64
import functools
import hashlib
import os
import re
import struct
import unicodedata
import zlib

WS = b" \t\r\n\f\x00"
DELIM = b"()<>[]{}/%"


class Name(str):
    pass


class Ref(tuple):
    pass


class Stream:
    def __init__(self, d, raw, num=None):
        self.dict, self.raw, self.num = d, raw, num


class Unsupported(Exception):
    pass


# ---- 낱말 읽기 ----

def _skip(b, i):
    n = len(b)
    while i < n:
        ch = b[i]
        if ch in WS:
            i += 1
        elif ch == 0x25:                                    # % 주석
            while i < n and b[i] not in b"\r\n":
                i += 1
        else:
            break
    return i


_NUM = re.compile(rb"[+-]?(?:\d+\.?\d*|\.\d+)")
_REF = re.compile(rb"\s+(\d+)\s+R(?=[\s/<>\[\]()%]|$)")


def _literal(b, i):
    out, depth, n = bytearray(), 1, len(b)
    i += 1
    while i < n:
        ch = b[i]
        if ch == 0x5C:                                      # \ 이스케이프
            i += 1
            e = b[i:i + 1]
            if e in b"01234567" and e:
                j = i
                while j < min(i + 3, n) and b[j] in b"01234567":
                    j += 1
                out.append(int(b[i:j], 8) & 0xFF)
                i = j
                continue
            if e == b"\r":
                i += 2 if b[i + 1:i + 2] == b"\n" else 1
                continue
            if e == b"\n":
                i += 1
                continue
            out += {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}.get(e, e)
            i += 1
            continue
        if ch == 0x28:
            depth += 1
        elif ch == 0x29:
            depth -= 1
            if depth == 0:
                return bytes(out), i + 1
        out.append(ch)
        i += 1
    return bytes(out), i


def value(b, i, refs=True):
    """b[i:] 의 PDF 값 하나 → (값, 다음 위치). 연산자 낱말은 bytes 그대로(명령), 문자열은 bytearray 로 구별한다."""
    i = _skip(b, i)
    ch = b[i:i + 1]
    if ch == b"/":
        j = i + 1
        while j < len(b) and b[j] not in WS and b[j] not in DELIM:
            j += 1
        return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), b[i + 1:j]).decode("latin-1")), j
    if ch == b"(":
        s, j = _literal(b, i)
        return bytearray(s), j
    if b[i:i + 2] == b"<<":
        d, j = {}, i + 2
        while True:
            j = _skip(b, j)
            if b[j:j + 2] == b">>" or j >= len(b):
                return d, j + 2
            k, j = value(b, j, refs)
            v, j = value(b, j, refs)
            d[k] = v
    if ch == b"<":
        j = b.index(b">", i)
        h = re.sub(rb"\s", b"", b[i + 1:j])
        return bytearray(bytes.fromhex((h + b"0" * (len(h) % 2)).decode())), j + 1
    if ch == b"[":
        a, j = [], i + 1
        while True:
            j = _skip(b, j)
            if b[j:j + 1] == b"]" or j >= len(b):
                return a, j + 1
            v, j = value(b, j, refs)
            a.append(v)
    m = _NUM.match(b, i)
    if m:
        t = m.group(0)
        if refs and b"." not in t:
            r = _REF.match(b, m.end())
            if r:
                return Ref((int(t), int(r.group(1)))), r.end()
        return (float(t) if b"." in t else int(t)), m.end()
    j = i
    while j < len(b) and b[j] not in WS and b[j] not in DELIM:
        j += 1
    if j == i:                                              # 짝 없는 구분 문자
        return b[i:i + 1], i + 1
    w = b[i:j]
    return {b"true": True, b"false": False, b"null": None}.get(w, w), j


_LEAD = rb"(?>(?:[ \t\r\n\f\x00]+|%[^\r\n]*)*)"         # 낱말 앞 빈칸·주석은 같은 맞추기에서 넘긴다
_BODY = rb"""(?P<num>[+-]?(?:\d+\.?\d*|\.\d+))
|(?P<name>/[^ \t\r\n\f\x00()<>\[\]{}/%]*)
|(?P<lit>\()
|(?P<dopen><<)
|(?P<hex><[^>]*>)
|(?P<aopen>\[)
|(?P<close>\]|>>)
|(?P<kw>[^ \t\r\n\f\x00()<>\[\]{}/%]+)
|(?P<other>.)"""
_TOK = re.compile(_LEAD + rb"(?:" + _BODY + rb")", re.X | re.S)
_KW = {b"true": True, b"false": False, b"null": None}
# 내용 스트림에서 글자와 무관한 명령(선 그림·색·행렬)을 피연산자째 한 번에 건너뛴다 — 숫자만 받는 명령에 한함
_SKIP = (rb"(?P<skip>(?:(?:[+-]?(?:\d+\.?\d*|\.\d+)[ \t\r\n\f\x00]+)*"
         rb"(?:re|rg|RG|cm|sc|SC|f\*|B\*|b\*|W\*|[mlcvyhSsfFBbnWwJjMigGkK])"
         rb"(?=[ \t\r\n\f\x00()<>\[\]{}/%]|$)[ \t\r\n\f\x00]*)+)|")
_TOK_OPS = re.compile(_LEAD + rb"(?:" + _SKIP + _BODY + rb")", re.X | re.S)


def _hex(h):
    try:
        return bytearray(bytes.fromhex(h.decode()))
    except ValueError:                                      # 홀수 자리·자리 사이 빈칸
        h = re.sub(rb"\s", b"", h)
        return bytearray(bytes.fromhex((h + b"0" * (len(h) % 2)).decode()))


def _closed(kind, items):
    """닫힌 배열(aopen)·사전(dopen)의 값."""
    return items if kind == "aopen" else dict(zip(items[0::2], items[1::2]))


def _tokens(b, pos=0, ops=False):
    """b[pos:] 의 값들을 차례로 (값, 다음 위치) — value(b, i, False) 를 이어 부른 것과 같고 빠르다.
    내용 스트림·CMap 처럼 긴 낱말 열에 쓴다. ops: 글자와 무관한 명령을 건너뛴다(내용 스트림 전용)."""
    stack, match = [], (_TOK_OPS if ops else _TOK).match
    while True:
        m = match(b, pos)
        if m is None:                                       # 남은 것은 빈칸·주석뿐
            break
        kind, pos = m.lastgroup, m.end()
        if kind == "skip":
            if not stack:
                continue
            m = _TOK.match(b, m.start(kind))                # 배열·사전 안에서는 건너뛰지 않는다
            kind, pos = m.lastgroup, m.end()
        t = m.group(kind)
        if kind == "num":
            v = float(t) if b"." in t else int(t)
        elif kind == "name":
            v = Name((re.sub(rb"#([0-9A-Fa-f]{2})", lambda x: bytes([int(x.group(1), 16)]), t[1:]) if b"#" in t else t[1:]).decode("latin-1"))
        elif kind == "lit":
            s, pos = _literal(b, m.start(kind))
            v = bytearray(s)
        elif kind == "hex":
            v = _hex(t[1:-1])
        elif kind in ("aopen", "dopen"):
            stack.append((kind, []))
            continue
        elif kind == "close" and stack and (t == b"]") == (stack[-1][0] == "aopen"):
            v = _closed(*stack.pop())
        elif kind == "kw":
            v = _KW.get(t, t)
        else:                                               # 짝 없는 구분 문자는 한 글자 낱말(value() 와 같음)
            v = t[:1]
            pos = m.start(kind) + 1
        if stack:
            stack[-1][1].append(v)
        else:
            yield v, pos
    while stack:                                            # 닫히지 않은 배열·사전은 끝에서 닫는다
        v = _closed(*stack.pop())
        if stack:
            stack[-1][1].append(v)
        else:
            yield v, pos


# ---- 필터 ----

def _predict(data, parms):
    pred = (parms or {}).get("Predictor", 1)
    if pred < 10:
        return data
    cols = (parms.get("Columns", 1) * parms.get("Colors", 1) * parms.get("BitsPerComponent", 8) + 7) // 8
    bpp = max(1, parms.get("Colors", 1) * parms.get("BitsPerComponent", 8) // 8)
    out, prev = bytearray(), bytearray(cols)
    for r in range(0, len(data), cols + 1):
        t, row = data[r], bytearray(data[r + 1:r + 1 + cols])
        for x in range(len(row)):
            a = row[x - bpp] if x >= bpp else 0
            up = prev[x] if x < len(prev) else 0
            c = prev[x - bpp] if x >= bpp else 0
            if t == 1:
                row[x] = (row[x] + a) & 0xFF
            elif t == 2:
                row[x] = (row[x] + up) & 0xFF
            elif t == 3:
                row[x] = (row[x] + (a + up) // 2) & 0xFF
            elif t == 4:
                p = a + up - c
                pa, pb, pc = abs(p - a), abs(p - up), abs(p - c)
                row[x] = (row[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 0xFF
        out += row
        prev = row
    return bytes(out)


def _lzw(data):
    out, table, bits, buf, nbits, prev = bytearray(), [bytes([i]) for i in range(256)] + [b"", b""], 9, 0, 0, None
    for byte in data:
        buf, nbits = (buf << 8) | byte, nbits + 8
        while nbits >= bits:
            code = (buf >> (nbits - bits)) & ((1 << bits) - 1)
            nbits -= bits
            if code == 256:
                table, bits, prev = table[:258], 9, None
                continue
            if code == 257:
                return bytes(out)
            entry = table[code] if code < len(table) else prev + prev[:1]
            out += entry
            if prev is not None:
                table.append(prev + entry[:1])
            prev = entry
            bits = 12 if len(table) >= 2047 else 11 if len(table) >= 1023 else 10 if len(table) >= 511 else 9
    return bytes(out)


def decode(data, filters, parms):
    filters = filters if isinstance(filters, list) else [filters] if filters else []
    parms = parms if isinstance(parms, list) else [parms] * len(filters)
    for f, p in zip(filters, parms):
        if f in ("FlateDecode", "Fl"):
            try:
                data = zlib.decompress(data)
            except zlib.error:
                data = zlib.decompressobj().decompress(data)      # 끝이 잘린 스트림
            data = _predict(data, p)
        elif f in ("ASCIIHexDecode", "AHx"):
            h = re.sub(rb"\s", b"", data).split(b">")[0]
            data = bytes.fromhex((h + b"0" * (len(h) % 2)).decode())
        elif f in ("ASCII85Decode", "A85"):
            data = base64.a85decode(re.sub(rb"\s", b"", data).split(b"~>")[0], adobe=False)
        elif f in ("LZWDecode", "LZW"):
            data = _predict(_lzw(data), p)
        else:
            raise Unsupported(f)
    return data


# ---- 파일 ----

class File:
    def __init__(self, data):
        self.b, self.xref, self.trailer, self._cache = data, {}, {}, {}
        try:
            self._read_xref()
        except (ValueError, IndexError, KeyError, TypeError, zlib.error):
            self.xref, self.trailer = {}, {}
        if not self.trailer.get("Root"):
            self._rebuild()
        self.key = None
        if self.trailer.get("Encrypt") is not None:
            self.key = self._rc4_key()

    def _read_xref(self):
        k = self.b.rindex(b"startxref")
        off, seen = int(self.b[k + 9:k + 40].split()[0]), set()
        while off is not None and off not in seen:
            seen.add(off)
            i = _skip(self.b, off)
            if self.b.startswith(b"xref", i):
                tr = self._xref_table(i + 4)
                if isinstance(tr.get("XRefStm"), int):
                    self._xref_stream(tr["XRefStm"])
            else:
                tr = self._xref_stream(i)
            for key, v in tr.items():
                self.trailer.setdefault(key, v)
            off = tr.get("Prev")

    def _xref_table(self, i):
        while True:
            i = _skip(self.b, i)
            if self.b.startswith(b"trailer", i):
                return value(self.b, i + 7)[0]
            m = re.compile(rb"(\d+)\s+(\d+)").match(self.b, i)
            start, n = int(m.group(1)), int(m.group(2))
            i = _skip(self.b, m.end())
            for k in range(n):
                e = self.b[i:i + 20].split()
                if len(e) >= 3 and e[2] == b"n":
                    self.xref.setdefault(start + k, int(e[0]))
                elif len(e) >= 3:
                    self.xref.setdefault(start + k, None)
                i = _skip(self.b, i + 18)

    def _xref_stream(self, i):
        s = self._at(i)
        d = s.dict
        data = decode(s.raw, d.get("Filter"), d.get("DecodeParms"))
        w = d["W"]
        idx = d.get("Index", [0, d["Size"]])
        pos, size = 0, sum(w)
        for a in range(0, len(idx), 2):
            for k in range(idx[a + 1]):
                row = data[pos:pos + size]
                pos += size
                f = [int.from_bytes(row[sum(w[:j]):sum(w[:j + 1])], "big") for j in range(3)]
                t = f[0] if w[0] else 1
                if t == 1:
                    self.xref.setdefault(idx[a] + k, f[1])
                elif t == 2:
                    self.xref.setdefault(idx[a] + k, (f[1], f[2]))
                else:
                    self.xref.setdefault(idx[a] + k, None)
        return d

    _PAD = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")

    def _rc4_key(self):
        """표준 보안 처리기, 빈 열기 암호, RC4(V1·V2, V4 의 CFM V2)만 — 그 밖(AES)은 읽지 않는다."""
        e = self.get(self.trailer["Encrypt"])
        v, r = e.get("V", 0), e.get("R", 2)
        if e.get("Filter") != "Standard" or v not in (1, 2, 4):
            raise Unsupported("encryption")
        if v == 4 and (self.get(e.get("CF")) or {}).get(e.get("StmF"), {}).get("CFM") != "V2":
            raise Unsupported("aes")
        n = 5 if v == 1 else e.get("Length", 40) // 8
        ids = self.get(self.trailer.get("ID")) or [b""]
        h = hashlib.md5(self._PAD + bytes(e["O"]) + struct.pack("<I", e["P"] & 0xFFFFFFFF) + bytes(self.get(ids[0])))
        if r >= 4 and e.get("EncryptMetadata") is False:
            h.update(b"\xff\xff\xff\xff")
        k = h.digest()
        if r >= 3:
            for _ in range(50):
                k = hashlib.md5(k[:n]).digest()
        return k[:n]

    def decrypt(self, s):
        if self.key is None or s.num is None:
            return s.raw
        num, gen = s.num
        k = hashlib.md5(self.key + struct.pack("<i", num)[:3] + struct.pack("<i", gen)[:2]).digest()[:min(len(self.key) + 5, 16)]
        box, j = list(range(256)), 0
        for i in range(256):
            j = (j + box[i] + k[i % len(k)]) & 0xFF
            box[i], box[j] = box[j], box[i]
        out, i, j = bytearray(len(s.raw)), 0, 0
        for x, byte in enumerate(s.raw):
            i = (i + 1) & 0xFF
            j = (j + box[i]) & 0xFF
            box[i], box[j] = box[j], box[i]
            out[x] = byte ^ box[(box[i] + box[j]) & 0xFF]
        return bytes(out)

    def _rebuild(self):
        """xref 가 깨진 파일 — 「n g obj」 자리를 훑어 다시 만든다."""
        self.xref = {}
        for m in re.finditer(rb"(?<![\d])(\d+)\s+(\d+)\s+obj\b", self.b):
            self.xref[int(m.group(1))] = m.start()
        for m in re.finditer(rb"trailer", self.b):
            t = value(self.b, m.end())[0]
            if isinstance(t, dict):
                self.trailer.update(t)
        if not self.trailer.get("Root"):
            for n in self.xref:
                o = self.obj(n)
                if isinstance(o, dict) and o.get("Type") == "Catalog":
                    self.trailer["Root"] = Ref((n, 0))

    def _at(self, i):
        """i 자리의 「n g obj … endobj」 값."""
        m = re.compile(rb"\s*(\d+)\s+(\d+)\s+obj").match(self.b, i)
        v, j = value(self.b, m.end())
        j = _skip(self.b, j)
        if isinstance(v, dict) and self.b.startswith(b"stream", j):
            j += 6
            j += 2 if self.b[j:j + 2] == b"\r\n" else 1
            n = self.get(v.get("Length"))
            if not isinstance(n, int) or self.b[j + n:j + n + 30].find(b"endstream") < 0:
                n = self.b.index(b"endstream", j) - j
            return Stream(v, self.b[j:j + n], (int(m.group(1)), int(m.group(2))))
        return v

    def obj(self, n):
        if n in self._cache:
            return self._cache[n]
        e = self.xref.get(n)
        self._cache[n] = None
        if isinstance(e, int):
            v = self._at(e)
        elif isinstance(e, tuple):
            st = self.obj(e[0])
            data = decode(self.decrypt(st), st.dict.get("Filter"), st.dict.get("DecodeParms"))
            first, hdr, j = st.dict["First"], [], 0
            for _ in range(st.dict["N"]):
                a, j = value(data, j, False)
                o, j = value(data, j, False)
                hdr.append((a, o))
            v = None
            for a, o in hdr:
                if a == n:
                    v = value(data, first + o)[0]
        else:
            v = None
        self._cache[n] = v
        return v

    def get(self, v):
        while isinstance(v, Ref):
            v = self.obj(v[0])
        return v

    def data(self, s):
        s = self.get(s)
        return decode(self.decrypt(s), self.get(s.dict.get("Filter")), self.get(s.dict.get("DecodeParms"))) if isinstance(s, Stream) else b""

    def pages(self):
        out = []

        def walk(node, res, depth=0):
            node = self.get(node)
            if not isinstance(node, dict) or depth > 64:
                return
            res = node.get("Resources", res)
            if node.get("Type") == "Pages" or "Kids" in node:
                for k in self.get(node.get("Kids")) or []:
                    walk(k, res, depth + 1)
            else:
                out.append((node, res))
        walk(self.get(self.trailer["Root"]).get("Pages"), None)
        return out


# ---- 글꼴 ----

class _ToUnicode:
    """ToUnicode 대응 — bfrange 는 펼치지 않고 물을 때 푼다(큰 범위가 많은 글꼴). 겹치면 나중에 적힌 것이 이긴다."""

    def __init__(self):
        self.one, self.ranges, self.memo, self.k = {}, [], {}, 0

    def add(self, code, u):
        self.k += 1
        self.one[code] = (self.k, u)

    def add_range(self, lo, hi, n, dst):
        self.k += 1
        self.ranges.append((self.k, lo, hi, n, dst))

    def get(self, code):
        if code in self.memo:
            return self.memo[code]
        best = self.one.get(code)
        c, n = code
        for k, lo, hi, n2, dst in self.ranges:
            if n2 != n or not lo <= c <= hi or best and best[0] > k:
                continue
            if isinstance(dst, list):
                d = dst[c - lo] if c - lo < len(dst) else None
                u = bytes(d).decode("utf-16-be", "replace") if isinstance(d, bytearray) else None
            elif isinstance(dst, bytearray) and dst:
                v = int.from_bytes(dst, "big") + c - lo
                u = v.to_bytes(len(dst), "big").decode("utf-16-be", "replace") if v < 1 << 8 * len(dst) else None
            else:
                u = None
            if u is not None:
                best = (k, u)
        self.memo[code] = best and best[1]
        return self.memo[code]


_CMAP_ENDS = (b"endcodespacerange", b"endbfchar", b"endbfrange", b"endcidrange", b"endcidchar")


def _cmap_sections(toks):
    """CMap 낱말 → [(구획 이름, 인자들)] — 「end…」 마다 바로 앞 「begin…」 뒤부터의 낱말."""
    out = []
    for k, t in enumerate(toks):
        if t not in _CMAP_ENDS:
            continue
        j = k - 1
        while j >= 0 and not (isinstance(toks[j], bytes) and toks[j].startswith(b"begin")):
            j -= 1
        out.append((t[3:], toks[j + 1:k]))
    return out


def _cmap_maps(f, s):
    """CMap 스트림(ToUnicode·Encoding) → (codespace [(길이, lo, hi)], {코드: 유니코드}, {코드: CID})."""
    b = f.data(s) if not isinstance(s, (bytes, bytearray)) else bytes(s)
    space, uni, cid = [], _ToUnicode(), {}
    toks = []
    try:
        for v, _ in _tokens(b):
            toks.append(v)
    except (ValueError, IndexError):
        pass
    hexval = lambda x: (int.from_bytes(x, "big"), len(x))
    u16 = lambda x: bytes(x).decode("utf-16-be", "replace")
    for kind, args in _cmap_sections(toks):
        if kind == b"codespacerange":
            for a in range(0, len(args) - 1, 2):
                (lo, n), (hi, _) = hexval(args[a]), hexval(args[a + 1])
                space.append((n, lo, hi))
        elif kind == b"bfchar":
            for a in range(0, len(args) - 1, 2):
                if isinstance(args[a + 1], bytearray):
                    uni.add(hexval(args[a]), u16(args[a + 1]))
        elif kind == b"bfrange":
            for a in range(0, len(args) - 2, 3):
                (lo, n), (hi, _), dst = hexval(args[a]), hexval(args[a + 1]), args[a + 2]
                if hi - lo <= 0xFFFF:
                    uni.add_range(lo, hi, n, dst)
        elif kind == b"cidrange":
            for a in range(0, len(args) - 2, 3):
                (lo, n), (hi, _) = hexval(args[a]), hexval(args[a + 1])
                for c in range(lo, min(hi, lo + 0xFFFF) + 1):
                    cid[(c, n)] = args[a + 2] + c - lo
        elif kind == b"cidchar":
            for a in range(0, len(args) - 1, 2):
                cid[hexval(args[a])] = args[a + 1]
    return space, uni, cid


# 미리 정해진 CMap 의 코드 길이 — 한글 문서에 나오는 것만. 그 밖은 모름(None)
_UCS2 = re.compile(r"Uni.*-UCS2-[HV]$|Uni.*-UTF16-[HV]$")
_EUC = re.compile(r"KSC(ms-UHC|pc)?-EUC|KSCms-UHC|KSC-Johab")


# ---- 단순 글꼴 인코딩 (ToUnicode 가 없을 때) ----

# PDF 표준 인코딩(StandardEncoding) 가운데 ASCII 와 다른 자리
_STANDARD = {0x27: "\u2019", 0x60: "\u2018", 0xA1: "¡", 0xA2: "¢", 0xA3: "£", 0xA4: "⁄", 0xA5: "¥", 0xA6: "ƒ", 0xA7: "§",
             0xA8: "¤", 0xA9: "'", 0xAA: "“", 0xAB: "«", 0xAC: "‹", 0xAD: "›", 0xAE: "ﬁ", 0xAF: "ﬂ", 0xB1: "–", 0xB2: "†",
             0xB3: "‡", 0xB4: "·", 0xB6: "¶", 0xB7: "•", 0xB8: "‚", 0xB9: "„", 0xBA: "”", 0xBB: "»", 0xBC: "…", 0xBD: "‰",
             0xBF: "¿", 0xC1: "`", 0xC2: "´", 0xC3: "ˆ", 0xC4: "˜", 0xC5: "¯", 0xC6: "˘", 0xC7: "˙", 0xC8: "¨", 0xCA: "˚",
             0xCB: "¸", 0xCD: "˝", 0xCE: "˛", 0xCF: "ˇ", 0xD0: "—", 0xE1: "Æ", 0xE3: "ª", 0xE8: "Ł", 0xE9: "Ø", 0xEA: "Œ",
             0xEB: "º", 0xF1: "æ", 0xF5: "ı", 0xF8: "ł", 0xF9: "ø", 0xFA: "œ", 0xFB: "ß"}
# 글리프 이름 → 글자: ASCII 문장부호·숫자 이름(PDF 규격 부록 D)
_GLYPH = {"space": " ", "exclam": "!", "quotedbl": '"', "numbersign": "#", "dollar": "$", "percent": "%", "ampersand": "&",
          "quoteright": "\u2019", "quotesingle": "'", "parenleft": "(", "parenright": ")", "asterisk": "*", "plus": "+",
          "comma": ",", "hyphen": "-", "period": ".", "slash": "/", "colon": ":", "semicolon": ";", "less": "<",
          "equal": "=", "greater": ">", "question": "?", "at": "@", "bracketleft": "[", "backslash": "\\",
          "bracketright": "]", "asciicircum": "^", "underscore": "_", "quoteleft": "\u2018", "grave": "`",
          "braceleft": "{", "bar": "|", "braceright": "}", "asciitilde": "~", "minus": "\u2212", "Euro": "€",
          "nbspace": "\xa0", "sfthyphen": "\xad", "degree": "°", "multiply": "×", "divide": "÷", "copyright": "©",
          "registered": "®", "trademark": "™", "plusminus": "±", "mu": "µ",
          **{n: str(i) for i, n in enumerate("zero one two three four five six seven eight nine".split())}}
_ACCENT = {"acute": "ACUTE", "grave": "GRAVE", "circumflex": "CIRCUMFLEX", "dieresis": "DIAERESIS", "tilde": "TILDE",
           "ring": "RING ABOVE", "cedilla": "CEDILLA", "caron": "CARON", "macron": "MACRON", "breve": "BREVE",
           "ogonek": "OGONEK", "dotaccent": "DOT ABOVE", "hungarumlaut": "DOUBLE ACUTE"}


def _glyph_unicode(name):
    """글리프 이름 → 글자, 모르면 None. 「.접미사」는 떼고 「_」 합자는 이어 붙인다."""
    name = name.split(".", 1)[0]
    if "_" in name:
        parts = [_glyph_unicode(x) for x in name.split("_")]
        return "".join(parts) if all(parts) else None
    if name in _GLYPH:
        return _GLYPH[name]
    if re.fullmatch(r"[A-Za-z]", name):
        return name
    if m := re.fullmatch(r"uni((?:[0-9A-F]{4})+)", name):
        return "".join(chr(int(m[1][i:i + 4], 16)) for i in range(0, len(m[1]), 4))
    if m := re.fullmatch(r"u([0-9A-F]{4,6})", name):
        return chr(int(m[1], 16))
    if m := re.fullmatch(r"([A-Za-z])(" + "|".join(_ACCENT) + ")", name):
        try:
            return unicodedata.lookup(f"LATIN {'CAPITAL' if m[1].isupper() else 'SMALL'} LETTER {m[1].upper()} WITH {_ACCENT[m[2]]}")
        except KeyError:
            return None
    return _NAME_TO_CHAR.get(name)


# 표준 인코딩 위쪽 자리의 글리프 이름(Differences 에서 같은 이름을 쓸 때)
_STANDARD_NAMES = {"¡": "exclamdown", "¢": "cent", "£": "sterling", "⁄": "fraction", "¥": "yen", "ƒ": "florin",
                   "§": "section", "¤": "currency", "“": "quotedblleft", "«": "guillemotleft", "‹": "guilsinglleft",
                   "›": "guilsinglright", "ﬁ": "fi", "ﬂ": "fl", "–": "endash", "†": "dagger", "‡": "daggerdbl",
                   "·": "periodcentered", "¶": "paragraph", "•": "bullet", "‚": "quotesinglbase", "„": "quotedblbase",
                   "”": "quotedblright", "»": "guillemotright", "…": "ellipsis", "‰": "perthousand",
                   "¿": "questiondown", "´": "acute", "ˆ": "circumflex", "˜": "tilde", "¯": "macron", "˘": "breve",
                   "˙": "dotaccent", "¨": "dieresis", "˚": "ring", "¸": "cedilla", "˝": "hungarumlaut", "˛": "ogonek",
                   "ˇ": "caron", "—": "emdash", "Æ": "AE", "ª": "ordfeminine", "Ł": "Lslash", "Ø": "Oslash",
                   "Œ": "OE", "º": "ordmasculine", "æ": "ae", "ı": "dotlessi", "ł": "lslash", "ø": "oslash",
                   "œ": "oe", "ß": "germandbls"}
_NAME_TO_CHAR = {n: u for u, n in _STANDARD_NAMES.items()}


def _base_table(name):
    """기본 인코딩 이름 → 256칸 글자 표. WinAnsi 는 cp1252, MacRoman 은 mac_roman, 그 밖은 표준 인코딩."""
    codec = {"WinAnsiEncoding": "cp1252", "MacRomanEncoding": "mac_roman"}.get(name)
    out = []
    for c in range(256):
        if codec:
            try:
                u = bytes([c]).decode(codec)
            except UnicodeDecodeError:
                u = None
        else:
            u = _STANDARD.get(c, chr(c) if 0x20 <= c < 0x7F else None)
        out.append(u if u is None or u.isprintable() or u == " " else None)
    return out


def _diff_char(name):
    """Differences 글리프 이름 → 글자. 모르는 이름, 제어 글자·대리 단위로 풀리는 이름은 None."""
    try:
        u = _glyph_unicode(name)
    except ValueError:                                  # 유니코드 범위 밖 이름(u110000 등)은 그 글자만 모름
        return None
    return u if u and not any(unicodedata.category(ch) in ("Cc", "Cs") for ch in u) else None


def _simple_encoding(f, d, enc):
    """단순 글꼴의 코드 → 글자 256칸. 기호 글꼴(Symbol·ZapfDingbats·기호 표시)의 내장 인코딩은 모름(None)."""
    flags = f.get((f.get(d.get("FontDescriptor")) or {}).get("Flags")) or 0
    base = re.sub(r"^[A-Z]{6}\+", "", str(f.get(d.get("BaseFont")) or ""))
    builtin_symbol = base in ("Symbol", "ZapfDingbats") or flags & 4 and not flags & 32
    if isinstance(enc, dict):
        name = f.get(enc.get("BaseEncoding"))
        table = [None] * 256 if name is None and builtin_symbol else _base_table(name)
        code = 0
        for x in f.get(enc.get("Differences")) or []:
            x = f.get(x)
            if isinstance(x, int):
                code = x
            elif isinstance(x, Name):
                if 0 <= code < 256:
                    table[code] = _diff_char(x)
                code += 1
        return table
    if isinstance(enc, str):
        return _base_table(enc)
    return [None] * 256 if builtin_symbol else _base_table(None)


_STD14 = {"Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique", "Helvetica", "Helvetica-Bold",
          "Helvetica-Oblique", "Helvetica-BoldOblique", "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"}


def _std14(d):
    """폭 표 없이 쓴 기본 14 글꼴 이름(글자 글꼴만), 아니면 None."""
    name = str(d.get("BaseFont") or "")
    return name if name in _STD14 else None


@functools.lru_cache(maxsize=None)
def _std_width(name, u):
    """기본 14 글꼴의 글자 폭(글자 공간 단위) — pdfium 이 가진 같은 글꼴의 폭 표를 쓴다.
    pdfium 은 이 글꼴을 WinAnsi 로 읽어 그 밖 글자에는 기본 폭을 돌려주므로, cp1252 로 안 되는 글자는 모름(None)."""
    try:
        u.encode("cp1252")
    except UnicodeEncodeError:
        return None
    import ctypes
    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    doc = _std_width.__dict__.setdefault("doc", pdfium.PdfDocument.new())
    font = R.FPDFText_LoadStandardFont(doc.raw, name.encode())
    w = ctypes.c_float()
    ok = font and R.FPDFFont_GetGlyphWidth(font, ord(u), ctypes.c_float(1000.0), ctypes.byref(w))
    return w.value / 1000 if ok and w.value > 0 else None


class Font:
    """글자 코드 나누기·유니코드·폭. width(code) 는 글자 공간 단위(글꼴 크기 1, 가로)."""

    def __init__(self, f, d):
        d = f.get(d) or {}
        self.type0 = d.get("Subtype") == "Type0"
        self.ok, self.vertical = True, False
        self.space, self.cid, self.identity = [], {}, False
        enc = f.get(d.get("Encoding"))
        if self.type0:
            if isinstance(enc, Stream):
                self.space, _, self.cid = _cmap_maps(f, enc)
                self.identity = False
                if not self.space:
                    self.ok = False
            elif enc in ("Identity-H", "Identity-V") or (enc and _UCS2.search(enc)):
                self.space, self.identity = [(2, 0, 0xFFFF)], enc.startswith("Identity")
                self.vertical = enc.endswith("-V")
            elif enc and _EUC.search(enc):
                self.space, self.identity = [(1, 0, 0x80), (2, 0x8141, 0xFEFE)], False
                self.vertical = enc.endswith("-V")
            else:
                self.ok = False
            desc = f.get((f.get(d.get("DescendantFonts")) or [None])[0]) or {}
            self.dw = f.get(desc.get("DW", 1000))
            self.w = {}
            w = f.get(desc.get("W")) or []
            k = 0
            while k < len(w):
                a, b = f.get(w[k]), f.get(w[k + 1]) if k + 1 < len(w) else None
                if isinstance(b, list):
                    for j, x in enumerate(b):
                        self.w[a + j] = f.get(x)
                    k += 2
                else:
                    for c in range(a, min(b, a + 0xFFFF) + 1):
                        self.w[c] = f.get(w[k + 2])
                    k += 3
            self.scale = 0.001
        else:
            self.space = [(1, 0, 0xFF)]
            fc = f.get(d.get("FirstChar", 0)) or 0
            self.w = {fc + j: f.get(x) for j, x in enumerate(f.get(d.get("Widths")) or [])}
            self.dw = (f.get(f.get(d.get("FontDescriptor")) or {}).get("MissingWidth") if d.get("FontDescriptor") else None) or 0
            fm = f.get(d.get("FontMatrix"))
            self.scale = f.get(fm[0]) if d.get("Subtype") == "Type3" and fm else 0.001
            self.enc = _simple_encoding(f, d, enc)
            self.std = _std14(d) if not self.w else None
            if not self.w and not self.std:
                self.ok = False                        # 폭을 알 길이 없는 글꼴
        tu = d.get("ToUnicode")
        self.uni = _cmap_maps(f, f.get(tu))[1] if isinstance(f.get(tu), Stream) else _ToUnicode()

    def codes(self, s):
        out, i = [], 0
        while i < len(s):
            for n, lo, hi in sorted(self.space):
                if i + n <= len(s) and lo <= int.from_bytes(s[i:i + n], "big") <= hi:
                    out.append((int.from_bytes(s[i:i + n], "big"), n))
                    i += n
                    break
            else:
                out.append((s[i], 1))
                i += 1
        return out

    def unicode(self, code):
        u = self.uni.get(code)
        if u is not None:
            return u
        if not self.type0:
            return self.enc[code[0]] if code[0] < 256 and self.enc[code[0]] is not None else " " if code[0] == 32 else None
        return None

    def width(self, code):
        if self.type0:
            c = code[0] if self.identity else self.cid.get(code)
            if c is None:
                return None
            w = self.w.get(c, self.dw)
        elif self.std:
            u = self.unicode(code)
            return _std_width(self.std, u) if u and len(u) == 1 else None
        else:
            w = self.w.get(code[0], self.dw)
        return None if w is None else w * self.scale


# ---- 내용 스트림 ----

def _ops(b, inline=False):
    """내용 스트림 → (연산자, 피연산자 목록). 인라인 그림(BI … ID … EI)은 건너뛰거나, inline 이면 (b"BI", [사전, 자료]) 로 낸다."""
    args, i, n = [], 0, len(b)
    while i < n:
        for v, i in _tokens(b, i, True):
            if not isinstance(v, bytes):
                args.append(v)
                continue
            if v != b"BI":
                yield v, args
                args = []
                continue
            k = b.find(b"ID", i)
            e = _image_end(b, k + 3) if k >= 0 else n
            if inline and k >= 0:
                a = [x for x, _ in _tokens(b[i:k])]
                yield v, [dict(zip(a[0::2], a[1::2])), b[k + 3:e]]
            i = e
            args = []
            break                                       # 그림 자료 뒤에서 낱말 읽기를 다시 시작
        else:
            return


_EI = re.compile(rb"\sEI(?=[\s]|$)")
_TEXTY = re.compile(rb"[\x20-\x7e\t\r\n\f]*")


def _image_end(b, i):
    """인라인 그림 자료 뒤 EI 끝 위치. 압축 자료 안에도 「 EI 」 꼴이 나올 수 있어,
    뒤 32바이트가 내용 스트림 글(인쇄 가능한 ASCII·빈칸)인 첫 EI 를 고른다. 문자열 안 바이트는 무엇이든 될 수 있어
    첫 ( 나 < 앞까지만 본다."""
    for m in _EI.finditer(b, i):
        tail = re.split(rb"[(<]", b[m.end():m.end() + 32], maxsplit=1)[0]
        if _TEXTY.fullmatch(tail):
            return m.end()
    return len(b)


class Show:
    """글자 출력 명령 하나: items = [(유니코드 | None, 앞 간격, 진행 폭 | None)] (글자 공간 단위 × 글꼴 크기, 가로 배율 포함)."""
    __slots__ = ("items", "font_ok", "vertical", "size")

    def __init__(self, items, font_ok, vertical, size):
        self.items, self.font_ok, self.vertical, self.size = items, font_ok, vertical, size


def _resource(f, res, kind, name):
    """자원 사전 res 의 kind(Font·XObject) 아래 name 값(참조 그대로), 없으면 None."""
    return (f.get((f.get(res) or {}).get(kind)) or {}).get(name)


def _form(f, res, name, depth):
    """Do 명령이 부른 XObject 가 폼이면 (내용, 자원), 아니면 None. 폼 안 깊이는 8 까지."""
    xo = f.get(_resource(f, res, "XObject", name)) if depth < 8 else None
    if isinstance(xo, Stream) and xo.dict.get("Subtype") == "Form":
        return f.data(xo), xo.dict.get("Resources", res)
    return None


def _contents(f, node):
    """쪽 내용 스트림(여럿이면 줄바꿈으로 이어 붙임)."""
    contents = f.get(node.get("Contents"))
    parts = contents if isinstance(contents, list) else [contents]
    return b"\n".join(f.data(p) for p in parts if p is not None)


def _show_font(f, res, name):
    """Tf 가 고른 글꼴(Font), 없거나 못 읽으면 None. 같은 글꼴 개체는 쪽이 달라도 한 번만 푼다."""
    fd = _resource(f, res, "Font", name)
    if fd is None:
        return None
    fonts = f.__dict__.setdefault("_fonts", {})
    key = fd if isinstance(fd, Ref) else id(fd)     # 직접 적힌 사전은 File 객체 캐시가 붙잡고 있어 id 가 겹치지 않는다
    if key not in fonts:
        try:
            fonts[key] = Font(f, fd)
        except (Unsupported, ValueError, KeyError, IndexError, TypeError, AttributeError, zlib.error):
            fonts[key] = None
    return fonts[key]


def _show(parts, st):
    """글자 출력 명령의 문자열·간격 parts 를 글꼴 상태 st 로 풀어 Show 로. 빈 문자열뿐이면 None(pdfium 은 개체를 만들지 않는다)."""
    if not any(isinstance(p, bytearray) and p for p in parts):
        return None
    fn, size, th = st["font"], st["size"], st["th"]
    items, gap = [], 0.0
    for p in parts:
        if isinstance(p, (int, float)):
            gap -= p / 1000 * size * th
        if not isinstance(p, bytearray):
            continue
        for code in (fn.codes(bytes(p)) if fn else [(x, 1) for x in p]):
            w = fn.width(code) if fn else None
            u = fn.unicode(code) if fn else None
            adv = None if w is None else (w * size + st["tc"] + (st["tw"] if code == (32, 1) else 0)) * th
            items.append((u, gap, adv))
            gap = 0.0
    return Show(items, bool(fn and fn.ok), bool(fn and fn.vertical), size)


def _text_state(st, op, a, f, res):
    """글꼴 상태 명령(Tf Tc Tw Tz)이면 st 를 고치고 참."""
    if op == b"Tf" and len(a) >= 2:
        st["font"], st["size"] = _show_font(f, res, a[0]), float(a[1]) if isinstance(a[1], (int, float)) else 0.0
    elif op == b"Tc" and a:
        st["tc"] = float(a[-1])
    elif op == b"Tw" and a:
        st["tw"] = float(a[-1])
    elif op == b"Tz" and a:
        st["th"] = float(a[-1]) / 100
    else:
        return False
    return True


def _shown_parts(st, op, a):
    """글자 출력 명령(Tj ' " TJ)이 찍는 parts, 아니면 None. " 는 낱말·글자 간격도 바꾼다."""
    if op == b'"' and len(a) >= 3:
        st["tw"], st["tc"] = float(a[0]), float(a[1])
        return [a[2]]
    if op in (b"Tj", b"'") and a:
        return [a[-1]]
    if op == b"TJ" and a and isinstance(a[-1], list):
        return a[-1]
    return None


def shows(f, page):
    """쪽의 빈 문자열이 아닌 글자 출력 명령을 찍은 차례(폼 재귀)대로 [Show]."""
    node, res = page
    out = []

    def run(data, res, depth):
        st, stack = {"font": None, "size": 0.0, "tc": 0.0, "tw": 0.0, "th": 1.0}, []
        for op, a in _ops(data):
            if op == b"q":
                stack.append(dict(st))
            elif op == b"Q" and stack:
                st = stack.pop()
            elif _text_state(st, op, a, f, res):
                pass
            elif (parts := _shown_parts(st, op, a)) is not None:
                sh = _show(parts, st)
                if sh is not None:
                    out.append(sh)
            elif op == b"Do" and a and (form := _form(f, res, a[0], depth)):
                run(*form, depth + 1)

    run(_contents(f, node), res, 0)
    return out


_NOT_PIXELS = {"Length", "Name", "Type", "Metadata", "Interpolate", "Intent", "ID", "StructParent", "OPI", "Alternates"}   # 화소와 무관한 열쇠


def _sig(f, v, h, depth=0):
    """값 v 의 내용을 해시 h 에 넣는다 — 참조는 풀고, 스트림은 풀어 낸 자료째(풀지 못하는 필터는 암호만 푼 자료와 필터),
    화소와 무관한 열쇠는 뺀다. 그려 낸 화소가 같은 다른 개체(이름만 다른 그림, 압축만 다른 그림 등)는 같은 값."""
    v = f.get(v)
    if depth > 6:
        return
    skip = _NOT_PIXELS
    if isinstance(v, Stream):
        try:
            data, skip = f.data(v), _NOT_PIXELS | {"Filter", "DecodeParms"}
        except Exception:                               # DCT 등 풀지 못하는 필터
            data = f.decrypt(v)
        h.update(b"S%d:" % len(data) + data)
        v = v.dict
    if isinstance(v, dict):
        for k in sorted(set(v) - skip):
            h.update(b"/" + k.encode("latin-1"))
            _sig(f, v[k], h, depth + 1)
    elif isinstance(v, list):
        h.update(b"[%d" % len(v))
        for x in v:
            _sig(f, x, h, depth + 1)
    else:
        h.update(repr(v).encode("latin-1", "replace"))


def images(f, page):
    """쪽에 그림을 찍은 명령(Do·인라인 BI, 폼 재귀)을 찍은 차례대로 [{width, height, mask, smask, maskkey}].
    pdfium 은 이 명령마다 그림 개체를 하나씩 만든다. mask: 그림 마스크(ImageMask), smask: SMask·Mask 스트림의 (가로, 세로)|None,
    maskkey: SMask·Mask 내용 해시 (pdfium 은 그림 마스크를 내주지 않는다)."""
    node, res = page
    out = []

    def dims(d):
        get = lambda *ks: next((f.get(d[k]) for k in ks if d.get(k) is not None), 0)
        return get("Width", "W"), get("Height", "H")

    def add(d):
        sm = next((s for s in (f.get(d.get("SMask")), f.get(d.get("Mask"))) if isinstance(s, Stream)), None)
        h = hashlib.sha1()
        _sig(f, [d.get("SMask"), d.get("Mask")], h)
        out.append({"width": dims(d)[0], "height": dims(d)[1], "mask": bool(f.get(d.get("ImageMask", d.get("IM")))),
                    "smask": dims(sm.dict) if sm else None, "maskkey": h.hexdigest()})

    def run(data, res, depth):
        for op, a in _ops(data, inline=True):
            if op == b"BI":
                add(a[0])
            elif op == b"Do" and a and depth < 8:
                xo = f.get(_resource(f, res, "XObject", a[0]))
                if not isinstance(xo, Stream):
                    continue
                if xo.dict.get("Subtype") == "Form":
                    run(f.data(xo), xo.dict.get("Resources", res), depth + 1)
                elif xo.dict.get("Subtype") == "Image":
                    add(xo.dict)

    run(_contents(f, node), res, 0)
    return out


def _page(f, n):
    """쪽 n 의 (쪽 사전, 자원). 쪽 목록은 파일마다 한 번 읽는다."""
    if "_pages" not in f.__dict__:
        f._pages = f.pages()
    return f._pages[n]


def page_images(f, n):
    """쪽 n 의 그림 찍은 명령 목록(images), 못 읽으면 None."""
    try:
        return images(f, _page(f, n))
    except Exception:                                   # 읽지 못하는 쪽은 pdfium 결과만 쓴다
        return None


def open_file(src):
    """경로나 bytes → File, 못 읽으면 None."""
    try:
        data = src if isinstance(src, (bytes, bytearray)) else open(src, "rb").read()
        return File(bytes(data))
    except Exception:                                   # 읽지 못하는 파일은 pdfium 결과만 쓴다
        return None


@functools.lru_cache(maxsize=8)
def _open_cached(path, mtime, size):
    return open_file(path)


def open_path(path):
    """경로 → File(읽은 쪽 결과째). 같은 파일을 여러 번 여는 호출부(문항마다 다시 여는 단계)를 위해 최근 파일 몇 개를 기억한다.
    파일이 바뀌면(수정 시각·크기) 다시 읽는다."""
    if not isinstance(path, (str, os.PathLike)):
        return open_file(path)                          # bytes 로 연 문서
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return _open_cached(os.path.abspath(path), st.st_mtime_ns, st.st_size)


def page_shows(f, n):
    """쪽 n 의 글자 출력 명령 목록, 못 읽으면 None."""
    done = f.__dict__.setdefault("_shows", {})        # 같은 쪽을 여러 번 묻는다(쪽 글자 캐시가 마지막 쪽 하나뿐)
    if n in done:
        return done[n]
    try:
        done[n] = shows(f, _page(f, n))
    except Exception:                                   # 읽지 못하는 쪽은 pdfium 결과만 쓴다
        done[n] = None
    return done[n]

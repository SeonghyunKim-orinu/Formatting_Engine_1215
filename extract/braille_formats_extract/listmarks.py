"""자동 글머리·번호 복원 — 글자가 본문에 없고 정의로만 있는 목록 기호·번호를 문단 앞 글로 (지침 2장 3절 5-2:
기호는 원본대로). HWPX·HWP 는 OWPML 서식(^N), DOCX 는 Word 서식(%N). 두 서식은 문법·빈 서식·
정의 없는 수준 처리가 달라 따로 두고, 기호 대체와 수준별 번호 세기만 함께 쓴다."""
import re
import unicodedata

from .notes import HWPX_FMT, note_number
from .glyphs import depua


def bullet_mark(text) -> str:
    """글머리 정의 글(기호 글꼴 코드를 푼 글) → 기호 + 빈칸. 그림 글머리·정체 미확인 기호(사설 영역)는 일반 글머리표로."""
    ch = text[:1]
    return (ch if ch and unicodedata.category(ch) != "Co" else "•") + " "


def count_level(cnt, lv, start):
    """수준 lv 번호를 하나 올린다(처음이면 start). 상위 번호가 바뀌면 하위는 처음부터."""
    cnt[lv] = cnt.get(lv, start - 1) + 1
    for k in [k for k in cnt if k > lv]:
        del cnt[k]


def owpml_marker(lists, ppr) -> str:
    """HWPX·HWP 문단 속성 id → 문단 앞에 붙일 글머리·번호 글(뒤 공백 포함). 해당 없으면 ''.
    lists: {"paras": {id: (종류, idRef, 수준0)}, "bullets": {id: 문자}, "nums": {id: {수준1: (형식, 서식글, 시작)}},
    "count": {}}"""
    spec = (lists or {}).get("paras", {}).get(ppr)
    if not spec:
        return ""
    kind, ref, lv = spec
    if kind == "BULLET":
        return bullet_mark(depua(lists["bullets"].get(ref, "")))   # 한컴 글머리 — 글꼴 없이 푼다
    levels = lists["nums"].get(ref, {})
    lv1 = lv + 1                                   # heading level 은 0 기준, paraHead 는 1 기준
    cnt = lists["count"].setdefault(ref, {})
    count_level(cnt, lv1, levels.get(lv1, ("", "", 1))[2])
    # 정의에 없는 수준만 기본 서식. 빈 paraHead 는 번호를 보이지 않는 서식이다 — 기본 번호를
    # 채우면 손으로 쓴 번호와 겹친다(개요 「1. 사업목적」 → 「1. 1. 사업목적」)
    fmt_txt = depua(levels[lv1][1]) if lv1 in levels else f"^{lv1}."

    def num(m):
        c = m.group(1)
        # ^1~^9 수준 번호, ^: 는 10수준(한글 서식 코드), ^N 은 이 수준 번호
        k = lv1 if c in "Nn" else 10 if c == ":" else int(c)
        f, _, st = levels.get(k, ("DIGIT", "", 1))
        return note_number(cnt.get(k, st), HWPX_FMT.get(f, "decimal"))
    out = re.sub(r"\^([1-9:Nn])", num, fmt_txt)
    # 번호 코드가 아닌 ^ 는 서식 표지일 뿐 글자가 아니다 (「^  □」 → 「□」)
    out = " ".join(out.replace("^", " ").split())
    return out + " " if out else ""


def outline_number(lists, sec, lv1):
    """개요 문단 → (번호를 셀 목록 id 또는 None, 제목 여부). HWPX·HWP 공용.

    개요 번호는 구역의 개요 번호 모양(sec: 번호 정의 id, "0" 이면 없음)에서 온다. 셈은 문단 번호와
    따로 하도록 목록 id 를 "o"+sec 로 둔다. 번호 코드 없는 개요 모양(「❍」)은 글머리다 —
    개요 문단을 목록 서식으로 쓴 문서. 번호 개요만 제목."""
    if sec == "0":
        return None, True
    ref = "o" + sec
    lists["nums"].setdefault(ref, lists["nums"].get(sec, {}))
    fmt = lists["nums"][ref].get(lv1, ("", "", 1))[1]
    return ref, not fmt or bool(re.search(r"\^[1-9:Nn]", fmt))


def word_marker(numbering, key, counters) -> str:
    """DOCX (numId, ilvl) → 문단 앞에 붙일 글머리·번호 글(뒤 빈칸 포함). 없으면 ''.

    번호는 목록(numId)마다 수준별로 센다. 상위 수준 번호가 바뀌면 하위는 처음부터
    (한 카운터를 모든 자리에 넣으면 「2.2 · 3.3 · 11.11」이 나온다).
    %1~%9 는 그 수준의 번호를 그 수준 서식(note_number: 로마·영문자·원문자·가나다 등)으로.
    OWPML 과 달리 빈 lvlText 는 기본 번호(「1.」)를, 정의 없는 수준은 글머리를 낸다."""
    fmt, text, start = numbering.get(key, ("bullet", "", 1))
    if fmt == "bullet":
        return bullet_mark(text)
    nid, ilvl = key
    lv = int(ilvl or 0)
    cnt = counters.setdefault(nid, {})
    count_level(cnt, lv, start)

    def num(m):
        k = int(m.group(1)) - 1                # %1 = 0수준
        f, _, st = numbering.get((nid, str(k)), ("decimal", "", 1))
        return "" if f == "none" else note_number(cnt.get(k, st), f)
    out = re.sub(r"%([1-9])", num, text) if "%" in text else ("" if fmt == "none" else note_number(cnt[lv], fmt) + ".")
    out = out.strip()
    return out + " " if out else ""


__all__ = ["bullet_mark", "count_level", "owpml_marker", "outline_number", "word_marker"]

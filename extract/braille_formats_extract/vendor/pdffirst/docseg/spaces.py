"""kordoc 글 띄어쓰기 보정 — PDF 글자층에 빈칸 글자가 있고 화면에도 띄어 보이는데 kordoc 글에 빈칸이 없으면 빈칸을 넣는다.
자간을 좁힌 글(글자 사이가 겹침)은 낱말 사이도 좁아 kordoc 이 빈칸을 빼기 쉽다. 빈칸을 빼는 일은 하지 않는다."""
import difflib
import statistics

from .marks import splice
from .pagefacts import char_lines

def runs(page, r):
    """칸 r 에 든 PDF 줄 조각 [(글자들)] — 가운데가 칸 안(1pt 여유)인 글자, 빈칸은 칸 안 두 글자 사이에 있을 때만."""
    inside = lambda c: r[0] - 1 <= (c[1][0] + c[1][2]) / 2 <= r[2] + 1 and r[1] - 1 <= (c[1][1] + c[1][3]) / 2 <= r[3] + 1
    out = []
    for full in char_lines(page):
        cs, pend = [], []
        for c in full:
            if not c[0].strip():
                pend.append(c)
            elif inside(c):
                cs += (pend if cs else []) + [c]
                pend = []
            else:
                pend = []
                if cs:
                    out.append(cs)
                    cs = []
        if cs:
            out.append(cs)
    return out


def gaps(cs):
    """조각의 빈칸 아닌 글자들 [글자]와 글자마다 「앞에 화면상 띄어 보이는 빈칸 글자가 있다」 표시.
    띄어 보임 = 빈칸을 사이에 둔 두 글자 간격이 줄 안 낱말 속 글자 간격(가운데값)보다 글자 크기 0.1배 넘게 넓다.
    균등 배분(한 낱말의 글자를 벌려 쓴 이름표)은 표시하지 않는다 — kordoc 처럼 붙여 쓴다."""
    inner = [b[1][0] - a[1][2] for a, b in zip(cs, cs[1:]) if a[0].strip() and b[0].strip()]
    med = statistics.median(inner) if inner else 0.0
    chars, apart, spc, prev, sp = [], [], [], None, False        # 글자, 띄어 보임(빈칸 글자 없이 벌어진 표 칸 사이 등 포함), 빈칸 글자 유무
    for c, bb, sz, _ in cs:
        if not c.strip():
            sp = True
            continue
        chars.append(c)
        apart.append(prev is not None and (bb[0] - prev[2]) - med >= 0.1 * sz)
        spc.append(sp and prev is not None)
        prev, sp = bb, False
    wide = [a and s for a, s in zip(apart, spc)]
    # 균등 배분(근거 밖 판단): 한글 한 글자 낱말이 둘 이상 잇달면 빈칸 글자로 글자를 벌린 이름표(「사 업 명」「< 목 차 >」「( 공 란 )」)라
    # 사이 표시를 지운다. 낱말은 빈칸·띄어 보임·글자↔기호 바뀜에서 끊고, 기호 낱말은 잇달음을 끊지 않고 함께 붙으며 로마자·숫자 낱말은 끊는다
    kind = lambda ch: 1 if "가" <= ch <= "힣" else 2 if ch.isascii() and ch.isalnum() else 0   # 낱말 글자 수 셈: 한글 음절 1, 로마자·숫자는 끊김(2), 그 밖(ㅇ ③ ˑ 등) 기호 0
    starts = [i for i in range(len(chars)) if i == 0 or apart[i] or spc[i] or bool(kind(chars[i])) != bool(kind(chars[i - 1]))]
    n = [sum(kind(ch) for ch in chars[a:b]) for a, b in zip(starts, starts[1:] + [len(chars)])]
    j = 0
    while j < len(starts):
        k = j
        while k + 1 < len(starts) and n[j] <= 1 and n[k + 1] <= 1:
            k += 1
        if sum(1 for m in range(j, k + 1) if n[m] == 1) >= 2:
            for m in range(j + 1, k + 1):
                wide[starts[m]] = False
        j = k + 1
    return chars, wide


def respace(page, r, kt, ul=(), links=()):
    """kordoc 글 kt(와 밑줄·링크 자리)에 PDF 빈칸 자리를 더한 (글, 밑줄, 링크).
    PDF 글자와 kordoc 글은 빈칸을 뺀 글자열을 맞대고, 맞은 덩어리 안에서 kordoc 이 붙여 쓴 두 글자 사이만 본다."""
    ul, links = [list(u) for u in ul], list(links)
    chars, wide = [], []
    for cs in runs(page, r):
        c, w = gaps(cs)
        chars += c
        wide += w                                # 조각 첫 글자는 표시가 없다(줄 꺾임 자리는 보지 않는다)
    if not any(wide):
        return kt, ul, links
    kpos = [i for i, ch in enumerate(kt) if not ch.isspace()]
    sm = difflib.SequenceMatcher(None, "".join(kt[i] for i in kpos), "".join(chars), autojunk=False)
    at = [kpos[a + k] for a, b, n in sm.get_matching_blocks() for k in range(1, n)
          if wide[b + k] and kpos[a + k] == kpos[a + k - 1] + 1]
    for p in reversed(at):
        kt, ul, links = splice(kt, ul, links, p, p, " ")
    return kt, ul, links

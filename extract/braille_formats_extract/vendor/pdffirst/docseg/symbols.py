"""기호 글꼴 글자 되살리기 — PDF 글자층이 Wingdings 글리프를 사설 영역 코드(U+F021~F0FF)로 내면 kordoc 기호 표를 타지
못해 그대로 남는다(「」→ ❍ 자리). 쪽 글자층에서 그 코드를 찍은 글꼴이 Wingdings 이면 표로 바꾼다.
Wingdings 2·3·Webdings 는 다른 코드표라 건드리지 않는다.

대응표 출처: kordoc src/shared/symbol-fonts.ts (MIT, Wingdings 0x21~0xFF → 유니코드). 두 자리는 아래에서 모양대로 고친다."""
import re

from .pagefacts import textblocks

WINGDINGS = [
    "🖉", "✂", "✁", "👓", "🕭", "🕮", "🕯", "🕿", "✆", "🖂", "🖃", "📪", "📫", "📬", "📭", "📁",
    "📂", "📄", "🗏", "🗐", "🗄", "⌛", "🖮", "🖰", "🖲", "🖳", "🖴", "🖫", "🖬", "✇", "✍", "🖎",
    "✌", "👌", "👍", "👎", "☜", "☞", "☝", "☟", "🖐", "☺", "😐", "☹", "💣", "☠", "🏳", "🏱",
    "✈", "☼", "💧", "❄", "🕆", "✞", "🕈", "✠", "✡", "☪", "☯", "ॐ", "☸", "♈", "♉", "♊",
    "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓", "🙰", "🙵", "●", "○", "■", "□", "□",
    "❑", "❒", "⬧", "⧫", "◆", "❖", "⬥", "⌧", "⮹", "⌘", "🏵", "🏶", "🙶", "🙷", "", "⓪",
    "①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩", "⓿", "❶", "❷", "❸", "❹", "❺",
    "❻", "❼", "❽", "❾", "❿", "🙢", "🙠", "🙡", "🙣", "🙞", "🙜", "🙝", "🙟", "·", "•", "▪",
    "⚪", "○", "◯", "◉", "◎", "🔿", "▪", "◻", "🟂", "✦", "★", "✶", "✴", "✹", "✵", "⯐",
    "⌖", "⟡", "⌑", "⯑", "✪", "✰", "🕐", "🕑", "🕒", "🕓", "🕔", "🕕", "🕖", "🕗", "🕘", "🕙",
    "🕚", "🕛", "⮰", "⮱", "⮲", "⮳", "⮴", "⮵", "⮶", "⮷", "🙪", "🙫", "🙕", "🙔", "🙗", "🙖",
    "🙐", "🙑", "🙒", "🙓", "⌫", "⌦", "⮘", "⮚", "⮙", "⮛", "⮈", "⮊", "⮉", "⮋", "←", "→",
    "↑", "↓", "↖", "↗", "↙", "↘", "⬅", "➔", "⬆", "⬇", "⬉", "⬈", "⬋", "⬊", "⇦", "⇨",
    "⇧", "⇩", "⬄", "⇳", "⬀", "⬁", "⬃", "⬂", "🢬", "🢭", "✗", "✔", "☒", "☑", "",
]
# kordoc 표에서 모양과 다르게 줄인 두 자리 — 보이는 모양대로(기본 다국어 평면 글자): 0x2A 봉투 ✉, 0x6D 그림자 원 ❍
WINGDINGS[0x2A - 0x21], WINGDINGS[0x6D - 0x21] = "✉", "❍"
WING_FONT = re.compile(r"wingdings(?![\s-]*[23])", re.I)


# 한컴 자체 사설 영역(U+F0000대) — kordoc src/shared/pua.ts (MIT) 의 번호 글리프 규칙과 한컴 PDF 대조로 확정된 표.
# kordoc 은 hwp·hwpx 읽기에서만 쓰고 PDF 경로에서는 쓰지 않아 글자층 코드가 그대로 남는다(「󰊴」 = 네모 안 4).
HANCOM = {0xF003B: "↓", 0xF02EF: "·", 0xF0854: "『", 0xF0855: "』", 0xF00DA: "[예]", 0xF080F: "━", 0xF0827: "■",
          0xF03C5: "□", 0xF012B: "(인)", 0xF00E1: "(인)", 0xF02FC: "►", 0xF031C: "■", 0xF03A0: "↵", 0xF0090: "✺",
          0xF02EC: "◇", 0xF02FB: "▸", 0xF03A7: "⊟", 0xF03A8: "⊞", 0xF03DA: "□", 0xF03FF: "□", 0xF0806: "┌",
          0xF0807: "┬", 0xF0808: "┐", 0xF080C: "└", 0xF080E: "┘", 0xF0810: "│", 0xF081C: "┈", 0xF0832: "═", 0xF0848: "━",
          0xF03EF: "한", 0xF03F0: "글", 0xF03F1: "과", 0xF03F2: "컴", 0xF03F3: "퓨", 0xF03F4: "터"}
# 『』: kordoc 표는 《》이나 한컴 바탕 계열 PDF 는 겹낫표로 그린다(팀 대응표 hwp-pua-map 과 같다)


def enclosed(n):
    """둘러싸인 숫자 n → ⓪①~㊿ (kordoc 과 같은 대응: 네모 숫자도 원 숫자로, 51 이상은 괄호 숫자)."""
    return ("⓪" if n == 0 else chr(0x2460 + n - 1) if n <= 20 else chr(0x3251 + n - 21) if n <= 35
            else chr(0x32B1 + n - 36) if n <= 50 else f"({n})")


def tens(c):
    return c - 0xF0288 if 0xF0288 <= c <= 0xF0291 else c - 0xF02B9 if 0xF02BA <= c <= 0xF02C2 else None


def units(c):
    return c - 0xF0292 if 0xF0292 <= c <= 0xF029B else c - 0xF02C3 if 0xF02C3 <= c <= 0xF02CC else None


def hancom_pua(t):
    """글 안 한컴 번호 글리프(원·네모 안 0~9, 두 자리 번호의 십·일의 자리 조각)와 확정 기호를 바꾼다. 모르는 코드는 그대로.
    → (새 글, 자리표: 옛 글 자리 i → 새 글 자리)."""
    out, pos, i = [], [], 0
    while i < len(t):
        c = ord(t[i])
        u = units(ord(t[i + 1])) if i + 1 < len(t) else None
        n = len("".join(out))
        if tens(c) is not None and u is not None:
            pos += [n, n]
            out.append(enclosed(tens(c) * 10 + u))
            i += 2
            continue
        pos.append(n)
        out.append(enclosed(tens(c)) if tens(c) is not None else enclosed(c - 0xF02B0) if 0xF02B0 <= c <= 0xF02B9
                   else str(units(c)) if units(c) is not None else HANCOM.get(c, t[i]))
        i += 1
    new = "".join(out)
    pos.append(len(new))
    m = re.match(r"\s*[⓪①-⑳㉑-㉟㊱-㊿]\t", new)
    if m and re.match(r"\s*[\U000F0000-\U000F09FF]", t):        # 한컴 번호 뒤 탭(문단 번호 칸 띄움)은 빈칸
        new = new[:m.end() - 1] + " " + new[m.end():]
    return new, pos


def symbol_chars(doc):
    """문서에서 Wingdings 글꼴이 찍은 사설 영역 글자 → 유니코드 {글자: 글자}."""
    out = {}
    spans = (sp for page in doc for b in textblocks(page, "rawdict") for ln in b.get("lines", []) for sp in ln["spans"])
    for sp in spans:
        if not WING_FONT.search(sp["font"]):
            continue
        for c in sp["chars"]:
            k = ord(c["c"]) - 0xF000
            if 0x21 <= k <= 0xFF and WINGDINGS[k - 0x21]:
                out[c["c"]] = WINGDINGS[k - 0x21]
    return out


def walk(blocks):
    """글을 가진 모든 칸 — 칸, 표 칸, 표 칸 안 블록(안쪽 표 칸까지)."""
    for x in blocks:
        yield x
        for row in x.get("table") or []:
            for c in row:
                yield c
                yield from walk(c.get("blocks") or [])


def restore(doc, out, stats):
    """칸 글·표 칸 글의 Wingdings 사설 영역 글자와 한컴 자체 사설 영역 번호·기호를 유니코드로 바꾼다(길이가 바뀌면 밑줄·링크 자리를 옮긴다)."""
    tr = str.maketrans(symbol_chars(doc))
    for y in walk(out):
        t = y.get("text")
        if t and t != t.translate(tr):
            y["text"] = t = t.translate(tr)
            stats["기호 글꼴 글자 되살림"] += 1
        if t and re.search("[\U000F0000-\U000F09FF]", t):
            new, pos = hancom_pua(t)
            if new != t:
                for ul in y.get("underline", []):
                    ul[0], ul[1] = pos[ul[0]], pos[ul[1]]
                for ln in y.get("links", []):
                    ln["at"] = [pos[ln["at"][0]], pos[ln["at"][1]]]
                    ln["text"] = new[ln["at"][0]:ln["at"][1]]
                if y.get("breaks"):                       # 쪽 넘김 자리도 옮긴다
                    y["breaks"] = [pos[k] for k in y["breaks"]]
                y["text"] = new
                stats["한컴 사설 영역 글자 되살림"] += 1
    return out

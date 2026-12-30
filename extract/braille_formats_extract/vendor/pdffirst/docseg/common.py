"""docseg 공통 — 칸 종류, 글 패턴(항목 기호), 판정 문턱. 모듈마다 겹치지 않게 여기에만 둔다."""
import re

TEXT_TYPES = ("heading", "paragraph", "list")
HANGUL = re.compile(r"[가-힣]")
HEAD_RATIO = 1.2                                 # 본문 글자 크기 대비 이만큼 크면 제목
GANADA = "[가나다라마바사아자차카타파하]"           # 항목 번호 글자 (「(재)」 같은 낱말 괄호와 가른다)

# 항목 기호 패턴 — 쓰는 자리마다 묻는 것이 달라 따로 둔다
# 칸 첫머리 개조식 기호 원문 그대로 적기(refine.items). 앞선 갈래가 먼저 걸린다
MARKS = [r"[Ⅰ-Ⅹ]\.?", r"[IVX]{1,4}\.(?=\s)", r"\d{1,2}\.(?=\s)", GANADA + r"\.(?=\s)", r"\d{1,2}\)", GANADA + r"\)",
         r"\(\d{1,2}\)", r"\(" + GANADA + r"\)", r"[①-⑳]", r"[➀-➓❶-❿]", r"[㉠-㉻]",
         r"□", r"■", r"◆", r"◇", r"❖", r"▲", r"▴", r"△", r"✔", r"✓", r"➢", r"○", r"❍", r"●", r"◦", r"ㅇ", r"•", r"▪", r"￭", r"▶", r"▷", r"▸", r">>", r"-(?=\s)", r"–(?=\s)", r"·(?=\s)",
         r"※", r"\*{1,3}", r"＊", r"‣", r"∙", r"☞", r"[\ue000-\uf8ff]"]
ITEM_MARK = re.compile(r"\s*(" + "|".join(f"(?:{m})" for m in MARKS) + ")")
# 괄호로 둘러싼 표·그림·절 제목 한 줄(「〈 제외대상 〉」) — 앞 칸에 이어 붙이지 않는다(refine.merge).
# 괄호 뒤에 글이 이어지면(「[ 규정 ］에 따라」) 제목이 아니다
TITLE_OPEN = re.compile(r"\s*[〈《【\[［<][^\n]{0,40}?[〉》】\]］>]\s*")
# 차례 줄 — 탭(kordoc 이 채움 기호 자리를 탭으로 낸 줄) 또는 채움 기호 셋 이상 뒤 쪽 번호로 끝나는 줄. 줄마다 따로라 잇지 않는다(refine.merge)
LEADERS = ".·…‥ㆍ・･∙-_"                         # 채움 기호
PAGE_NO = r"(?:\d{1,4}|[ivxlc]{1,7})"               # 쪽 번호(로마자 포함)
TOC_LINE = re.compile(r"\t|[" + re.escape(LEADERS) + r"]{3,}\s*" + PAGE_NO + r"\s*$", re.M | re.I)
# 차례 줄 가운데 채움 기호 자리(탭·채움 기호) 뒤가 쪽 번호나 빈 줄로 끝나는 것 — 제목이 아니다(refine.head_type).
# 탭은 낱말을 벌려 쓴 제목(「위\t치」)에도 있어 줄 끝까지 본다. 빈칸·채움 기호를 한 가지로만 읽게 적어 긴 줄에서도 되짚지 않는다
TOC_ROW = re.compile(r"\S(?:[^\S\n\t]*\t[^\S\n]*(?:" + PAGE_NO + r"[^\S\n]*)?|[^\S\n]*[" + re.escape(LEADERS) + r"]{3}[^\S\n]*" + PAGE_NO + r"[^\S\n]*)$", re.M | re.I)
# 줄머리 항목 기호 — 칸 나누기와 잇기 판정(refine.split_merge, merge)
ITEM = re.compile(r"[ㅇ○❍◦●•▪▸▴▲△▶▷◆◇❖✔✓➢￭■□※＊‣①-⑳➀-➓❶-❿\ue000-\uf8ff]|(?:\*{1,3}|-|–)(?=\s|$)")     # 줄머리 항목 기호 (글자층에 뒤 빈칸이 빠진 문서가 있다, 사설 영역 글리프 = 그림 글머리표)
# 번호 붙은 줄(「1.」「(1)」「가.」) — 제목 문턱 낮추기·잇기 막기
NUM_HEAD = re.compile(r"\s*(?:\d{1,2}\.|\(\d{1,2}\)|" + GANADA + r"\.)\s")
# 제목으로 올리지 않는 항목 기호 줄(refine.head_type)
BULLET = re.compile(r"\s*[○❍◦●•▸▴▲△❖✔✓➢·\-–*＊‣※▪￭■□ㅇ▶▷◆◇>①-⑳➀-➓❶-❿㉠-㉻ㄱ-ㅎ]")
# 줄 꺾임이 아닌 진짜 줄 나눔의 다음 줄 머리(eqtext.kordoc_spacing), 글상자 칸 제목 막기(cleanup.unbox_tables)
ITEM_HEAD = re.compile(r"\s*(?:[ㄱ-ㅎ]\.|[①-⑳]|\([가-하]\)|\d{1,3}\.\s|[-·•※○□ㅇ]\s)")

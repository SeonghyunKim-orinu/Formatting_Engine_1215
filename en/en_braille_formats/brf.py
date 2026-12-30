"""유니코드 점자 ↔ BRF(North American Braille ASCII) 문자표 (층 0).

엔진 안은 유니코드 점자만 쓰고, BRF는 출력 직전에 한 번만 바꿉니다(2차 기획서 2.3).
ko 와 BRF 문자표를 함께 쓸지는 ko·extract 담당과 정합니다(옛 할 일 0-5 _vendor, 12-24 같은 저장소로 이전).
"""
from __future__ import annotations

# U+2800~U+283F(점 1~6) 순서의 NABASCII 64자
NABASCII = " A1B'K2L@CIF/MSP\"E3H9O6R^DJG>NTQ,*5<-U8V.%[$+X!&;:4\\0Z7(_?W]#Y)="
_TO_UNI = {c: chr(0x2800 + i) for i, c in enumerate(NABASCII)}
_TO_BRF = {chr(0x2800 + i): c for i, c in enumerate(NABASCII)}
BLANK = "\u2800"
# UEB 기호 앞 칸(점 4·45·456·5·46·56·6과 숫자 표시 3456): 여러 칸 기호의 첫 칸. 검사(lint·왕복 검증)는 엔진의
# layout.lines.PREFIX_CELLS를 빌리지 않고 이것을 씀 — 엔진 상수가 잘못 바뀌면 검사도 함께 눈이 멀지 않게 (12-21 점검 S1·S2)
SIGN_PREFIX = frozenset("⠈⠘⠸⠐⠨⠰⠠⠼")
# 여러 층에서 함께 쓰는 점자 (12-17): Nemeth 여는·닫는 switch 지시자(Nemeth 2022 4.8, BRF _% _:),
# 줄 이음 지시자(GTM 2014 Part 17.2, UEB §6.10과 같은 꼴 — 엔진이 만드는 점자)
NEM_OPEN, NEM_CLOSE = "⠸⠩", "⠸⠱"
CONTINUATION = "⠐"


class BrfError(ValueError):
    """바꿀 수 없는 글자가 있을 때."""


def to_unicode(brf: str) -> str:
    """BRF 글을 유니코드 점자로 바꾼다. 소문자는 대문자와 같은 칸으로 본다."""
    try:
        return "".join(_TO_UNI[c] for c in brf.upper())
    except KeyError as e:
        raise BrfError(f"BRF로 바꿀 수 없는 글자: {e.args[0]!r}") from None


def to_brf(uni: str) -> str:
    """유니코드 점자(점 1~6)를 BRF 대문자로 바꾼다. 빈칸 U+0020도 빈칸으로 둔다."""
    out = []
    for c in uni:
        if c == " ":
            out.append(" ")
            continue
        try:
            out.append(_TO_BRF[c])
        except KeyError:
            raise BrfError(f"BRF로 바꿀 수 없는 점자: U+{ord(c):04X}") from None
    return "".join(out)

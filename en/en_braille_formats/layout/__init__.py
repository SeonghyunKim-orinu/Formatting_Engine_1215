"""서식 — 줄 만들기 · 쪽 채우기 · 쪽 틀.

- numbers (층 1): 원본 쪽 번호 · 점자 쪽 번호 점자
- braille_text (층 2): 조판 점역 — IR을 블록 단위로 나눠 번역기에 보내고 노드별 점자로 담음 (옛 translate.ueb)
- lines (층 2): 줄 만들기 — 남은 점자에서 한 줄을 잘라 냄
- blocks (층 3): 블록 목록(build_blocks)과 엔진이 만드는 서식 기호
- paginator (층 4): 쪽 채우기 — 블록을 25줄 쪽에 놓음
- frame (층 3): 쪽 틀 — 1줄 · 마지막 줄에 번호, running head
"""

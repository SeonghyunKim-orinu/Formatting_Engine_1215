"""검토 — 사람이 보거나 따로 띄우는 검증 도구 (층 5).

- trace: 엔진 기록 (run(trace=True))
- unformat: 서식 걷어 내기 — 완성 쪽에서 블록·원본 쪽 경계를 되찾음 (엔진과 독립, 동결 O2)
- roundtrip: 왕복 검증 (동결 O2)
파이프라인이 늘 거치는 검사(lint·preserve)는 패키지 최상위에 둔다 (ko 의 gate·lint 자리).
"""

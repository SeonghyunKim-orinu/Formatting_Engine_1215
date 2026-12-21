"""공통 기반 (층 0) — 다른 엔진 모듈을 import하지 않는다.

- brf: 유니코드 점자 ↔ BRF(NABASCII) 문자표
- alerts: 알림 13종(findings·asks, 2차 2.3의 12종 + MATH_UNREAD)을 담는 그릇
- config: config/standard.toml을 읽어 지면·블록 서식·빈 줄 규칙을 돌려줌
"""

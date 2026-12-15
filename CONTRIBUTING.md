# 작업 규칙

- **로컬에서 먼저 개발**하고 동작을 확인한 뒤 저장소로 이식합니다 (계획서 6단계).
- 커밋은 계획서의 할 일 단위로 작게 나누고 Conventional Commits를 씁니다.
  - `feat:` 기능, `fix:` 수정, `test:` 시험, `docs:` 문서, `refactor:` 구조 정리, `chore:` 설정
- 패키지는 `.venv` 안에만 설치합니다 (`uv add`). 바꾼 뒤 `uv export --format requirements-txt > requirements.txt`.
- 비밀값(API 키)은 `.env`에만 둡니다. 코드·문서·커밋에 적지 않습니다.
- 모듈은 자기보다 아래 층만 import합니다 (`tests/test_boundary.py`).
- 결정은 `docs/decisions.md`에 날짜와 근거를 함께 적습니다.
- 용어: 줄 만들기 · 쪽 채우기 · 쪽 틀, 번역기는 ueb-api, 줄 길이는 「그 줄에 쓸 수 있는 칸 수」.

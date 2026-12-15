# 작업 규칙

- **로컬에서 먼저 개발**하고 동작을 확인한 뒤 저장소로 이식합니다 (계획서 6단계).
- 브랜치: `main` ← `develop` ← `feature/…`·`fix/…`. `main`과 `develop`에 직접 커밋하지 않습니다.
  할 일이 끝나면 기능 브랜치를 `develop`에 `--no-ff`로 병합하고 브랜치를 지웁니다 (2026-12-15 결정).
- 커밋은 계획서의 할 일 단위로 작게 나누고 Conventional Commits를 씁니다. 메시지에 할 일 번호를 넣습니다.
  - `feat:` 기능, `fix:` 수정, `test:` 시험, `docs:` 문서, `refactor:` 구조 정리, `chore:` 설정
  - 예: `feat(numbers): 이어지는 쪽 a·b·aa 접두 (1-3)`
- 패키지는 `.venv` 안에만 설치합니다 (`uv add`). 바꾼 뒤 `uv export --format requirements-txt > requirements.txt`.
- 비밀값(API 키)과 사내 서버 주소는 `.env`에만 둡니다. 코드·문서·커밋에 적지 않습니다.
- 모듈은 자기보다 아래 층만 import합니다. 새 모듈은 `tests/test_boundary.py`의 `LAYER`에 먼저 등록합니다.
- 시험에는 근거 규칙을 `@pytest.mark.rule("R01-112")`로 표시합니다. 실제 ueb-api를 부르는 시험은
  `@pytest.mark.ueb_api`로 표시하며 기본 실행에서 빠집니다(`uv run pytest -m ueb_api`로 따로 실행).
- 결정은 `docs/decisions.md`에 날짜와 근거를 함께 적습니다.
- 용어: 줄 만들기 · 쪽 채우기 · 쪽 틀, 번역기는 ueb-api, 줄 길이는 「그 줄에 쓸 수 있는 칸 수」.

## 커밋 전 시험 훅 (처음 한 번)

git 훅은 저장소에 올라가지 않으므로 클론한 뒤 직접 설치합니다. 커밋할 때마다 `uv run pytest -q`가 돌고,
실패하면 커밋이 멈춥니다. `--no-verify`로 건너뛰지 않습니다.

```bash
cp scripts/pre-commit .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit    # macOS·Linux (Windows의 Git Bash에서는 없어도 됨)
```

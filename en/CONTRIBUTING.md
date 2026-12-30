# 작업 규칙

- 12-24부터 `braille_formats` 저장소 `en/`에서 개발합니다(ko 와 같은 저장소). `ko/`·`extract/`는 그 담당자와 정한 뒤에만 고칩니다.
- 브랜치: `main` ← `develop` ← `feature/…`·`fix/…`. `main`과 `develop`에 직접 커밋하지 않습니다.
  할 일이 끝나면 기능 브랜치를 `develop`에 `--no-ff`로 병합하고 브랜치를 지웁니다 (2026-12-15 결정).
- 커밋은 계획서의 할 일 단위로 작게 나누고 Conventional Commits를 씁니다. 메시지에 할 일 번호를 넣습니다.
  - `feat:` 기능, `fix:` 수정, `test:` 시험, `docs:` 문서, `refactor:` 구조 정리, `chore:` 설정
  - 예: `feat(numbers): 이어지는 쪽 a·b·aa 접두 (1-3)`
- 패키지는 가상환경 안에만 pip 로 설치합니다(`pip install -e extract -e "en[dev]"`). 의존성을 더하면 `en/pyproject.toml`과 `en/requirements.txt`를 함께 고칩니다.
- 비밀값(API 키)과 사내 서버 주소는 저장소 최상위 `.env`에만 둡니다. 코드·문서·커밋에 적지 않습니다.
- 모듈은 자기보다 아래 층만 import합니다. 새 모듈은 `tests/test_boundary.py`의 `LAYER`에 먼저 등록합니다.
- 시험에는 근거 규칙을 `@pytest.mark.rule("R01-112")`로 표시합니다. 실제 ueb-api를 부르는 시험은
  `@pytest.mark.ueb_api`로 표시하며 기본 실행에서 빠집니다(`python -m pytest -m ueb_api`로 따로 실행).
- 바꾼 것과 까닭은 `docs/history.md`에 날짜와 함께 한 줄로, 지금 동작이 바뀌면 `docs/how_it_works.md`도 고칩니다.
- 시험은 `python tests/run_all.py`(ko 와 같은 명령, 안은 pytest). Python 3.10 에서도 돌아야 합니다(ko·extract 와 같은 최소 버전).
- IR 노드·필드를 바꾸면 `python -m en_braille_formats.ir.schema > docs/contract/ir_schema.json`과 `docs/contract/ir_contract.md`를 함께 고칩니다.
- 공개 계약(`parse_file`·`format_ir`)은 ko 와 같은 모양으로 둡니다. 바꾸면 버전 태그 `en/vX.Y.Z`를 올립니다.
- 규칙 판단은 `docs/guideline/rules/`, 조항별 구현·시험 현황은 `docs/guideline/guideline_status.md`(ko 와 같은 꼴)에 둡니다. 규칙 노트를 고치면 `python docs/guideline/rules/tally.py`, 시험을 더하면 `python corpus/build_rules.py`로 `corpus/rules.jsonl`과 현황표를 다시 만듭니다(`tests/test_guideline_refs.py`가 어긋남을 잡음).
- 용어: 줄 만들기 · 쪽 채우기 · 쪽 틀, 번역기는 ueb-api, 줄 길이는 「그 줄에 쓸 수 있는 칸 수」.

## 커밋 전 시험 훅 (처음 한 번)

> **보류(12-24):** 훅 파일(`scripts/pre-commit`)은 아직 옮기지 않았습니다. 저장소 공통 훅을 ko 담당자와 정한 뒤 이 절을 고칩니다.

git 훅은 저장소에 올라가지 않으므로 클론한 뒤 직접 설치합니다. 커밋할 때마다 `python -m pytest -q`가 돌고,
실패하면 커밋이 멈춥니다. `--no-verify`로 건너뛰지 않습니다.

```bash
cp scripts/pre-commit .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit    # macOS·Linux (Windows의 Git Bash에서는 없어도 됨)
```

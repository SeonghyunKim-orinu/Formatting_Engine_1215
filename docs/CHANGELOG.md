# 변경 기록

## 0.1.0.dev0 (로컬)

- 프로젝트 뼈대 생성 (3차 개발 계획서 2.3)
- `.gitignore` 보강: `env/`, `.env.*`(단 `.env.example` 제외), 시험·검사 도구 캐시, `*.log`·`out/`, `.claude/settings.local.json`, `desktop.ini`
- `.env.example`의 ueb-api 주소를 자리표시(`<ueb-api-host>`)로 바꿈
- uv 가상환경: `uv.lock`, `requirements.txt`(고정 버전) 추가, README에 가상환경 사용법 (0-2)
- 커밋 전 시험 훅 `scripts/pre-commit`, pytest 표시(`rule`, `ueb_api`) 등록, 층 등록 확인 시험 (0-8)
- 골든 정답 형식(`tests/golden/README.md`)과 Example 1-12·1-13 정답, 형식 시험, 검수 요청 문서 (1-5a)

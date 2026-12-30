"""시험 전체를 한 번에: python tests/run_all.py  (ko 와 같은 명령)

en 시험은 pytest 로 쓰여 있어 pytest 를 부른다. 인자는 그대로 넘긴다(예: -m ueb_local, -k golden).
기본은 pyproject 의 addopts(네트워크·로컬 엔진·느린 시험 제외). 하나라도 실패하면 종료 코드 1.
"""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", *sys.argv[1:]], cwd=os.path.dirname(here)))

#!/usr/bin/env python3
"""교과 프로파일 — 교과별 지식은 전부 여기에만 둔다. 엔진(layout/elements/…)은 공통.

새 교과 추가 = Profile 서브클래스 하나. 코드 나머지는 손대지 않는다.
사용: `import profiles as P; P.use("science")` 후 P.ACTIVE로 접근.
"""
import contextvars
import sys
import types
import glob
import os
import re
import unicodedata

KICE = "한국교육과정평가원"
OFFICES = "시·도교육청"
BY_MONTH = {3: ("학력평가", OFFICES), 4: ("학력평가", OFFICES), 5: ("학력평가", OFFICES),
            6: ("모의평가", KICE), 7: ("학력평가", OFFICES), 9: ("모의평가", KICE),
            10: ("학력평가", OFFICES)}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pdf_root(name):
    """교과 원본 PDF 폴더 — 쓸 때 환경변수에서 읽는다. 비면 / 아래를 뒤지지 않고 그 이름을 대며 멈춘다."""
    root = os.environ.get(name, "")
    if not root:
        raise FileNotFoundError(f"{name} 가 비어 있음 (교과 원본 PDF 폴더)")
    return root


class Profile:
    """공통 기본값. exam_id 규약은 수학 데이터셋과 동일: 시행 기준 YYYYMM 또는 YYYY_수능."""
    key = None
    subject = None                # raw_data_info.subject (영역명)
    electives = ()                # 허용 elective 값 (source_data_name 접미)
    num_max = 46                  # 문항번호 상한 (schema/layout 검증)
    points_allowed = (2, 3, 4)
    points_total = None           # 문서(과목)당 배점 합. None이면 검증 생략
    default_points = None         # [N점] 무표기 문항의 배점 (과탐: 2점 문항은 표기가 없다)
    # 확인사항 안내문에서 "다음 과목" 예고를 읽는 패턴 (없으면 None)
    next_subj_re = None
    # 머리말의 영역(과목) 라벨 — 라벨 기반 과목 배정을 쓰는 교과만 필요
    head_subj_re = None
    label_electives = False       # 한 문서에 여러 과목: 머리말 라벨로 과목 배정 (layout.assign)
    # 교과 전용 동작 스위치 — 기본은 꺼짐, 교과 클래스가 켠다. 읽을 때는 flag(이름)
    math_text = False
    table_clip_retry = False
    bogi_paren_items = True
    stem_unit = False
    choice_pad = False
    table_choices = False
    fig_choices = False
    stem_rects = False
    stem_loose_rows = False       # 어느 요소에도 들지 않은 문항 영역 글 줄을 발문 테두리에 더함 (elements.add_loose_rows)
    caption_in_figure = False
    rbmt_math = False
    postpass_always = False

    def out_dir(self):
        return os.path.join(ROOT, "out", self.key)

    def crops_dir(self):
        return os.path.join(ROOT, "crops", self.key)

    # ── 교과별로 구현 ──
    def targets(self):
        """[(exam_id, elective|None)] — 빌드 단위 목록. elective=None이면 문서 하나에 전 과목."""
        raise NotImplementedError

    def resolve_pdf(self, exam_id, elective=None, doc="문제지"):
        raise NotImplementedError

    def identify(self, path):
        """PDF 파일 이름 → (exam_id, elective). 이름 규약에 맞지 않으면 (None, None)."""
        return None, None

    def meta(self, exam_id, elective=None, doc="문제지", pdf=None):
        """raw_data_info (extracted_date·ocr는 schema가 붙인다). pdf: 바로 받은 PDF 경로(없으면 resolve_pdf)."""
        if exam_id.endswith("수능"):
            year = int(exam_id.split("_")[0])
            kind, issuer = "수능", KICE
            name = f"{year + 1}학년도 대학수학능력시험"
        else:
            year, month = int(exam_id[:4]), int(exam_id[4:6])
            kind, issuer = BY_MONTH[month]
            label = {"학력평가": "전국연합학력평가", "모의평가": "모의평가"}[kind]
            name = f"{year}년 {month}월 고3 {label}"
        return {"exam_id": exam_id, "exam_name": name, "exam_type": kind, "issuer": issuer,
                "target_grade": "고3", "subject": self.subject, "doc": doc,
                "pdf": os.path.basename(pdf or self.resolve_pdf(exam_id, elective, doc))}


class Math(Profile):
    """수능·모의고사 수학 — ko-math-phase2와 동일 동작(패리티 기준)."""
    key = "math"
    subject = "수학"
    electives = ("공통", "확률과통계", "미적분", "기하")
    num_max = 46
    points_allowed = (2, 3, 4)
    next_subj_re = re.compile(r'선택과목\s*[(（]\s*(확률과\s?통계|미적분|기하)\s*[)）]')
    head_subj_re = re.compile(r'수학\s?영역\s*[(（]\s*(확률과\s?통계|미적분|기하)')
    PDF_ROOT = property(lambda self: pdf_root("MATH_PDF_ROOT"))   # 수학 원본 폴더(연도/회분_수학.pdf)
    label_electives = True        # 공통·선택과목이 한 문서
    math_text = True              # 수학 글 짓기: 연립식·블록 수식 줄·수식 둘레 띄어쓰기·프라임 잇기·조사 붙임 (eq_tokens.math_text_on)
    stem_loose_rows = True        # 발문 상자가 첫 그림 위에서 끝나 그림 아래 발문 줄이 남는다
    TARGETS = ["202203", "202303", "202403", "202410", "2024_수능",
               "202503", "202505", "202506", "202507", "202509", "202510", "2025_수능",
               "202603", "202605", "202606", "202607"]

    def targets(self):
        return [(eid, None) for eid in self.TARGETS]

    def resolve_pdf(self, exam_id, elective=None, doc="문제지"):
        stem = f"{exam_id}_수학" + ("_정답" if doc == "해설지" else "")
        return f"{self.PDF_ROOT}/{exam_id[:4]}/{stem}.pdf"

    def identify(self, path):
        m = re.fullmatch(r"(\d{4}(?:0[1-9]|1[0-2]|_수능))_수학\.pdf", unicodedata.normalize("NFC", os.path.basename(str(path))), re.I)
        return (m[1], None) if m else (None, None)


class Science(Profile):
    """수능·모의고사 과학탐구 — 과목당 PDF 1개, 20문항 전부 객관식, 배점 합 50."""
    key = "science"
    subject = "과학탐구"
    electives = ("물리학1", "화학1", "생명과학1", "지구과학1",
                 "물리학2", "화학2", "생명과학2", "지구과학2")
    num_max = 20
    points_allowed = (2, 3)
    points_total = 50
    default_points = 2            # 과탐 문제지는 3점만 [3점]으로 표기, 무표기 = 2점
    table_clip_retry = True       # 페이지 테두리 표에 삼켜진 표를 문항 영역으로 다시 찾기
    bogi_paren_items = False      # 테두리 없는 보기 판정에 (가) 항목 안 씀
    stem_unit = True              # 발문 전체 = 한 항목, 사이의 그림·표 포함
    choice_pad = True             # 분수 선택지 bbox를 분자·분모까지 확장
    table_choices = True          # 표형(열 헤더) 선택지를 PDF span으로 복원
    fig_choices = True            # 그림 선택지: 그림 라벨에 ①~⑤
    stem_rects = True             # 발문 테두리 = 실제 글자 줄 사각형들
    caption_in_figure = True      # 그림 테두리에 (가)(나) 부제 포함
    rbmt_math = True              # 수식을 점역 엔진이 읽는 꼴로 (핵종·반응식 \ce, 숫자 공백 등) — correct.rbmt_math
    postpass_always = True        # 과탐 뒤처리: 대화형 문항 플래그, 〈보기〉 머리글까지 상자 윗선
    next_subj_re = re.compile(r'선택과목\s*[(（]\s*([가-힣]+\s?[ⅠⅡ12])\s*[)）]')
    PDF_ROOT = property(lambda self: pdf_root("SCIENCE_PDF_ROOT"))   # 과탐 원본 폴더(학년도/회분/*_문제.pdf)
    _FN = re.compile(r'^(\d{4})_(수능|(\d{2})(학평|모평))_과탐_\d{2}_([가-힣]+[12])_문제\.pdf$')

    def identify(self, path):
        """파일 이름의 연도는 학년도, exam_id는 시행 기준."""
        m = self._FN.match(unicodedata.normalize("NFC", os.path.basename(path)))
        if not m:
            return None, None
        hakyear, label, month, kind, subj = m.groups()
        y = int(hakyear)
        if label == "수능":
            return f"{y - 1}_수능", subj
        if kind == "모평":                           # 모평 학년도 = 시행년 + 1
            return f"{y - 1}{month}", subj
        return f"{y}{month}", subj                   # 학평 학년도 = 시행년

    def _scan(self):
        """폴더 스캔 → {(exam_id, elective): pdf_path}."""
        out = {}
        for p in glob.glob(f"{self.PDF_ROOT}/*/*/*_문제.pdf"):
            key = self.identify(p)
            if key[0]:
                out[key] = p
        return out

    def targets(self, subjects=None):
        pdf = self._scan()
        keys = sorted(pdf, key=lambda k: (k[0], self.electives.index(k[1])))
        return [k for k in keys if not subjects or k[1] in subjects]

    def resolve_pdf(self, exam_id, elective=None, doc="문제지"):
        if doc != "문제지":
            raise NotImplementedError("해설지는 아직 일반화하지 않았다")
        return self._scan()[(exam_id, elective)]


REGISTRY = {"math": Math, "science": Science}
# 고른 프로파일은 실행 맥락(스레드)마다 따로 — 한 프로세스에서 교과가 다른 빌드와 공문서 칸 나누기가 함께 돌아도 섞이지 않는다
_ACTIVE = contextvars.ContextVar("profile", default=None)


class _Module(types.ModuleType):
    """PROF.ACTIVE: 이 맥락에서 고른 프로파일 (없으면 None). 읽기·대입 모두 맥락 값으로 간다 — 모듈 속성에 대입해
    고르고 되돌리는 호출처도 맥락마다 따로 돈다."""

    @property
    def ACTIVE(self):
        return _ACTIVE.get()

    @ACTIVE.setter
    def ACTIVE(self, profile):
        _ACTIVE.set(profile)


sys.modules[__name__].__class__ = _Module


def set_active(profile):
    _ACTIVE.set(profile)
    return profile


def use(name):
    return set_active(REGISTRY[name]())


def flag(name):
    """교과 전용 동작 스위치 값. use() 전에는 Profile 기본값."""
    return getattr(_ACTIVE.get() or Profile, name)

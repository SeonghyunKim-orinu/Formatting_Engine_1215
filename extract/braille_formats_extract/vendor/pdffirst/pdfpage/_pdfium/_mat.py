"""쪽 개체 행렬·경계 셈 — draw·text·render 가 함께 쓴다. 행렬은 PDF 식 (a b c d e f)."""
import ctypes

import pypdfium2.raw as c

ID = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mul(m, n):
    """행렬 곱 m·n (점에 m 을 먼저 적용)."""
    a, b, c_, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c_ * A + d * C, c_ * B + d * D, e * A + f * C + E, e * B + f * D + F)


def matrix(o):
    """개체 행렬. pdfium 이 행렬을 주지 않는 개체(알 수 없는 종류)는 단위 행렬."""
    m = c.FS_MATRIX()
    if not c.FPDFPageObj_GetMatrix(o, m):
        return ID
    return (m.a, m.b, m.c, m.d, m.e, m.f)


def apply(m, x, y):
    """점 (x, y) 에 행렬 m 을 곱한다."""
    a, b, c_, d, e, f = m
    return a * x + c_ * y + e, b * x + d * y + f


def corners(m, l, b, r, t):
    """사각형 네 모서리에 행렬 m 을 곱한 점 — (l, b)·(l, t)·(r, b)·(r, t) 차례."""
    return [apply(m, x, y) for x in (l, r) for y in (b, t)]


def bounds(o):
    """개체 경계(선 굵기 포함) (l, b, r, t). 폼 안 개체는 폼 좌표다. 못 얻으면 None."""
    l, b, r, t = (ctypes.c_float() for _ in range(4))
    if not c.FPDFPageObj_GetBounds(o, l, b, r, t):
        return None
    return l.value, b.value, r.value, t.value


def children(parent, form):
    """쪽(form 거짓)이나 폼 개체 바로 아래 개체들 — 그리는 순서."""
    if form:
        return [c.FPDFFormObj_GetObject(parent, k) for k in range(c.FPDFFormObj_CountObjects(parent))]
    return [c.FPDFPage_GetObject(parent, k) for k in range(c.FPDFPage_CountObjects(parent))]

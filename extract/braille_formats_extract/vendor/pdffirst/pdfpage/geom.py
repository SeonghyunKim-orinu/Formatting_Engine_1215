"""쪽 좌표의 사각형·점 — 엔진과 무관한 값 타입. 연산 의미는 지금까지 써 온 것(MuPDF 식)과 같다:
점 포함은 반열린 구간(x0 <= x < x1), 사각형 포함은 닫힌 구간, 빈 사각형은 x0 >= x1 또는 y0 >= y1."""


class Point:
    __slots__ = ("x", "y")

    def __init__(self, *a):
        if len(a) == 1:
            a = tuple(a[0])
        self.x, self.y = float(a[0]), float(a[1])

    def __iter__(self):
        return iter((self.x, self.y))

    def __len__(self):
        return 2

    def __getitem__(self, i):
        return (self.x, self.y)[i]

    def __repr__(self):
        return f"Point({self.x}, {self.y})"


class Rect:
    __slots__ = ("x0", "y0", "x1", "y1")

    def __init__(self, *a):
        if not a:
            a = (0, 0, 0, 0)
        elif len(a) == 1:
            a = tuple(a[0])
        elif len(a) == 2:                       # 왼쪽 위 점, 오른쪽 아래 점
            a = tuple(a[0]) + tuple(a[1])
        self.x0, self.y0, self.x1, self.y1 = (float(v) for v in a)

    def __iter__(self):
        return iter((self.x0, self.y0, self.x1, self.y1))

    def __len__(self):
        return 4

    def __getitem__(self, i):
        return (self.x0, self.y0, self.x1, self.y1)[i]

    def __eq__(self, o):
        return hasattr(o, "__len__") and len(o) == 4 and tuple(self) == tuple(float(v) for v in o)

    def __hash__(self):
        return hash(tuple(self))

    def __repr__(self):
        return "Rect" + str(tuple(self))

    def __bool__(self):
        return not (max(self) == min(self) == 0)

    @property
    def width(self):
        return max(0, self.x1 - self.x0)

    @property
    def height(self):
        return max(0, self.y1 - self.y0)

    @property
    def is_empty(self):
        return self.x0 >= self.x1 or self.y0 >= self.y1

    def get_area(self):
        return self.width * self.height

    def __add__(self, p):
        if hasattr(p, "__float__"):
            return Rect(self.x0 + p, self.y0 + p, self.x1 + p, self.y1 + p)
        return Rect(self.x0 + p[0], self.y0 + p[1], self.x1 + p[2], self.y1 + p[3])

    def __and__(self, o):
        """교집합. 한쪽이 비면 빈 쪽을 그대로(겹치지 않으면 뒤집힌 사각형이 되어 넓이 0)."""
        o = Rect(o)
        if o.is_empty:
            return o
        if self.is_empty:
            return Rect(self)
        return Rect(max(self.x0, o.x0), max(self.y0, o.y0), min(self.x1, o.x1), min(self.y1, o.y1))

    def __or__(self, o):
        """합집합(점이면 그 점까지 넓힘). 빈 쪽은 무시."""
        if len(o) == 2:
            x, y = o
            return Rect(min(self.x0, x), min(self.y0, y), max(self.x1, x), max(self.y1, y))
        o = Rect(o)
        if o.is_empty:
            return Rect(self)
        if self.is_empty:
            return o
        return Rect(min(self.x0, o.x0), min(self.y0, o.y0), max(self.x1, o.x1), max(self.y1, o.y1))

    def contains(self, o):
        if len(o) == 2:
            x, y = o
            return self.x0 <= x < self.x1 and self.y0 <= y < self.y1
        o = Rect(o)
        return self.x0 <= o.x0 <= o.x1 <= self.x1 and self.y0 <= o.y0 <= o.y1 <= self.y1

    __contains__ = contains

    def intersects(self, o):
        o = Rect(o)
        return (not self.is_empty and not o.is_empty
                and self.x0 < o.x1 and o.x0 < self.x1 and self.y0 < o.y1 and o.y0 < self.y1)

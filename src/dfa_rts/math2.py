from __future__ import annotations

from dataclasses import dataclass
from math import hypot


@dataclass(slots=True)
class Vec2:
    x: float
    y: float

    def copy(self) -> "Vec2":
        return Vec2(self.x, self.y)

    def distance_to(self, other: "Vec2") -> float:
        return hypot(self.x - other.x, self.y - other.y)

    def move_toward(self, target: "Vec2", max_distance: float) -> bool:
        dx = target.x - self.x
        dy = target.y - self.y
        dist = hypot(dx, dy)
        if dist <= max_distance or dist == 0:
            self.x = target.x
            self.y = target.y
            return True
        scale = max_distance / dist
        self.x += dx * scale
        self.y += dy * scale
        return False


@dataclass(slots=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @classmethod
    def from_points(cls, a: Vec2, b: Vec2) -> "Rect":
        x1, x2 = sorted((a.x, b.x))
        y1, y2 = sorted((a.y, b.y))
        return cls(x1, y1, x2 - x1, y2 - y1)

    @property
    def center(self) -> Vec2:
        return Vec2(self.x + self.w / 2, self.y + self.h / 2)

    def contains(self, point: Vec2) -> bool:
        return self.x <= point.x <= self.x + self.w and self.y <= point.y <= self.y + self.h

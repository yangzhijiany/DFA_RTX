from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from .commands import Command
from .math2 import Rect, Vec2


class Team(StrEnum):
    PLAYER = "player"
    ENEMY = "enemy"


class UnitType(StrEnum):
    WORKER = "worker"
    MELEE = "melee"
    RANGED = "ranged"


class BuildingType(StrEnum):
    BASE = "base"
    BARRACKS = "barracks"
    TURRET = "turret"


UNIT_STATS = {
    UnitType.WORKER: {"hp": 45, "speed": 55, "damage": 3, "range": 20, "cooldown": 1.0, "cost": 50, "build_time": 3.0},
    UnitType.MELEE: {"hp": 80, "speed": 45, "damage": 9, "range": 24, "cooldown": 0.9, "cost": 80, "build_time": 4.0},
    UnitType.RANGED: {"hp": 55, "speed": 42, "damage": 7, "range": 95, "cooldown": 1.2, "cost": 100, "build_time": 5.0},
}

BUILDING_STATS = {
    BuildingType.BASE: {"hp": 520, "cost": 0, "build_time": 0},
    BuildingType.BARRACKS: {"hp": 260, "cost": 180, "build_time": 6.0},
    BuildingType.TURRET: {"hp": 180, "cost": 140, "build_time": 5.0, "damage": 10, "range": 120, "cooldown": 1.0},
}


@dataclass(slots=True)
class DebugInfo:
    current_state: str = ""
    last_transition: str = ""
    triggered_conditions: dict[str, bool] = field(default_factory=dict)


@dataclass(slots=True)
class Unit:
    type: UnitType
    team: Team
    position: Vec2
    id: str = field(default_factory=lambda: uuid4().hex)
    hp: float = 1
    max_hp: float = 1
    current_state: str = "idle"
    state_timer: float = 0
    command_queue: list[Command] = field(default_factory=list)
    target_id: str | None = None
    move_target: Vec2 | None = None
    carrying_gold: int = 0
    attack_cooldown: float = 0
    manual_controlled: bool = False
    debug: DebugInfo = field(default_factory=DebugInfo)

    def __post_init__(self) -> None:
        stats = UNIT_STATS[self.type]
        self.max_hp = stats["hp"]
        self.hp = self.max_hp

    @property
    def alive(self) -> bool:
        return self.hp > 0


@dataclass(slots=True)
class ProductionItem:
    kind: str
    remaining: float


@dataclass(slots=True)
class Building:
    type: BuildingType
    team: Team
    position: Vec2
    id: str = field(default_factory=lambda: uuid4().hex)
    hp: float = 1
    max_hp: float = 1
    production_queue: list[ProductionItem] = field(default_factory=list)
    attack_cooldown: float = 0

    def __post_init__(self) -> None:
        stats = BUILDING_STATS[self.type]
        self.max_hp = stats["hp"]
        self.hp = self.max_hp

    @property
    def alive(self) -> bool:
        return self.hp > 0


@dataclass(slots=True)
class ResourceNode:
    position: Vec2
    amount: int = 1500
    id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(slots=True)
class Region:
    id: str
    center: Vec2
    radius: float | None = None
    rect: Rect | None = None
    tags: list[str] = field(default_factory=list)
    custom: bool = False

    def contains(self, point: Vec2) -> bool:
        if self.rect:
            return self.rect.contains(point)
        if self.radius is not None:
            return self.center.distance_to(point) <= self.radius
        return False


@dataclass(slots=True)
class Squad:
    id: str
    name: str
    unit_ids: set[str] = field(default_factory=set)


@dataclass(slots=True)
class PlayerState:
    gold: int = 320

from __future__ import annotations

from dataclasses import dataclass, field
from math import inf
from uuid import uuid4

from .commands import Command, CommandDefinition, CommandSource, TargetMode, preset_command_definitions
from .entities import (
    BUILDING_STATS,
    UNIT_STATS,
    Building,
    BuildingType,
    PlayerState,
    ProductionItem,
    Region,
    ResourceNode,
    Squad,
    Team,
    Unit,
    UnitType,
)
from .math2 import Rect, Vec2
from .state_machine import Condition, StateMachine, Transition, default_combat_machine, default_worker_machine


TICK_SECONDS = 0.1
MANUAL_SWITCH_COOLDOWN = 5.0


@dataclass(slots=True)
class Game:
    units: dict[str, Unit] = field(default_factory=dict)
    buildings: dict[str, Building] = field(default_factory=dict)
    resources: dict[str, ResourceNode] = field(default_factory=dict)
    regions: dict[str, Region] = field(default_factory=dict)
    squads: dict[str, Squad] = field(default_factory=dict)
    command_defs: dict[str, CommandDefinition] = field(default_factory=preset_command_definitions)
    players: dict[Team, PlayerState] = field(default_factory=lambda: {Team.PLAYER: PlayerState(), Team.ENEMY: PlayerState(320)})
    machines: dict[UnitType, StateMachine] = field(default_factory=lambda: {
        UnitType.WORKER: default_worker_machine(),
        UnitType.MELEE: default_combat_machine(),
        UnitType.RANGED: default_combat_machine(),
    })
    selected_unit_ids: set[str] = field(default_factory=set)
    manual_unit_id: str | None = None
    manual_switch_timer: float = 0
    time: float = 0
    game_over: str | None = None
    enemy_ai_timer: float = 0

    @classmethod
    def new(cls) -> "Game":
        game = cls()
        game._seed_map()
        return game

    def _seed_map(self) -> None:
        self.create_region("pbase", Rect(60, 250, 120, 120), ["base", "player"], custom=False)
        self.create_region("ebase", Rect(720, 250, 120, 120), ["base", "enemy"], custom=False)
        self.create_region("mid", Rect(380, 240, 140, 140), ["center"], custom=False)
        self.create_region("gold1", Rect(235, 95, 90, 90), ["gold"], custom=False)
        self.create_region("gold2", Rect(595, 435, 90, 90), ["gold"], custom=False)
        self.add_building(BuildingType.BASE, Team.PLAYER, Vec2(110, 310))
        self.add_building(BuildingType.BASE, Team.ENEMY, Vec2(790, 310))
        self.add_building(BuildingType.BARRACKS, Team.ENEMY, Vec2(720, 390))
        for x, y in [(150, 270), (150, 315), (150, 360)]:
            self.add_unit(UnitType.WORKER, Team.PLAYER, Vec2(x, y))
        for x, y in [(750, 270), (750, 315), (750, 360)]:
            self.add_unit(UnitType.WORKER, Team.ENEMY, Vec2(x, y))
        self.add_unit(UnitType.MELEE, Team.PLAYER, Vec2(210, 300))
        self.add_unit(UnitType.RANGED, Team.PLAYER, Vec2(210, 350))
        self.add_unit(UnitType.MELEE, Team.ENEMY, Vec2(690, 300))
        self.resources[uuid4().hex] = ResourceNode(Vec2(280, 140))
        self.resources[uuid4().hex] = ResourceNode(Vec2(640, 480))

    def add_unit(self, unit_type: UnitType, team: Team, position: Vec2) -> Unit:
        unit = Unit(unit_type, team, position)
        machine = self.machines.get(unit_type)
        if machine:
            unit.current_state = machine.initial_state
        self.units[unit.id] = unit
        return unit

    def add_building(self, building_type: BuildingType, team: Team, position: Vec2) -> Building:
        building = Building(building_type, team, position)
        self.buildings[building.id] = building
        return building

    def create_region(self, region_id: str, rect: Rect, tags: list[str] | None = None, custom: bool = True) -> Region:
        if region_id in self.regions:
            raise ValueError(f"region already exists: {region_id}")
        region = Region(region_id, rect.center, rect=rect, tags=tags or [], custom=custom)
        self.regions[region_id] = region
        return region

    def select_units_in_rect(self, rect: Rect, team: Team = Team.PLAYER) -> set[str]:
        self.selected_unit_ids = {
            unit.id for unit in self.units.values()
            if unit.team == team and unit.alive and rect.contains(unit.position)
        }
        return set(self.selected_unit_ids)

    def create_squad(self, squad_id: str, unit_ids: set[str] | None = None) -> Squad:
        if squad_id in self.squads:
            raise ValueError(f"squad already exists: {squad_id}")
        living_player_units = {
            unit_id for unit_id in (unit_ids if unit_ids is not None else self.selected_unit_ids)
            if unit_id in self.units and self.units[unit_id].alive and self.units[unit_id].team == Team.PLAYER
        }
        squad = Squad(squad_id, squad_id, living_player_units)
        self.squads[squad_id] = squad
        return squad

    def add_command_definition(self, definition: CommandDefinition) -> None:
        if definition.id in self.command_defs:
            raise ValueError(f"command already exists: {definition.id}")
        self.command_defs[definition.id] = definition

    def _validate_command(self, command: Command) -> None:
        if command.type not in self.command_defs:
            raise ValueError(f"unknown command: {command.type}")
        ok, message = self.command_defs[command.type].validate(command)
        if not ok:
            raise ValueError(message)
        if command.target_region_id and command.target_region_id not in self.regions:
            raise ValueError(f"unknown region: {command.target_region_id}")
        if command.target_entity_id and command.target_entity_id not in self.units and command.target_entity_id not in self.buildings:
            raise ValueError(f"unknown entity: {command.target_entity_id}")

    def broadcast_command(self, command: Command) -> None:
        command.source = CommandSource.GLOBAL
        self._validate_command(command)
        for unit in self.units.values():
            if unit.team == Team.PLAYER and unit.alive:
                unit.command_queue.append(command)

    def send_command_to_squad(self, squad_id: str, command: Command) -> None:
        command.source = CommandSource.SQUAD
        self._validate_command(command)
        squad = self.squads[squad_id]
        squad.unit_ids = {unit_id for unit_id in squad.unit_ids if unit_id in self.units and self.units[unit_id].alive}
        for unit_id in squad.unit_ids:
            self.units[unit_id].command_queue.append(command)

    def claim_manual_control(self, unit_id: str) -> bool:
        if self.manual_unit_id == unit_id:
            return True
        if self.manual_switch_timer > 0:
            return False
        unit = self.units.get(unit_id)
        if unit is None or unit.team != Team.PLAYER or not unit.alive:
            return False
        self.release_manual_control(start_cooldown=False)
        unit.manual_controlled = True
        self.manual_unit_id = unit_id
        self.manual_switch_timer = MANUAL_SWITCH_COOLDOWN
        return True

    def release_manual_control(self, start_cooldown: bool = True) -> None:
        if self.manual_unit_id and self.manual_unit_id in self.units:
            self.units[self.manual_unit_id].manual_controlled = False
        self.manual_unit_id = None
        if start_cooldown:
            self.manual_switch_timer = max(self.manual_switch_timer, MANUAL_SWITCH_COOLDOWN)

    def manual_command(self, command: Command) -> None:
        if not self.manual_unit_id:
            return
        command.source = CommandSource.MANUAL
        self._validate_command(command)
        unit = self.units[self.manual_unit_id]
        unit.command_queue = [command]

    def queue_unit(self, building_id: str, unit_type: UnitType) -> bool:
        building = self.buildings[building_id]
        if not building.alive or building.team != Team.PLAYER:
            return False
        if building.type == BuildingType.BASE and unit_type != UnitType.WORKER:
            return False
        if building.type == BuildingType.BARRACKS and unit_type == UnitType.WORKER:
            return False
        cost = UNIT_STATS[unit_type]["cost"]
        if self.players[Team.PLAYER].gold < cost:
            return False
        self.players[Team.PLAYER].gold -= cost
        building.production_queue.append(ProductionItem(unit_type.value, UNIT_STATS[unit_type]["build_time"]))
        return True

    def build_structure(self, building_type: BuildingType, position: Vec2) -> bool:
        cost = BUILDING_STATS[building_type]["cost"]
        if self.players[Team.PLAYER].gold < cost:
            return False
        self.players[Team.PLAYER].gold -= cost
        self.add_building(building_type, Team.PLAYER, position)
        return True

    def tick(self, dt: float = TICK_SECONDS) -> None:
        if self.game_over:
            return
        self.time += dt
        self.manual_switch_timer = max(0, self.manual_switch_timer - dt)
        self.enemy_ai_timer += dt
        self._run_enemy_ai()
        for unit in list(self.units.values()):
            if not unit.alive:
                if unit.manual_controlled:
                    self.release_manual_control()
                continue
            unit.attack_cooldown = max(0, unit.attack_cooldown - dt)
            if unit.manual_controlled:
                self._execute_manual_unit(unit, dt)
            elif unit.team == Team.PLAYER:
                self._execute_state_machine(unit, dt)
            else:
                self._execute_enemy_unit(unit, dt)
            self._move_unit(unit, dt)
        for building in list(self.buildings.values()):
            if building.alive:
                building.attack_cooldown = max(0, building.attack_cooldown - dt)
                self._run_production(building, dt)
                if building.type == BuildingType.TURRET:
                    self._building_attack(building)
        self._cleanup_dead()
        self._check_victory()

    def _execute_state_machine(self, unit: Unit, dt: float) -> None:
        machine = self.machines[unit.type]
        unit.state_timer += dt
        unit.debug.current_state = unit.current_state
        unit.debug.last_transition = ""
        unit.debug.triggered_conditions.clear()
        valid: list[Transition] = []
        for transition in machine.transitions_from(unit.current_state):
            if not self._trigger_matches(unit, transition):
                continue
            passed = True if transition.condition is None else self._condition_matches(unit, transition.condition)
            if transition.condition:
                unit.debug.triggered_conditions[transition.condition.type] = passed
            if passed:
                valid.append(transition)
        if valid:
            chosen = max(valid, key=lambda transition: transition.priority)
            unit.current_state = chosen.to_state
            unit.state_timer = 0
            unit.debug.last_transition = chosen.id
        for action in machine.states[unit.current_state].actions:
            self._run_action(unit, action.type, action.params)

    def _trigger_matches(self, unit: Unit, transition: Transition) -> bool:
        trigger = transition.trigger
        if trigger.type == "tick":
            return True
        if trigger.type == "command":
            return bool(unit.command_queue and unit.command_queue[0].type == trigger.command_type)
        if trigger.type == "event":
            return False
        return False

    def _condition_matches(self, unit: Unit, condition: Condition) -> bool:
        command = unit.command_queue[0] if unit.command_queue else None
        if condition.type == "enemy_in_range":
            return self._nearest_enemy(unit, condition.params.get("radius", UNIT_STATS[unit.type]["range"])) is not None
        if condition.type == "no_enemy_in_range":
            return self._nearest_enemy(unit, condition.params.get("radius", UNIT_STATS[unit.type]["range"])) is None
        if condition.type == "hp_below":
            return unit.hp / unit.max_hp * 100 < condition.params.get("percent", 50)
        if condition.type == "hp_above":
            return unit.hp / unit.max_hp * 100 > condition.params.get("percent", 50)
        if condition.type == "has_command":
            return command is not None
        if condition.type == "no_command":
            return command is None
        if condition.type == "command_type_is":
            return command is not None and command.type == condition.params.get("type")
        if condition.type == "arrived":
            return unit.move_target is None or unit.position.distance_to(unit.move_target) < 4
        if condition.type == "target_exists":
            return unit.target_id in self.units or unit.target_id in self.buildings
        if condition.type == "carrying_full":
            return unit.carrying_gold >= 20
        if condition.type == "not_carrying":
            return unit.carrying_gold == 0
        return False

    def _run_action(self, unit: Unit, action_type: str, params: dict) -> None:
        if action_type == "idle":
            return
        if action_type == "attack_nearest":
            self._unit_attack(unit)
        elif action_type == "move_to_region":
            region_id = self._resolve_region_param(unit, params.get("region"))
            if region_id and region_id in self.regions:
                unit.move_target = self.regions[region_id].center.copy()
        elif action_type == "move_to_target":
            target = self._entity(unit.target_id)
            if target:
                unit.move_target = target.position.copy()
        elif action_type == "hold_position":
            unit.move_target = None
        elif action_type == "retreat_to_base":
            base = self._base_for(unit.team)
            if base:
                unit.move_target = base.position.copy()
        elif action_type == "finish_command":
            if unit.command_queue:
                unit.command_queue.pop(0)
            unit.move_target = None
        elif action_type == "harvest_nearest":
            self._harvest(unit)
        elif action_type == "return_resources":
            self._return_resources(unit)

    def _resolve_region_param(self, unit: Unit, value: object) -> str | None:
        if value == "command.target" and unit.command_queue:
            return unit.command_queue[0].target_region_id
        return value if isinstance(value, str) else None

    def _execute_manual_unit(self, unit: Unit, dt: float) -> None:
        if not unit.command_queue:
            return
        command = unit.command_queue[0]
        if command.type == "move" and command.target_region_id:
            unit.move_target = self.regions[command.target_region_id].center.copy()
        elif command.type == "attack":
            if command.target_region_id:
                unit.move_target = self.regions[command.target_region_id].center.copy()
            self._unit_attack(unit)
        elif command.type == "hold":
            unit.move_target = None
        elif command.type == "stop":
            unit.command_queue.clear()
            unit.move_target = None

    def _execute_enemy_unit(self, unit: Unit, dt: float) -> None:
        if unit.type == UnitType.WORKER:
            if unit.carrying_gold >= 20:
                self._return_resources(unit)
            else:
                self._harvest(unit)
        else:
            base = self._base_for(Team.PLAYER)
            if base:
                unit.move_target = base.position.copy()
            self._unit_attack(unit)

    def _harvest(self, unit: Unit) -> None:
        if unit.type != UnitType.WORKER:
            return
        node = min((node for node in self.resources.values() if node.amount > 0), key=lambda n: unit.position.distance_to(n.position), default=None)
        if not node:
            return
        if unit.position.distance_to(node.position) > 8:
            unit.move_target = node.position.copy()
            return
        amount = min(4, node.amount, 20 - unit.carrying_gold)
        unit.carrying_gold += amount
        node.amount -= amount

    def _return_resources(self, unit: Unit) -> None:
        base = self._base_for(unit.team)
        if not base:
            return
        if unit.position.distance_to(base.position) > 12:
            unit.move_target = base.position.copy()
            return
        self.players[unit.team].gold += unit.carrying_gold
        unit.carrying_gold = 0

    def _move_unit(self, unit: Unit, dt: float) -> None:
        if unit.move_target:
            speed = UNIT_STATS[unit.type]["speed"]
            arrived = unit.position.move_toward(unit.move_target, speed * dt)
            if arrived:
                unit.move_target = None

    def _unit_attack(self, unit: Unit) -> None:
        target = self._nearest_enemy(unit, UNIT_STATS[unit.type]["range"])
        if not target or unit.attack_cooldown > 0:
            return
        target.hp -= UNIT_STATS[unit.type]["damage"]
        unit.attack_cooldown = UNIT_STATS[unit.type]["cooldown"]

    def _building_attack(self, building: Building) -> None:
        stats = BUILDING_STATS[building.type]
        target = min(
            (unit for unit in self.units.values() if unit.alive and unit.team != building.team and unit.position.distance_to(building.position) <= stats["range"]),
            key=lambda unit: unit.position.distance_to(building.position),
            default=None,
        )
        if target and building.attack_cooldown <= 0:
            target.hp -= stats["damage"]
            building.attack_cooldown = stats["cooldown"]

    def _nearest_enemy(self, unit: Unit, radius: float):
        candidates = list(self.units.values()) + list(self.buildings.values())
        return min(
            (entity for entity in candidates if entity.alive and entity.team != unit.team and unit.position.distance_to(entity.position) <= radius),
            key=lambda entity: unit.position.distance_to(entity.position),
            default=None,
        )

    def _entity(self, entity_id: str | None):
        if entity_id is None:
            return None
        return self.units.get(entity_id) or self.buildings.get(entity_id)

    def _base_for(self, team: Team) -> Building | None:
        return next((b for b in self.buildings.values() if b.team == team and b.type == BuildingType.BASE and b.alive), None)

    def _run_production(self, building: Building, dt: float) -> None:
        if not building.production_queue:
            return
        item = building.production_queue[0]
        item.remaining -= dt
        if item.remaining > 0:
            return
        building.production_queue.pop(0)
        self.add_unit(UnitType(item.kind), building.team, Vec2(building.position.x + 35, building.position.y + 20))

    def _run_enemy_ai(self) -> None:
        enemy_buildings = [b for b in self.buildings.values() if b.team == Team.ENEMY and b.alive]
        for building in enemy_buildings:
            if not building.production_queue:
                unit_type = UnitType.WORKER if building.type == BuildingType.BASE else UnitType.MELEE
                cost = UNIT_STATS[unit_type]["cost"]
                if self.players[Team.ENEMY].gold >= cost:
                    self.players[Team.ENEMY].gold -= cost
                    building.production_queue.append(ProductionItem(unit_type.value, UNIT_STATS[unit_type]["build_time"]))
        if self.enemy_ai_timer < 12:
            return
        self.enemy_ai_timer = 0
        base = self._base_for(Team.PLAYER)
        if base:
            for unit in self.units.values():
                if unit.team == Team.ENEMY and unit.type != UnitType.WORKER:
                    unit.move_target = base.position.copy()

    def _cleanup_dead(self) -> None:
        for squad in self.squads.values():
            squad.unit_ids = {unit_id for unit_id in squad.unit_ids if unit_id in self.units and self.units[unit_id].alive}
        if self.manual_unit_id and (self.manual_unit_id not in self.units or not self.units[self.manual_unit_id].alive):
            self.release_manual_control()

    def _check_victory(self) -> None:
        player_base_alive = self._base_for(Team.PLAYER) is not None
        enemy_base_alive = self._base_for(Team.ENEMY) is not None
        if not enemy_base_alive:
            self.game_over = "victory"
        elif not player_base_alive:
            self.game_over = "defeat"

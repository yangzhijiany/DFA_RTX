from dfa_rts.commands import Command, CommandDefinition, TargetMode
from dfa_rts.entities import BuildingType, Team, UnitType
from dfa_rts.game import Game, MANUAL_SWITCH_COOLDOWN
from dfa_rts.math2 import Rect, Vec2
from dfa_rts.state_machine import Action, State, Transition, Trigger


def player_units(game: Game):
    return [unit for unit in game.units.values() if unit.team == Team.PLAYER and unit.alive]


def test_drag_selection_and_squad_command_affects_only_squad_members() -> None:
    game = Game.new()
    selected = game.select_units_in_rect(Rect(130, 250, 50, 130))
    assert len(selected) == 3
    squad = game.create_squad("a1")
    game.send_command_to_squad("a1", Command("move", target_region_id="mid"))
    for unit in player_units(game):
        if unit.id in squad.unit_ids:
            assert unit.command_queue and unit.command_queue[0].type == "move"
        else:
            assert unit.command_queue == []


def test_global_command_affects_all_player_units() -> None:
    game = Game.new()
    game.broadcast_command(Command("attack", target_region_id="ebase"))
    assert all(unit.command_queue and unit.command_queue[0].type == "attack" for unit in player_units(game))


def test_custom_region_creation() -> None:
    game = Game.new()
    region = game.create_region("g1", Rect(200, 200, 120, 80))
    assert region.custom
    assert region.contains(Vec2(240, 220))


def test_custom_command_trigger_moves_state_machine() -> None:
    game = Game.new()
    game.add_command_definition(CommandDefinition("kite", "Kite", TargetMode.REGION))
    machine = game.machines[UnitType.MELEE]
    machine.states["kite"] = State("kite", "Kite", [Action("move_to_region", {"region": "command.target"})])
    machine.transitions.append(Transition("idle_kite", "idle", "kite", Trigger("command", command_type="kite"), priority=99))
    unit = next(unit for unit in player_units(game) if unit.type == UnitType.MELEE)
    unit.command_queue.append(Command("kite", target_region_id="mid"))
    game.tick()
    assert unit.current_state == "kite"
    assert unit.move_target is not None


def test_manual_control_bypasses_state_machine_actions() -> None:
    game = Game.new()
    unit = next(unit for unit in player_units(game) if unit.type == UnitType.MELEE)
    assert game.claim_manual_control(unit.id)
    unit.command_queue.append(Command("move", target_region_id="mid"))
    game.tick()
    assert unit.current_state == "idle"
    assert unit.move_target is not None


def test_manual_control_switch_cooldown() -> None:
    game = Game.new()
    first, second = player_units(game)[:2]
    assert game.claim_manual_control(first.id)
    assert not game.claim_manual_control(second.id)
    for _ in range(int(MANUAL_SWITCH_COOLDOWN / 0.1) + 1):
        game.tick()
    assert game.claim_manual_control(second.id)


def test_worker_harvest_and_deposit_increases_gold() -> None:
    game = Game.new()
    worker = next(unit for unit in player_units(game) if unit.type == UnitType.WORKER)
    starting_gold = game.players[Team.PLAYER].gold
    worker.position = Vec2(280, 140)
    for _ in range(10):
        game.tick()
    assert worker.carrying_gold > 0
    worker.position = game._base_for(Team.PLAYER).position.copy()
    worker.current_state = "return"
    for _ in range(2):
        game.tick()
    assert game.players[Team.PLAYER].gold > starting_gold


def test_production_queue_spawns_unit() -> None:
    game = Game.new()
    base = next(building for building in game.buildings.values() if building.team == Team.PLAYER and building.type == BuildingType.BASE)
    before = len(game.units)
    assert game.queue_unit(base.id, UnitType.WORKER)
    for _ in range(40):
        game.tick()
    assert len(game.units) > before


def test_combat_and_victory_condition() -> None:
    game = Game.new()
    enemy_base = game._base_for(Team.ENEMY)
    enemy_base.hp = 1
    attacker = next(unit for unit in player_units(game) if unit.type == UnitType.RANGED)
    attacker.position = enemy_base.position.copy()
    game.tick()
    assert game.game_over == "victory"

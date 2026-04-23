from __future__ import annotations

from pathlib import Path

from .commands import Command, CommandDefinition, TargetMode
from .entities import BuildingType, Team, UnitType
from .game import Game, TICK_SECONDS
from .math2 import Rect, Vec2
from .storage import load_command_definitions, load_session, save_command_definitions, save_session, save_state_machine


WIDTH = 1120
HEIGHT = 680
PANEL_X = 900
COMMANDS_PATH = Path("data/commands/commands.json")
SESSION_PATH = Path("data/session/current_session.json")
STATE_MACHINE_DIR = Path("data/state_machines")


class App:
    def __init__(self) -> None:
        import pygame

        self.pygame = pygame
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Programmable RTS MVP")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("menlo", 14)
        self.big_font = pygame.font.SysFont("menlo", 22, bold=True)
        self.game = Game.new()
        self.game.command_defs = load_command_definitions(COMMANDS_PATH)
        self._load_session()
        self._save_default_state_machines()
        self.running = True
        self.accumulator = 0.0
        self.drag_start: Vec2 | None = None
        self.drag_mode = "select"
        self.pending_command = "move"
        self.pending_squad = ""
        self.next_squad_index = 1
        self.next_region_index = 1
        self.message = "Drag units. S=squad, R=region mode, 1/2/3 command, G=global, M=manual."

    def run(self) -> None:
        while self.running:
            dt = self.clock.tick(60) / 1000
            self._handle_events()
            self.accumulator += dt
            while self.accumulator >= TICK_SECONDS:
                self.game.tick(TICK_SECONDS)
                self.accumulator -= TICK_SECONDS
            self._draw()
        save_command_definitions(COMMANDS_PATH, self.game.command_defs)
        save_session(SESSION_PATH, self.game.regions, self.game.squads)
        self.pygame.quit()

    def _load_session(self) -> None:
        regions, squads = load_session(SESSION_PATH)
        for region in regions:
            if region.id not in self.game.regions:
                self.game.regions[region.id] = region
        for squad in squads:
            squad.unit_ids = {unit_id for unit_id in squad.unit_ids if unit_id in self.game.units and self.game.units[unit_id].alive}
            self.game.squads[squad.id] = squad

    def _save_default_state_machines(self) -> None:
        for unit_type, machine in self.game.machines.items():
            save_state_machine(STATE_MACHINE_DIR / f"{unit_type.value}.json", machine)

    def _handle_events(self) -> None:
        pygame = self.pygame
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self._key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.drag_start = Vec2(*event.pos)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.drag_start:
                rect = Rect.from_points(self.drag_start, Vec2(*event.pos))
                if self.drag_mode == "region":
                    region_id = f"g{self.next_region_index}"
                    self.next_region_index += 1
                    self.game.create_region(region_id, rect, ["custom"], custom=True)
                    self.message = f"Created region {region_id}"
                    self.drag_mode = "select"
                else:
                    selected = self.game.select_units_in_rect(rect)
                    self.message = f"Selected {len(selected)} units"
                self.drag_start = None
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 3:
                self._right_click(Vec2(*event.pos))

    def _key(self, key: int) -> None:
        pygame = self.pygame
        if key == pygame.K_ESCAPE:
            self.running = False
        elif key == pygame.K_r:
            self.drag_mode = "region"
            self.message = "Drag a map area to create next custom region"
        elif key == pygame.K_s:
            squad_id = f"a{self.next_squad_index}"
            self.next_squad_index += 1
            squad = self.game.create_squad(squad_id)
            self.pending_squad = squad.id
            self.message = f"Saved squad {squad.id} with {len(squad.unit_ids)} units"
        elif key == pygame.K_1:
            self.pending_command = "move"
            self.message = "Command preset: move"
        elif key == pygame.K_2:
            self.pending_command = "attack"
            self.message = "Command preset: attack"
        elif key == pygame.K_3:
            self.pending_command = "defend"
            self.message = "Command preset: defend"
        elif key == pygame.K_k:
            self._create_kite_command()
        elif key == pygame.K_g:
            target = self._nearest_region_to_mouse()
            if target:
                self.game.broadcast_command(Command(self.pending_command, target_region_id=target.id))
                self.message = f"Global {self.pending_command} {target.id}"
        elif key == pygame.K_m:
            unit_id = next(iter(self.game.selected_unit_ids), None)
            if unit_id and self.game.claim_manual_control(unit_id):
                self.message = f"Manual control claimed. Cooldown {self.game.manual_switch_timer:.1f}s"
            else:
                self.message = f"Manual switch blocked. Cooldown {self.game.manual_switch_timer:.1f}s"
        elif key == pygame.K_u:
            self.game.release_manual_control()
            self.message = "Manual control released"
        elif key == pygame.K_w:
            self._queue_first(BuildingType.BASE, UnitType.WORKER)
        elif key == pygame.K_e:
            self._queue_first(BuildingType.BARRACKS, UnitType.MELEE)
        elif key == pygame.K_q:
            self._queue_first(BuildingType.BARRACKS, UnitType.RANGED)
        elif key == pygame.K_b:
            self.game.build_structure(BuildingType.BARRACKS, Vec2(250, 420))
            self.message = "Tried to build barracks"
        elif key == pygame.K_t:
            self.game.build_structure(BuildingType.TURRET, Vec2(340, 300))
            self.message = "Tried to build turret"

    def _right_click(self, pos: Vec2) -> None:
        region = min(self.game.regions.values(), key=lambda r: r.center.distance_to(pos), default=None)
        if not region:
            return
        command = Command(self.pending_command, target_region_id=region.id)
        if self.game.manual_unit_id:
            self.game.manual_command(command)
            self.message = f"Manual {command.type} {region.id}"
        elif self.pending_squad and self.pending_squad in self.game.squads:
            self.game.send_command_to_squad(self.pending_squad, command)
            self.message = f"{self.pending_squad} {command.type} {region.id}"
        else:
            self.game.broadcast_command(command)
            self.message = f"Global {command.type} {region.id}"

    def _nearest_region_to_mouse(self):
        pos = Vec2(*self.pygame.mouse.get_pos())
        return min(self.game.regions.values(), key=lambda region: region.center.distance_to(pos), default=None)

    def _create_kite_command(self) -> None:
        if "kite" not in self.game.command_defs:
            self.game.add_command_definition(CommandDefinition("kite", "Kite", TargetMode.REGION, preset=False))
        for machine in self.game.machines.values():
            if "kite" not in machine.states:
                from .state_machine import Action, State, Transition, Trigger

                machine.states["kite"] = State("kite", "Kite", [Action("move_to_region", {"region": "command.target"}), Action("attack_nearest")])
                machine.transitions.append(Transition(f"idle_kite_{id(machine)}", "idle", "kite", Trigger("command", command_type="kite"), priority=13))
                machine.transitions.append(Transition(f"kite_done_{id(machine)}", "kite", "done", Trigger("tick"), priority=1))
        self.pending_command = "kite"
        self.message = "Custom command created: kite"

    def _queue_first(self, building_type: BuildingType, unit_type: UnitType) -> None:
        building = next((b for b in self.game.buildings.values() if b.team == Team.PLAYER and b.type == building_type and b.alive), None)
        self.message = "Queued" if building and self.game.queue_unit(building.id, unit_type) else "Could not queue"

    def _draw(self) -> None:
        pygame = self.pygame
        self.screen.fill((24, 28, 32))
        pygame.draw.rect(self.screen, (38, 42, 48), (0, 0, PANEL_X, HEIGHT))
        for region in self.game.regions.values():
            color = (80, 108, 150) if region.custom else (58, 78, 96)
            if region.rect:
                pygame.draw.rect(self.screen, color, (region.rect.x, region.rect.y, region.rect.w, region.rect.h), 1)
            self._text(region.id, region.center.x - 12, region.center.y - 9, (150, 190, 235))
        for node in self.game.resources.values():
            if node.amount > 0:
                pygame.draw.circle(self.screen, (216, 178, 72), (node.position.x, node.position.y), 14)
                self._text(str(node.amount), node.position.x - 18, node.position.y + 18, (216, 178, 72))
        for building in self.game.buildings.values():
            if not building.alive:
                continue
            color = (80, 170, 220) if building.team == Team.PLAYER else (218, 88, 86)
            size = 34 if building.type == BuildingType.BASE else 26
            pygame.draw.rect(self.screen, color, (building.position.x - size / 2, building.position.y - size / 2, size, size))
            self._health(building.position.x - 22, building.position.y - size / 2 - 10, building.hp / building.max_hp)
        for unit in self.game.units.values():
            if not unit.alive:
                continue
            color = (90, 210, 150) if unit.team == Team.PLAYER else (235, 100, 100)
            if unit.id in self.game.selected_unit_ids:
                pygame.draw.circle(self.screen, (245, 245, 180), (unit.position.x, unit.position.y), 11, 1)
            pygame.draw.circle(self.screen, color, (unit.position.x, unit.position.y), 7)
            if unit.manual_controlled:
                pygame.draw.circle(self.screen, (250, 230, 80), (unit.position.x, unit.position.y), 15, 2)
            self._health(unit.position.x - 11, unit.position.y - 15, unit.hp / unit.max_hp, width=22)
        if self.drag_start:
            rect = Rect.from_points(self.drag_start, Vec2(*pygame.mouse.get_pos()))
            pygame.draw.rect(self.screen, (210, 230, 255), (rect.x, rect.y, rect.w, rect.h), 1)
        self._draw_panel()
        pygame.display.flip()

    def _draw_panel(self) -> None:
        pygame = self.pygame
        pygame.draw.rect(self.screen, (30, 34, 40), (PANEL_X, 0, WIDTH - PANEL_X, HEIGHT))
        lines = [
            "Programmable RTS",
            f"Gold: {self.game.players[Team.PLAYER].gold}",
            f"Selected: {len(self.game.selected_unit_ids)}",
            f"Squad: {self.pending_squad or '-'}",
            f"Command: {self.pending_command}",
            f"Manual: {self.game.manual_unit_id[:6] if self.game.manual_unit_id else '-'}",
            f"Switch CD: {self.game.manual_switch_timer:.1f}",
            "",
            "Controls",
            "Drag: select units",
            "R+drag: create gN region",
            "S: save selected as aN",
            "1/2/3: move/attack/defend",
            "K: create custom kite",
            "Right click region: issue",
            "G: global to nearest region",
            "M/U: manual claim/release",
            "W/E/Q: worker/melee/ranged",
            "B/T: barracks/turret",
            "",
            self.message,
        ]
        if self.game.game_over:
            lines.insert(1, self.game.game_over.upper())
        y = 18
        for i, line in enumerate(lines):
            font = self.big_font if i == 0 else self.font
            self.screen.blit(font.render(line, True, (230, 234, 240)), (PANEL_X + 12, y))
            y += 28 if i == 0 else 21
        selected = next((self.game.units[unit_id] for unit_id in self.game.selected_unit_ids if unit_id in self.game.units), None)
        if selected:
            debug = [
                "",
                f"Unit: {selected.type.value}",
                f"State: {selected.current_state}",
                f"Last: {selected.debug.last_transition or '-'}",
                f"Queue: {selected.command_queue[0].type if selected.command_queue else '-'}",
            ]
            for line in debug:
                self.screen.blit(self.font.render(line, True, (180, 205, 230)), (PANEL_X + 12, y))
                y += 21

    def _health(self, x: float, y: float, ratio: float, width: int = 44) -> None:
        pygame = self.pygame
        pygame.draw.rect(self.screen, (62, 42, 42), (x, y, width, 4))
        pygame.draw.rect(self.screen, (84, 220, 124), (x, y, max(0, width * ratio), 4))

    def _text(self, text: str, x: float, y: float, color: tuple[int, int, int]) -> None:
        self.screen.blit(self.font.render(text, True, color), (x, y))


def main() -> None:
    try:
        App().run()
    except ModuleNotFoundError as exc:
        if exc.name == "pygame":
            raise SystemExit("pygame-ce is not installed. Run: python3 -m pip install -e .[dev]") from exc
        raise


if __name__ == "__main__":
    main()

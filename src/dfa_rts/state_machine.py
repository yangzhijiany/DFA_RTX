from __future__ import annotations

from dataclasses import dataclass, field


ENGINE_STATES = {"Dead", "Disabled", "Stunned"}


@dataclass(slots=True)
class Trigger:
    type: str
    name: str | None = None
    command_type: str | None = None


@dataclass(slots=True)
class Condition:
    type: str
    params: dict = field(default_factory=dict)


@dataclass(slots=True)
class Action:
    type: str
    params: dict = field(default_factory=dict)


@dataclass(slots=True)
class State:
    id: str
    name: str
    actions: list[Action] = field(default_factory=list)


@dataclass(slots=True)
class Transition:
    id: str
    from_state: str
    to_state: str
    trigger: Trigger
    condition: Condition | None = None
    priority: int = 0


@dataclass(slots=True)
class StateMachine:
    states: dict[str, State]
    transitions: list[Transition]
    initial_state: str

    def transitions_from(self, state_id: str) -> list[Transition]:
        return [transition for transition in self.transitions if transition.from_state == state_id]

    def validate(self) -> list[str]:
        errors: list[str] = []
        if len(self.states) > 16:
            errors.append("state machine has more than 16 editable states")
        if self.initial_state not in self.states:
            errors.append("initial state is missing")
        for state_id in self.states:
            outgoing = self.transitions_from(state_id)
            if len(outgoing) > 8:
                errors.append(f"state {state_id} has more than 8 transitions")
            if not outgoing and state_id not in ENGINE_STATES:
                errors.append(f"state {state_id} has no exit transition")
        for transition in self.transitions:
            if transition.from_state not in self.states:
                errors.append(f"transition {transition.id} has missing source")
            if transition.to_state not in self.states and transition.to_state not in ENGINE_STATES:
                errors.append(f"transition {transition.id} has missing target")
        reachable = set()
        if self.initial_state in self.states:
            stack = [self.initial_state]
            while stack:
                state_id = stack.pop()
                if state_id in reachable:
                    continue
                reachable.add(state_id)
                stack.extend(t.to_state for t in self.transitions_from(state_id) if t.to_state in self.states)
        for state_id in self.states:
            if state_id not in reachable:
                errors.append(f"state {state_id} is unreachable")
        return errors


def default_worker_machine() -> StateMachine:
    states = {
        "idle": State("idle", "Idle", [Action("idle")]),
        "move": State("move", "Move", [Action("move_to_region", {"region": "command.target"})]),
        "attack": State("attack", "Attack", [Action("move_to_region", {"region": "command.target"}), Action("attack_nearest")]),
        "defend": State("defend", "Defend", [Action("move_to_region", {"region": "command.target"}), Action("attack_nearest")]),
        "harvest": State("harvest", "Harvest", [Action("harvest_nearest")]),
        "return": State("return", "Return", [Action("return_resources")]),
        "done": State("done", "Done", [Action("finish_command")]),
    }
    transitions = [
        Transition("idle_move", "idle", "move", Trigger("command", command_type="move"), priority=10),
        Transition("idle_attack", "idle", "attack", Trigger("command", command_type="attack"), priority=11),
        Transition("idle_defend", "idle", "defend", Trigger("command", command_type="defend"), priority=10),
        Transition("idle_harvest", "idle", "harvest", Trigger("tick"), Condition("no_command"), priority=1),
        Transition("harvest_return", "harvest", "return", Trigger("tick"), Condition("carrying_full"), priority=8),
        Transition("return_harvest", "return", "harvest", Trigger("tick"), Condition("not_carrying"), priority=8),
        Transition("move_done", "move", "done", Trigger("tick"), Condition("arrived"), priority=9),
        Transition("attack_done", "attack", "done", Trigger("tick"), Condition("arrived"), priority=1),
        Transition("defend_idle", "defend", "idle", Trigger("tick"), Condition("no_command"), priority=1),
        Transition("done_idle", "done", "idle", Trigger("tick"), priority=1),
    ]
    return StateMachine(states, transitions, "idle")


def default_combat_machine() -> StateMachine:
    states = {
        "idle": State("idle", "Idle", [Action("idle")]),
        "move": State("move", "Move", [Action("move_to_region", {"region": "command.target"})]),
        "attack": State("attack", "Attack", [Action("move_to_region", {"region": "command.target"}), Action("attack_nearest")]),
        "defend": State("defend", "Defend", [Action("move_to_region", {"region": "command.target"}), Action("attack_nearest")]),
        "engage": State("engage", "Engage", [Action("attack_nearest")]),
        "retreat": State("retreat", "Retreat", [Action("retreat_to_base")]),
        "done": State("done", "Done", [Action("finish_command")]),
    }
    transitions = [
        Transition("low_hp", "idle", "retreat", Trigger("tick"), Condition("hp_below", {"percent": 25}), priority=20),
        Transition("idle_engage", "idle", "engage", Trigger("tick"), Condition("enemy_in_range", {"radius": 110}), priority=12),
        Transition("idle_move", "idle", "move", Trigger("command", command_type="move"), priority=10),
        Transition("idle_attack", "idle", "attack", Trigger("command", command_type="attack"), priority=11),
        Transition("idle_defend", "idle", "defend", Trigger("command", command_type="defend"), priority=10),
        Transition("engage_idle", "engage", "idle", Trigger("tick"), Condition("no_enemy_in_range", {"radius": 120}), priority=8),
        Transition("move_done", "move", "done", Trigger("tick"), Condition("arrived"), priority=8),
        Transition("attack_done", "attack", "done", Trigger("tick"), Condition("arrived"), priority=1),
        Transition("retreat_idle", "retreat", "idle", Trigger("tick"), Condition("arrived"), priority=8),
        Transition("defend_idle", "defend", "idle", Trigger("tick"), Condition("no_command"), priority=1),
        Transition("done_idle", "done", "idle", Trigger("tick"), priority=1),
    ]
    return StateMachine(states, transitions, "idle")

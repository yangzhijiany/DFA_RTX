from __future__ import annotations

import json
from pathlib import Path

from .commands import ArgType, CommandArgDefinition, CommandDefinition, TargetMode, preset_command_definitions
from .entities import Region, Squad
from .math2 import Rect, Vec2
from .state_machine import Action, Condition, State, StateMachine, Transition, Trigger


def command_definition_to_dict(definition: CommandDefinition) -> dict:
    return {
        "id": definition.id,
        "display_name": definition.display_name,
        "target_mode": definition.target_mode.value,
        "preset": definition.preset,
        "arg_schema": [
            {"name": arg.name, "type": arg.type.value, "required": arg.required, "choices": arg.choices}
            for arg in definition.arg_schema
        ],
    }


def command_definition_from_dict(data: dict) -> CommandDefinition:
    return CommandDefinition(
        id=data["id"],
        display_name=data.get("display_name", data["id"].title()),
        target_mode=TargetMode(data["target_mode"]),
        preset=bool(data.get("preset", False)),
        arg_schema=[
            CommandArgDefinition(
                name=arg["name"],
                type=ArgType(arg["type"]),
                required=bool(arg.get("required", False)),
                choices=list(arg.get("choices", [])),
            )
            for arg in data.get("arg_schema", [])
        ],
    )


def load_command_definitions(path: Path) -> dict[str, CommandDefinition]:
    if not path.exists():
        return preset_command_definitions()
    raw = json.loads(path.read_text(encoding="utf-8"))
    definitions = {definition.id: definition for definition in map(command_definition_from_dict, raw)}
    for key, preset in preset_command_definitions().items():
        definitions.setdefault(key, preset)
    return definitions


def save_command_definitions(path: Path, definitions: dict[str, CommandDefinition]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [command_definition_to_dict(definition) for definition in definitions.values()]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def state_machine_to_dict(machine: StateMachine) -> dict:
    return {
        "initial_state": machine.initial_state,
        "states": [
            {
                "id": state.id,
                "name": state.name,
                "actions": [{"type": action.type, "params": action.params} for action in state.actions],
            }
            for state in machine.states.values()
        ],
        "transitions": [
            {
                "id": transition.id,
                "from": transition.from_state,
                "to": transition.to_state,
                "trigger": {
                    "type": transition.trigger.type,
                    "name": transition.trigger.name,
                    "command_type": transition.trigger.command_type,
                },
                "condition": None
                if transition.condition is None
                else {"type": transition.condition.type, "params": transition.condition.params},
                "priority": transition.priority,
            }
            for transition in machine.transitions
        ],
    }


def state_machine_from_dict(data: dict) -> StateMachine:
    states = {
        state["id"]: State(
            state["id"],
            state.get("name", state["id"].title()),
            [Action(action["type"], dict(action.get("params", {}))) for action in state.get("actions", [])],
        )
        for state in data["states"]
    }
    transitions = []
    for transition in data.get("transitions", []):
        condition_data = transition.get("condition")
        transitions.append(
            Transition(
                transition["id"],
                transition["from"],
                transition["to"],
                Trigger(
                    transition["trigger"]["type"],
                    transition["trigger"].get("name"),
                    transition["trigger"].get("command_type"),
                ),
                None if condition_data is None else Condition(condition_data["type"], dict(condition_data.get("params", {}))),
                int(transition.get("priority", 0)),
            )
        )
    return StateMachine(states, transitions, data["initial_state"])


def save_state_machine(path: Path, machine: StateMachine) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state_machine_to_dict(machine), indent=2), encoding="utf-8")


def load_state_machine(path: Path) -> StateMachine:
    return state_machine_from_dict(json.loads(path.read_text(encoding="utf-8")))


def save_session(path: Path, regions: dict[str, Region], squads: dict[str, Squad]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "regions": [
            {
                "id": region.id,
                "tags": region.tags,
                "custom": region.custom,
                "rect": None
                if region.rect is None
                else {"x": region.rect.x, "y": region.rect.y, "w": region.rect.w, "h": region.rect.h},
            }
            for region in regions.values()
            if region.custom
        ],
        "squads": [{"id": squad.id, "name": squad.name, "unit_ids": sorted(squad.unit_ids)} for squad in squads.values()],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_session(path: Path) -> tuple[list[Region], list[Squad]]:
    if not path.exists():
        return [], []
    data = json.loads(path.read_text(encoding="utf-8"))
    regions: list[Region] = []
    for region in data.get("regions", []):
        rect_data = region["rect"]
        rect = Rect(rect_data["x"], rect_data["y"], rect_data["w"], rect_data["h"])
        regions.append(Region(region["id"], rect.center, rect=rect, tags=list(region.get("tags", [])), custom=True))
    squads = [Squad(squad["id"], squad.get("name", squad["id"]), set(squad.get("unit_ids", []))) for squad in data.get("squads", [])]
    return regions, squads

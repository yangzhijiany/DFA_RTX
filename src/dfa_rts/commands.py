from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class TargetMode(StrEnum):
    NONE = "none"
    REGION = "region"
    ENTITY = "entity"
    REGION_OR_ENTITY = "region_or_entity"


class CommandSource(StrEnum):
    GLOBAL = "global"
    SQUAD = "squad"
    MANUAL = "manual"


class ArgType(StrEnum):
    NUMBER = "number"
    BOOLEAN = "boolean"
    STRING = "string"
    ENUM = "enum"


@dataclass(slots=True)
class CommandArgDefinition:
    name: str
    type: ArgType
    required: bool = False
    choices: list[str] = field(default_factory=list)


@dataclass(slots=True)
class CommandDefinition:
    id: str
    display_name: str
    target_mode: TargetMode
    arg_schema: list[CommandArgDefinition] = field(default_factory=list)
    preset: bool = False

    def validate(self, command: "Command") -> tuple[bool, str]:
        has_region = command.target_region_id is not None
        has_entity = command.target_entity_id is not None
        if self.target_mode == TargetMode.NONE and (has_region or has_entity):
            return False, "command does not accept a target"
        if self.target_mode == TargetMode.REGION and not has_region:
            return False, "command requires a region target"
        if self.target_mode == TargetMode.ENTITY and not has_entity:
            return False, "command requires an entity target"
        if self.target_mode == TargetMode.REGION_OR_ENTITY and not (has_region or has_entity):
            return False, "command requires a region or entity target"

        for arg in self.arg_schema:
            if arg.required and arg.name not in command.args:
                return False, f"missing required argument: {arg.name}"
            if arg.name not in command.args:
                continue
            value = command.args[arg.name]
            if arg.type == ArgType.NUMBER and not isinstance(value, (int, float)):
                return False, f"{arg.name} must be a number"
            if arg.type == ArgType.BOOLEAN and not isinstance(value, bool):
                return False, f"{arg.name} must be a boolean"
            if arg.type == ArgType.STRING and not isinstance(value, str):
                return False, f"{arg.name} must be a string"
            if arg.type == ArgType.ENUM and value not in arg.choices:
                return False, f"{arg.name} must be one of {arg.choices}"
        return True, ""


@dataclass(slots=True)
class Command:
    type: str
    target_region_id: str | None = None
    target_entity_id: str | None = None
    args: dict = field(default_factory=dict)
    source: CommandSource = CommandSource.GLOBAL
    id: str = field(default_factory=lambda: uuid4().hex)


def preset_command_definitions() -> dict[str, CommandDefinition]:
    presets = [
        CommandDefinition("move", "Move", TargetMode.REGION, preset=True),
        CommandDefinition("attack", "Attack", TargetMode.REGION_OR_ENTITY, preset=True),
        CommandDefinition("defend", "Defend", TargetMode.REGION, preset=True),
        CommandDefinition("hold", "Hold", TargetMode.NONE, preset=True),
        CommandDefinition("stop", "Stop", TargetMode.NONE, preset=True),
    ]
    return {definition.id: definition for definition in presets}

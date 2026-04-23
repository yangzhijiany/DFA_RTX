from dfa_rts.commands import ArgType, Command, CommandArgDefinition, CommandDefinition, TargetMode, preset_command_definitions
from dfa_rts.game import Game


def test_preset_command_definitions_load() -> None:
    definitions = preset_command_definitions()
    assert definitions["move"].target_mode == TargetMode.REGION
    assert definitions["attack"].target_mode == TargetMode.REGION_OR_ENTITY
    assert definitions["defend"].target_mode == TargetMode.REGION


def test_custom_command_definition_validation_accepts_valid_args() -> None:
    definition = CommandDefinition(
        "kite",
        "Kite",
        TargetMode.REGION,
        [CommandArgDefinition("distance", ArgType.NUMBER, required=True)],
    )
    ok, message = definition.validate(Command("kite", target_region_id="g1", args={"distance": 60}))
    assert ok
    assert message == ""


def test_custom_command_definition_validation_rejects_invalid_target_and_args() -> None:
    definition = CommandDefinition(
        "kite",
        "Kite",
        TargetMode.REGION,
        [CommandArgDefinition("distance", ArgType.NUMBER, required=True)],
    )
    ok, message = definition.validate(Command("kite", args={"distance": "far"}))
    assert not ok
    assert "region" in message


def test_unknown_command_is_rejected() -> None:
    game = Game.new()
    try:
        game.broadcast_command(Command("not_real", target_region_id="mid"))
    except ValueError as exc:
        assert "unknown command" in str(exc)
    else:
        raise AssertionError("unknown command should fail")

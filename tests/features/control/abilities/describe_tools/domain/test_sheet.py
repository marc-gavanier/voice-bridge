from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    NO_HINTS,
    NO_INPUT,
    Attempt,
    Command,
    failed,
    listed,
    sheet_of,
)
from voice_bridge.features.control.domain.action import Argv


def command(name: str) -> Command:
    return Command(
        name=name, title=name, action=Argv(argv=("tool", name)), description="", input_schema=NO_INPUT, hints=NO_HINTS
    )


START = command("start")
STOP = command("stop")


def test_a_failure_keeps_its_reason_and_lists_nothing() -> None:
    assert failed("cobra", "not recognized") == Attempt(source="cobra", outcome="not recognized", commands=())


def test_one_command_is_counted_in_the_singular() -> None:
    assert listed("mcp", (START,)).outcome == "1 command"


def test_several_commands_are_counted_in_the_plural() -> None:
    assert listed("mcp", (START, STOP)).outcome == "2 commands"


def test_no_command_is_said_so() -> None:
    assert listed("mcp", ()).outcome == "no command"


def test_a_listing_keeps_its_source() -> None:
    assert listed("dbus", (START,)).source == "dbus"


def test_a_name_of_128_characters_is_kept() -> None:
    assert listed("mcp", (command("a" * 128),)).commands == (command("a" * 128),)


def test_a_name_longer_than_128_characters_is_left_out() -> None:
    assert listed("mcp", (command("a" * 129),)).commands == ()


def test_an_empty_name_is_left_out() -> None:
    assert listed("mcp", (command(""),)).commands == ()


def test_letters_digits_underscores_dots_and_hyphens_make_a_name() -> None:
    assert listed("mcp", (command("Az09_.-"),)).commands == (command("Az09_.-"),)


def test_a_name_with_a_space_is_left_out() -> None:
    assert listed("mcp", (command("pr create"),)).commands == ()


def test_the_first_of_two_commands_with_one_name_is_kept() -> None:
    first = Command(
        name="play", title="first", action=Argv(argv=("a",)), description="", input_schema=NO_INPUT, hints=NO_HINTS
    )
    second = Command(
        name="play", title="second", action=Argv(argv=("b",)), description="", input_schema=NO_INPUT, hints=NO_HINTS
    )
    assert listed("dbus", (first, second, STOP)).commands == (first, STOP)


def test_the_sheet_takes_the_commands_of_the_first_source_that_lists_some() -> None:
    sheet = sheet_of("gh", (failed("mcp", "not declared"), listed("cobra", (START,)), listed("argcomplete", (STOP,))))
    assert sheet is not None
    assert sheet.commands == (START,)


def test_the_sheet_keeps_its_alias() -> None:
    sheet = sheet_of("gh", (listed("cobra", (START,)),))
    assert sheet is not None
    assert sheet.alias == "gh"


def test_the_sheet_lists_the_sources_tried_up_to_its_own() -> None:
    attempts = (failed("mcp", "not declared"), listed("cobra", (START,)), listed("argcomplete", (STOP,)))
    sheet = sheet_of("gh", attempts)
    assert sheet is not None
    assert sheet.tried == attempts[:2]


def test_a_command_takes_no_input_and_no_hint_by_default() -> None:
    assert (START.input_schema, START.hints, START.description) == (
        NO_INPUT,
        NO_HINTS,
        "",
    )


def test_no_input_is_an_object_without_properties() -> None:
    assert NO_INPUT == {"type": "object", "properties": {}, "additionalProperties": False}

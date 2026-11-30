from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    MCP_TOOL_NAME,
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
        name=name, title=name, action=Argv(argv=("t", name)), description="", input_schema=NO_INPUT, hints=NO_HINTS
    )


NAMES = st.sampled_from(["start", "stop", "pr.create", "pr create", "", "a:b", "x" * 129])
COMMANDS = st.lists(st.builds(command, NAMES))
SOURCES = st.sampled_from(["mcp", "dbus", "cobra", "argcomplete"])
ATTEMPTS = st.lists(
    st.one_of(st.builds(listed, SOURCES, COMMANDS), st.builds(failed, SOURCES, st.just("not recognized"))),
    max_size=5,
)


def first_listing(attempts: list[Attempt]) -> int | None:
    return next((index for index, attempt in enumerate(attempts) if attempt.commands), None)


def names(source: str, commands: list[Command]) -> list[str]:
    return [each.name for each in listed(source, commands).commands]


@given(SOURCES, COMMANDS)
def test_a_listing_keeps_only_names_mcp_accepts(source: str, commands: list[Command]) -> None:
    assert all(MCP_TOOL_NAME.fullmatch(name) for name in names(source, commands))


@given(SOURCES, COMMANDS)
def test_a_listing_keeps_each_name_once(source: str, commands: list[Command]) -> None:
    assert len(names(source, commands)) == len(set(names(source, commands)))


@given(ATTEMPTS)
def test_a_tool_has_a_sheet_exactly_when_a_source_listed_a_command(attempts: list[Attempt]) -> None:
    assert (sheet_of("tool", attempts) is None) == (first_listing(attempts) is None)


@given(ATTEMPTS)
def test_a_sheet_comes_from_the_first_source_that_listed_commands_and_tells_all_before(
    attempts: list[Attempt],
) -> None:
    sheet = sheet_of("tool", attempts)
    index = first_listing(attempts)
    assert sheet is None or (index is not None and sheet.tried == tuple(attempts[: index + 1]))

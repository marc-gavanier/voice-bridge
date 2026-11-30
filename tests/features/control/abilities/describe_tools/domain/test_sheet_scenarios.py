import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    NO_HINTS,
    NO_INPUT,
    Attempt,
    Command,
    Sheet,
    failed,
    listed,
    sheet_of,
)
from voice_bridge.features.control.domain.action import Argv

scenarios("sheet.feature")


def _names(text: str) -> tuple[str, ...]:
    return tuple(name.strip() for name in text.split(","))


def _command(name: str) -> Command:
    return Command(
        name=name, title=name, action=Argv(argv=("tool", name)), description="", input_schema=NO_INPUT, hints=NO_HINTS
    )


@pytest.fixture
def attempts() -> list[Attempt]:
    return []


@given(parsers.parse('the source "{source}" lists the commands "{names}"'))
def _lists(attempts: list[Attempt], source: str, names: str) -> None:
    attempts.append(listed(source, (_command(name) for name in _names(names))))


@given(parsers.parse('the source "{source}" answers "{reason}"'))
def _answers(attempts: list[Attempt], source: str, reason: str) -> None:
    attempts.append(failed(source, reason))


@when(parsers.parse('the sheet of "{alias}" is drawn up'), target_fixture="sheet")
def _drawn_up(attempts: list[Attempt], alias: str) -> Sheet | None:
    return sheet_of(alias, attempts)


@then(parsers.parse('the sheet comes from "{source}"'))
def _comes_from(sheet: Sheet | None, source: str) -> None:
    assert sheet is not None
    assert sheet.source == source


@then(parsers.parse('the sheet lists the commands "{names}"'))
def _lists_commands(sheet: Sheet | None, names: str) -> None:
    assert sheet is not None
    assert tuple(command.name for command in sheet.commands) == _names(names)


@then(parsers.parse('the sheet says it tried "{tried}"'))
def _says_it_tried(sheet: Sheet | None, tried: str) -> None:
    assert sheet is not None
    assert ", ".join(f"{attempt.source}: {attempt.outcome}" for attempt in sheet.tried) == tried


@then("the tool has no sheet")
def _no_sheet(sheet: Sheet | None) -> None:
    assert sheet is None

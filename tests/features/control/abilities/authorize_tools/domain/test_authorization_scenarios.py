from collections.abc import Mapping
from dataclasses import dataclass, field, replace

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    Choice,
    Signature,
    Step,
    acceptance,
    forgotten,
    reachable,
    refusal,
    signature,
    step_for,
    to_ask,
)
from voice_bridge.features.control.domain.documents import Unreadable
from voice_bridge.features.control.domain.tool import Tool

scenarios("authorization.feature")

PROGRAM = "sha256:1"
NEW_PROGRAM = "sha256:2"
UNREADABLE = Unreadable(reason="https://example.org/spec.xml: connection refused")
NO_INPUT: dict[str, object] = {"type": "object", "properties": {}}
ONE_INPUT: dict[str, object] = {"type": "object", "properties": {"at": {"type": "number"}}}


@dataclass(slots=True)
class Start:
    declared: list[Tool] = field(default_factory=list[Tool])
    choices: dict[str, Choice] = field(default_factory=dict[str, Choice])
    programs: dict[str, str | Unreadable] = field(default_factory=dict[str, str | Unreadable])


@dataclass(frozen=True, slots=True)
class Settled:
    steps: Mapping[str, Step]
    forgotten: tuple[str, ...]


def _tool(alias: str) -> Tool:
    return Tool(
        alias=alias, command=alias, mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
    )


def _signatures(names: str) -> tuple[Signature, ...]:
    return tuple(signature(name.strip(), NO_INPUT) for name in names.split(","))


def _taking_a_parameter(names: str, changed: str) -> tuple[Signature, ...]:
    return tuple(signature(each.name, ONE_INPUT) if each.name == changed else each for each in _signatures(names))


def _program(start: Start, alias: str) -> str | Unreadable:
    return start.programs.get(alias, PROGRAM)


@pytest.fixture
def start() -> Start:
    return Start()


@given(parsers.parse('"{alias}" is declared'))
def _declared(start: Start, alias: str) -> None:
    start.declared.append(_tool(alias))


@given(parsers.parse('"{alias}" was refused'))
def _refused(start: Start, alias: str) -> None:
    start.choices[alias] = refusal(_tool(alias))


@given(parsers.parse('"{alias}" was accepted'))
def _accepted(start: Start, alias: str) -> None:
    start.choices[alias] = acceptance(_tool(alias), PROGRAM, ())


@given(parsers.parse('"{alias}" was accepted as another program'))
def _accepted_otherwise(start: Start, alias: str) -> None:
    start.choices[alias] = acceptance(
        Tool(
            alias=alias,
            command="other",
            mcp=None,
            dbus=None,
            dbus_path=None,
            dbus_description=(),
            desktop=None,
            launch=(),
        ),
        PROGRAM,
        (),
    )


@given(parsers.parse('"{alias}" was accepted with another launch command'))
def _accepted_with_another_launch(start: Start, alias: str) -> None:
    start.choices[alias] = acceptance(replace(_tool(alias), launch=(alias, "--other")), PROGRAM, ())


@given(parsers.parse('the program of "{alias}" changed'))
def _changed(start: Start, alias: str) -> None:
    start.programs[alias] = NEW_PROGRAM


@given(parsers.parse('the descriptions of "{alias}" cannot be read'))
def _unreadable(start: Start, alias: str) -> None:
    start.programs[alias] = UNREADABLE


@when("the start of the bridge settles the tools", target_fixture="settled")
def _settle(start: Start) -> Settled:
    steps: dict[str, Step] = {
        tool.alias: step_for(tool, start.choices.get(tool.alias), _program(start, tool.alias))
        for tool in start.declared
    }
    return Settled(steps=steps, forgotten=forgotten(start.choices, start.declared))


@then(parsers.parse('"{alias}" is asked about'))
def _asked(settled: Settled, alias: str) -> None:
    assert settled.steps[alias] == "ask"


@then(parsers.parse('"{alias}" stays refused'))
def _stays_refused(settled: Settled, alias: str) -> None:
    assert settled.steps[alias] == "refused"


@then(parsers.parse('"{alias}" is kept'))
def _kept(settled: Settled, alias: str) -> None:
    assert settled.steps[alias] == "keep"


@then(parsers.parse('"{alias}" keeps its sheet unread'))
def _kept_unread(settled: Settled, alias: str) -> None:
    assert settled.steps[alias] == "unreadable"


@then(parsers.parse('"{alias}" is checked again'))
def _checked_again(settled: Settled, alias: str) -> None:
    assert settled.steps[alias] == "recheck"


@then(parsers.parse('"{alias}" is forgotten'))
def _forgotten(settled: Settled, alias: str) -> None:
    assert settled.forgotten == (alias,)


@then(parsers.parse('"{alias}" is reachable'))
def _reachable(start: Start, alias: str) -> None:
    assert [tool.alias for tool in reachable(start.declared, start.choices)] == [alias]


@then(parsers.parse('"{alias}" is not reachable'))
def _not_reachable(start: Start) -> None:
    assert reachable(start.declared, start.choices) == ()


@given(parsers.parse('the accepted commands "{names}"'), target_fixture="accepted")
def _accepted_commands(names: str) -> tuple[Signature, ...]:
    return _signatures(names)


@when(parsers.parse('the new sheet lists "{names}"'), target_fixture="asking")
def _new_sheet(accepted: tuple[Signature, ...], names: str) -> tuple[Signature, ...]:
    return to_ask(accepted, _signatures(names))


@when(parsers.parse('the new sheet lists "{names}" where "{changed}" takes a parameter'), target_fixture="asking")
def _new_parameters(accepted: tuple[Signature, ...], names: str, changed: str) -> tuple[Signature, ...]:
    return to_ask(accepted, _taking_a_parameter(names, changed))


@then("no command needs asking")
def _nothing_to_ask(asking: tuple[Signature, ...]) -> None:
    assert asking == ()


@then(parsers.parse('the commands needing asking are "{names}"'))
def _to_ask(asking: tuple[Signature, ...], names: str) -> None:
    assert [each.name for each in asking] == [name.strip() for name in names.split(",")]

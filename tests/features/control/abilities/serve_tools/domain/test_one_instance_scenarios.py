from dataclasses import dataclass, field

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.control.abilities.serve_tools.domain.one_instance import (
    ALREADY_RUNNING,
    LAUNCHING,
    Opening,
    Step,
    Unopened,
    next_step,
)
from voice_bridge.features.control.domain.action import Action, DbusMethod

scenarios("one_instance.feature")

STANDARD = {
    "org.mpris.MediaPlayer2.Player.OpenUri": ("/org/mpris/MediaPlayer2", "s"),
    "org.freedesktop.Application.Open": ("/org/mpris/MediaPlayer2", "asa{sv}"),
}


def bus_name(alias: str) -> str:
    return f"org.mpris.MediaPlayer2.{alias}"


def targets_of(text: str) -> tuple[str, ...]:
    return tuple(target.strip() for target in text.split(","))


def values_of(member: str, uris: tuple[str, ...]) -> tuple[object, ...]:
    return uris if member == "OpenUri" else (list(uris), {})


@dataclass(slots=True, kw_only=True)
class Running:
    alias: str = ""
    owned: bool = False
    actions: list[Action] = field(default_factory=list[Action])


@pytest.fixture
def running() -> Running:
    return Running()


@given(parsers.parse('the name of "{alias}" has no owner'))
def _free(running: Running, alias: str) -> None:
    running.alias = alias
    running.owned = False


@given(parsers.parse('the name of "{alias}" has an owner'))
def _owned(running: Running, alias: str) -> None:
    running.alias = alias
    running.owned = True


@given(parsers.parse('its sheet accepts "{command}"'))
def _accepts(running: Running, command: str) -> None:
    interface, _, member = command.rpartition(".")
    path, signature = STANDARD[command]
    running.actions.append(
        DbusMethod(
            destination=bus_name(running.alias),
            path=path,
            interface=interface,
            member=member,
            signature=signature,
            returns="",
        )
    )


@when(parsers.parse('"{alias}" is launched with "{targets}"'), target_fixture="step")
def _launched(running: Running, alias: str, targets: str) -> Step:
    return next_step(bus_name(alias), owned=running.owned, actions=tuple(running.actions), uris=targets_of(targets))


@when(parsers.parse('"{alias}" is launched without targets'), target_fixture="step")
def _launched_alone(running: Running, alias: str) -> Step:
    return next_step(bus_name(alias), owned=running.owned, actions=tuple(running.actions), uris=())


@then("the tool is started")
def _started(step: Step) -> None:
    assert step == LAUNCHING


@then("the tool already runs")
def _already(step: Step) -> None:
    assert step == ALREADY_RUNNING


@then("the targets are left unopened")
def _unopened(step: Step) -> None:
    assert isinstance(step, Unopened)


@then(parsers.parse('"{member}" is called with "{uris}"'))
def _called(step: Step, member: str, uris: str) -> None:
    assert isinstance(step, Opening)
    assert step.call.action.member == member
    assert step.call.values == values_of(member, targets_of(uris))

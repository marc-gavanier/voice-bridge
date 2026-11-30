from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

import anyio
import pytest
from dbus_fast import Message, MessageType
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.serve_tools.domain.one_instance import Presence
from voice_bridge.features.control.abilities.serve_tools.implementation.bus_names import BusNames
from voice_bridge.features.control.domain.ports import Done, Failed

pytestmark = pytest.mark.anyio

NAME: Final = "org.mpris.MediaPlayer2.vlc"
BUS: Final = "org.freedesktop.DBus"
BUS_PATH: Final = "/org/freedesktop/DBus"
MONITORING: Final = "org.freedesktop.DBus.Monitoring"


@asynccontextmanager
async def owner(address: str, *names: str) -> AsyncGenerator[MessageBus]:
    bus = await MessageBus(bus_address=address).connect()
    try:
        for name in names:
            _ = await bus.request_name(name)
        yield bus
    finally:
        bus.disconnect()


async def test_a_name_nobody_holds_is_free(bus: str) -> None:
    assert await BusNames(timeout=5.0, address=bus).presence(NAME) == Presence(owned=False, strays=())


async def test_a_name_held_by_a_program_is_owned(bus: str) -> None:
    async with owner(bus, NAME):
        assert await BusNames(timeout=5.0, address=bus).presence(NAME) == Presence(owned=True, strays=())


async def test_a_second_instance_of_the_tool_is_reported_as_a_stray(bus: str) -> None:
    async with owner(bus, NAME), owner(bus, f"{NAME}.instance42"):
        presence = await BusNames(timeout=5.0, address=bus).presence(NAME)
    assert presence == Presence(owned=True, strays=(f"{NAME}.instance42",))


async def test_a_name_the_bus_refuses_says_why(bus: str) -> None:
    outcome = await BusNames(timeout=5.0, address=bus).claimed("it's")
    assert outcome == Failed(reason="org.freedesktop.DBus.Error.MatchRuleInvalid: the bus refused AddMatch")


async def test_an_unreachable_bus_says_so(tmp_path: Path) -> None:
    outcome = await BusNames(timeout=5.0, address=f"unix:path={tmp_path / 'absent'}").presence(NAME)
    assert isinstance(outcome, Failed)
    assert outcome.reason.startswith("session bus unreachable: ")


async def test_a_bus_that_does_not_answer_fails_in_time(tmp_path: Path) -> None:
    path = tmp_path / "silent"
    async with await anyio.create_unix_listener(path):
        outcome = await BusNames(timeout=0.2, address=f"unix:path={path}").presence(NAME)
    assert outcome == Failed(reason="the session bus did not answer in time")


async def test_a_name_already_held_is_claimed(bus: str) -> None:
    async with owner(bus, NAME):
        assert await BusNames(timeout=5.0, address=bus).claimed(NAME) == Done(value=None)


def spotting(seen: anyio.Event) -> Callable[[Message], bool]:
    def handle(message: Message) -> bool:
        spied = message.message_type is MessageType.METHOD_CALL
        if spied and message.member == "AddMatch" and NAME in str(message.body):
            seen.set()
        return spied

    return handle


@asynccontextmanager
async def subscriptions(address: str) -> AsyncGenerator[anyio.Event]:
    spy = await MessageBus(bus_address=address).connect()
    seen = anyio.Event()
    spy.add_message_handler(spotting(seen))
    rule = "type='method_call',interface='org.freedesktop.DBus',member='AddMatch'"
    _ = await spy.call(
        Message(
            destination=BUS,
            path=BUS_PATH,
            interface=MONITORING,
            member="BecomeMonitor",
            signature="asu",
            body=[[rule], 0],
        )
    )
    try:
        yield seen
    finally:
        spy.disconnect()


async def test_a_name_taken_while_waiting_is_claimed(bus: str) -> None:
    claims: list[object] = []
    names = BusNames(timeout=5.0, address=bus)

    async def claim() -> None:
        claims.append(await names.claimed(NAME))

    async with subscriptions(bus) as subscribed, owner(bus) as player, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(claim)
        with anyio.fail_after(5):
            await subscribed.wait()
        _ = await player.request_name(NAME)
    assert claims == [Done(value=None)]


async def test_a_name_nobody_takes_in_time_fails(bus: str) -> None:
    async with owner(bus, "org.example.Other"):
        outcome = await BusNames(timeout=0.2, address=bus).claimed(NAME)
    assert outcome == Failed(reason=f"{NAME} was not taken within 0.2 s: the program cannot be driven")


async def test_a_claim_on_an_unreachable_bus_says_so(tmp_path: Path) -> None:
    outcome = await BusNames(timeout=5.0, address=f"unix:path={tmp_path / 'absent'}").claimed(NAME)
    assert isinstance(outcome, Failed)
    assert outcome.reason.startswith("session bus unreachable: ")

from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import Final, cast

import anyio
import pytest
from anyio.abc import Process
from dbus_fast import Message, MessageType, Variant
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.watch_tools.domain.watch import ACTIVITIES, Watched
from voice_bridge.features.control.abilities.watch_tools.implementation.session_watch import (
    ToolWatch,
    signal_handler,
    watch_tools,
)
from voice_bridge.features.control.domain.running import Running

pytestmark = pytest.mark.anyio

PLAYER: Final = "org.mpris.MediaPlayer2.player"
PATH: Final = "/org/mpris/MediaPlayer2"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"
(ACTIVITY,) = ACTIVITIES
WATCHED: Final = Watched(alias="Player", destination=PLAYER, path=PATH, activity=ACTIVITY)
PATIENCE: Final = 5.0


@dataclass(slots=True)
class Player:
    status: str | None

    def answer(self, message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL or message.member != "Get":
            return None
        if self.status is None:
            return Message.new_error(message, "org.freedesktop.DBus.Error.UnknownProperty", "no status")
        return Message.new_method_return(message, "v", [Variant("s", self.status)])


async def served(address: str, player: Player, name: str = PLAYER) -> MessageBus:
    service = await MessageBus(bus_address=address).connect()
    service.add_message_handler(player.answer)
    _ = await service.request_name(name)
    return service


async def emitted(service: MessageBus, signal: Message) -> None:
    send = cast("Callable[[MessageBus, Message], Awaitable[object]]", MessageBus.send)
    _ = await send(service, signal)


async def plays(service: MessageBus, status: str, interface: str = ACTIVITY.interface) -> None:
    body: list[object] = [interface, {ACTIVITY.property: Variant("s", status)}, []]
    await emitted(service, Message.new_signal(PATH, PROPERTIES, "PropertiesChanged", "sa{sv}as", body))


async def polled(condition: Callable[[], bool]) -> None:
    if condition():
        return
    await anyio.sleep(0.01)
    await polled(condition)


async def until(condition: Callable[[], bool]) -> None:
    with anyio.fail_after(PATIENCE):
        await polled(condition)


@asynccontextmanager
async def watching(address: str, *tools: Watched) -> AsyncGenerator[ToolWatch]:
    watch = ToolWatch(tools=tools)
    async with anyio.create_task_group() as tasks:
        await tasks.start(partial(watch_tools, watch, address=address))
        yield watch
        tasks.cancel_scope.cancel()


def runs(watch: ToolWatch, *expected: Running) -> Callable[[], bool]:
    return lambda: watch.running() == expected


async def test_a_player_already_playing_is_running_and_active(bus: str) -> None:
    service = await served(bus, Player("Playing"))
    async with watching(bus, WATCHED) as watch:
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=True, rank=None)))
    service.disconnect()


async def test_a_player_that_starts_while_watched_is_ranked(bus: str) -> None:
    async with watching(bus, WATCHED) as watch:
        service = await served(bus, Player("Playing"))
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=True, rank=1)))
    service.disconnect()


async def test_an_instance_of_a_player_is_seen_under_its_own_name(bus: str) -> None:
    instance = f"{PLAYER}.instance4242"
    async with watching(bus, WATCHED) as watch:
        service = await served(bus, Player("Paused"), instance)
        await until(runs(watch, Running(alias="Player", name=instance, active=False, rank=None)))
    service.disconnect()


async def test_a_player_that_starts_playing_becomes_active(bus: str) -> None:
    service = await served(bus, Player("Paused"))
    async with watching(bus, WATCHED) as watch:
        await until(lambda: bool(watch.running()))
        await plays(service, "Playing")
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=True, rank=1)))
    service.disconnect()


async def test_a_change_on_another_interface_is_ignored(bus: str) -> None:
    service = await served(bus, Player("Paused"))
    async with watching(bus, WATCHED) as watch:
        await until(lambda: bool(watch.running()))
        await plays(service, "Playing", "org.example.Other")
        await plays(service, "Stopped")
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=False, rank=None)))
    service.disconnect()


async def test_a_change_of_another_property_is_ignored(bus: str) -> None:
    service = await served(bus, Player("Playing"))
    async with watching(bus, WATCHED) as watch:
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=True, rank=None)))
        body: list[object] = [ACTIVITY.interface, {"Volume": Variant("d", 0.5)}, []]
        await emitted(service, Message.new_signal(PATH, PROPERTIES, "PropertiesChanged", "sa{sv}as", body))
        await plays(service, "Stopped")
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=False, rank=None)))
    service.disconnect()


def test_a_signal_the_watch_did_not_ask_for_changes_nothing() -> None:
    sending, receiving = anyio.create_memory_object_stream[tuple[str, str]](1)
    watch = ToolWatch(tools=(WATCHED,))
    signal_handler(watch, sending)(Message.new_signal("/", "org.example.Other", "Changed"))
    sending.close()
    receiving.close()
    assert watch.running() == ()


async def test_a_player_that_leaves_no_longer_runs(bus: str) -> None:
    service = await served(bus, Player("Playing"))
    async with watching(bus, WATCHED) as watch:
        await until(lambda: bool(watch.running()))
        service.disconnect()
        await until(runs(watch))


async def test_a_player_whose_status_cannot_be_read_is_not_active(bus: str) -> None:
    service = await served(bus, Player(None))
    async with watching(bus, WATCHED) as watch:
        await until(runs(watch, Running(alias="Player", name=PLAYER, active=False, rank=None)))
    service.disconnect()


async def test_a_tool_without_an_activity_is_only_seen(bus: str) -> None:
    quiet = Watched(alias="Quiet", destination="org.example.quiet", path="/", activity=None)
    async with watching(bus, quiet) as watch:
        service = await served(bus, Player(None), "org.example.quiet")
        await until(runs(watch, Running(alias="Quiet", name="org.example.quiet", active=False, rank=None)))
    service.disconnect()


async def test_an_unreachable_bus_leaves_nothing_watched(caplog: pytest.LogCaptureFixture) -> None:
    watch = ToolWatch(tools=(WATCHED,))
    await watch_tools(watch, address="unix:path=/nonexistent/voice-bridge-test")
    assert "watched tools: off, the session bus cannot be reached" in caplog.text


async def test_a_bus_that_goes_away_ends_the_watch(
    stoppable_bus: tuple[str, Process], caplog: pytest.LogCaptureFixture
) -> None:
    address, daemon = stoppable_bus
    watch = ToolWatch(tools=(WATCHED,))
    async with anyio.create_task_group() as tasks:
        await tasks.start(partial(watch_tools, watch, address=address))
        daemon.terminate()
    assert "watched tools: off, the session bus went away" in caplog.text

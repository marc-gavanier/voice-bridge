from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Final

import anyio
import pytest
from anyio.abc import Process
from dbus_fast import Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.introspection import Node

from voice_bridge.features.control.abilities.take_orders.domain.orders import Notification
from voice_bridge.features.control.abilities.take_orders.domain.ports import Bridge
from voice_bridge.features.control.abilities.take_orders.implementation.session_bus import (
    INTERFACE,
    NAME,
    PATH,
    take_orders,
)

pytestmark = pytest.mark.anyio

EXPIRIES: Final = {"timer": 60.0, "task": 600.0}
PUBLISHED: Final = Path(__file__).parents[6] / "interfaces" / f"{NAME}.xml"


@dataclass(slots=True)
class FakeBridge:
    orders: list[str | Notification] = field(default_factory=list[str | Notification])

    def cut(self) -> None:
        self.orders.append("cut")

    def notify(self, notification: Notification, /) -> None:
        self.orders.append(notification)


@asynccontextmanager
async def serving(address: str, bridge: Bridge) -> AsyncGenerator[MessageBus]:
    async with anyio.create_task_group() as tasks:
        await tasks.start(partial(take_orders, bridge, EXPIRIES, address=address))
        client = await MessageBus(bus_address=address).connect()
        yield client
        client.disconnect()
        tasks.cancel_scope.cancel()


def order(member: str, signature: str = "", body: list[object] | None = None) -> Message:
    return Message(
        destination=NAME, path=PATH, interface=INTERFACE, member=member, signature=signature, body=body or []
    )


@dataclass(frozen=True, slots=True)
class Reply:
    kind: MessageType | None
    error: str | None
    body: object


def reply_of(message: Message | None) -> Reply:
    if message is None:
        return Reply(kind=None, error=None, body=None)
    return Reply(kind=message.message_type, error=message.error_name, body=message.body)


async def called(address: str, message: Message) -> tuple[Reply, list[str | Notification]]:
    bridge = FakeBridge()
    async with serving(address, bridge) as client:
        reply = await client.call(message)
    return reply_of(reply), bridge.orders


async def test_a_cut_asked_on_the_session_bus_reaches_the_bridge(bus: str) -> None:
    _, orders = await called(bus, order("Cut"))
    assert orders == ["cut"]


async def test_a_cut_is_answered_once_done(bus: str) -> None:
    reply, _ = await called(bus, order("Cut"))
    assert reply.kind is MessageType.METHOD_RETURN


async def test_an_announcement_of_a_known_kind_reaches_the_bridge_with_its_delay(bus: str) -> None:
    _, orders = await called(bus, order("Announce", "ss", ["Your tea is ready.", "timer"]))
    assert orders == [Notification(sentence="Your tea is ready.", kind="timer", expires_after=60.0)]


async def test_an_announcement_of_an_unknown_kind_is_refused_with_its_reason(bus: str) -> None:
    reply, _ = await called(bus, order("Announce", "ss", ["Your tea is ready.", "alarm"]))
    assert (reply.error, reply.body) == (
        f"{NAME}.Error.UnknownKind",
        ["unknown kind 'alarm': the kinds are task, timer"],
    )


async def test_an_announcement_refused_reaches_nothing(bus: str) -> None:
    _, orders = await called(bus, order("Announce", "ss", ["  ", "timer"]))
    assert orders == []


async def test_an_announcement_with_other_arguments_is_an_unknown_method(bus: str) -> None:
    reply, _ = await called(bus, order("Announce", "s", ["Your tea is ready."]))
    assert reply.error == "org.freedesktop.DBus.Error.UnknownMethod"


async def test_a_method_the_interface_does_not_have_is_an_unknown_method(bus: str) -> None:
    reply, _ = await called(bus, order("Reload"))
    assert reply.error == "org.freedesktop.DBus.Error.UnknownMethod"


async def test_the_bridge_still_answers_a_ping(bus: str) -> None:
    ping = Message(destination=NAME, path=PATH, interface="org.freedesktop.DBus.Peer", member="Ping")
    reply, _ = await called(bus, ping)
    assert reply.kind is MessageType.METHOD_RETURN


async def test_every_call_is_logged_with_its_caller(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await called(bus, order("Cut"))
    assert f"local control: {INTERFACE}.Cut called by :1." in caplog.text


async def test_an_announcement_refused_is_logged_with_its_reason(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await called(bus, order("Announce", "ss", ["  ", "timer"]))
    assert "refused: the sentence says nothing" in caplog.text


async def introspected(address: str) -> Node:
    async with serving(address, FakeBridge()) as client:
        return await client.introspect(NAME, PATH)


def members(node: Node) -> list[tuple[str, list[tuple[str | None, str]]]]:
    ours = next(each for each in node.interfaces if each.name == INTERFACE)
    return [(method.name, [(arg.name, arg.type.signature) for arg in method.in_args]) for method in ours.methods]


async def test_the_interface_the_bridge_serves_is_the_one_its_published_description_gives(bus: str) -> None:
    published = Node.parse(PUBLISHED.read_text(encoding="utf-8"))
    assert members(await introspected(bus)) == members(published)


async def test_a_name_owned_by_another_program_leaves_local_control_off(
    bus: str, caplog: pytest.LogCaptureFixture
) -> None:
    other = await MessageBus(bus_address=bus).connect()
    _ = await other.request_name(NAME)
    async with serving(bus, FakeBridge()):
        pass
    other.disconnect()
    assert "local control is off: another program, maybe another bridge, owns" in caplog.text


async def test_a_session_bus_out_of_reach_leaves_local_control_off(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    await take_orders(FakeBridge(), EXPIRIES, address=f"unix:path={tmp_path / 'none'}")
    assert "local control is off: the session bus cannot be reached" in caplog.text


async def test_a_session_bus_that_goes_away_leaves_local_control_off(
    stoppable_bus: tuple[str, Process], caplog: pytest.LogCaptureFixture
) -> None:
    address, daemon = stoppable_bus
    async with anyio.create_task_group() as tasks:
        await tasks.start(partial(take_orders, FakeBridge(), EXPIRIES, address=address))
        daemon.terminate()
        _ = await daemon.wait()
    assert "local control is off: the session bus went away" in caplog.text

import secrets
from collections.abc import Callable, Mapping
from typing import Final

import pytest
from dbus_fast import Message, MessageType
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import failed
from voice_bridge.features.control.abilities.describe_tools.implementation.dbus_introspection import (
    DbusIntrospection,
)
from voice_bridge.features.control.domain.action import DbusMethod
from voice_bridge.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio

VLC: Final = "org.mpris.MediaPlayer2.vlc"
PATIENCE: Final = 10.0
HEADER: Final = (
    '<!DOCTYPE node PUBLIC "-//freedesktop//DTD D-BUS Object Introspection 1.0//EN" '
    '"http://www.freedesktop.org/standards/dbus/1.0/introspect.dtd">'
)
STANDARD: Final = (
    '<interface name="org.freedesktop.DBus.Introspectable">'
    '<method name="Introspect"><arg name="data" direction="out" type="s"/></method>'
    "</interface>"
)
MPRIS: Final = (
    f"{HEADER}<node>{STANDARD}"
    '<interface name="org.mpris.MediaPlayer2.Player">'
    '<method name="PlayPause"/>'
    '<method name="Seek"><arg name="Offset" direction="in" type="x"/></method>'
    '<property name="Volume" type="d" access="readwrite"/>'
    "</interface>"
    '<interface name="org.mpris.MediaPlayer2.TrackList">'
    '<method name="GetTracksMetadata"><arg name="TrackIds" direction="in" type="ao"/>'
    '<arg name="Metadata" direction="out" type="aa{sv}"/></method>'
    "</interface></node>"
)
RECORDED: Final = {
    "/": f"{HEADER}<node>{STANDARD}<node name='org'/></node>",
    "/org": f"{HEADER}<node><node name='mpris'/></node>",
    "/org/mpris": f"{HEADER}<node><node name='MediaPlayer2'/></node>",
    "/org/mpris/MediaPlayer2": MPRIS,
}


def answering(recorded: Mapping[str, str]) -> Callable[[Message], Message | bool | None]:
    def handler(message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL or message.member != "Introspect":
            return None
        path = message.path or ""
        if path not in recorded:
            return Message.new_error(message, "org.freedesktop.DBus.Error.UnknownObject", "no such object")
        return Message.new_method_return(message, "s", [recorded[path]])

    return handler


async def served(address: str, name: str, recorded: Mapping[str, str]) -> MessageBus:
    service = await MessageBus(bus_address=address).connect()
    service.add_message_handler(answering(recorded))
    _ = await service.request_name(name)
    return service


def source(address: str, *, largest: int = 64) -> DbusIntrospection:
    return DbusIntrospection(timeout=PATIENCE, largest=largest, address=address)


async def test_a_player_on_the_bus_lists_its_methods_and_properties(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await source(bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert tuple(command.name for command in attempt.commands) == (
        "org.mpris.MediaPlayer2.Player.PlayPause",
        "org.mpris.MediaPlayer2.Player.Seek",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "org.mpris.MediaPlayer2.Player.Volume.Set",
        "org.mpris.MediaPlayer2.TrackList.GetTracksMetadata",
    )


async def test_a_method_is_called_on_the_object_that_holds_it(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await source(bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert attempt.commands[1].action == DbusMethod(
        destination=VLC,
        path="/org/mpris/MediaPlayer2",
        interface="org.mpris.MediaPlayer2.Player",
        member="Seek",
        signature="x",
        returns="",
    )


async def test_a_method_returns_what_its_output_arguments_say(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await source(bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert attempt.commands[-1].action == DbusMethod(
        destination=VLC,
        path="/org/mpris/MediaPlayer2",
        interface="org.mpris.MediaPlayer2.TrackList",
        member="GetTracksMetadata",
        signature="ao",
        returns="aa{sv}",
    )


async def test_the_walk_stops_at_its_largest_number_of_objects(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await source(bus, largest=3).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert attempt == failed("dbus", "no command")


async def test_a_name_nobody_owns_is_not_running_and_never_started(bus: str) -> None:
    assert await source(bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    ) == failed("dbus", "not running")


async def test_an_application_refusing_introspection_says_why(bus: str) -> None:
    service = await served(bus, VLC, {})
    attempt = await source(bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert attempt == failed("dbus", "refused: org.freedesktop.DBus.Error.UnknownObject")


async def test_unreadable_introspection_fails(bus: str) -> None:
    service = await served(bus, VLC, {"/": "<node><broken"})
    attempt = await source(bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert attempt.outcome.startswith("bus unreachable or unreadable: ")


async def test_an_unreachable_bus_fails() -> None:
    address = f"unix:abstract=voice-bridge-test-absent-{secrets.token_hex(8)}"
    attempt = await source(address).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    assert attempt.outcome.startswith("bus unreachable or unreadable: ")


def silent(message: Message) -> bool:
    return message.member == "Introspect"


async def test_an_application_that_never_answers_fails_in_time(bus: str) -> None:
    service = await MessageBus(bus_address=bus).connect()
    service.add_message_handler(silent)
    _ = await service.request_name(VLC)
    attempt = await DbusIntrospection(timeout=0.2, largest=64, address=bus).commands(
        Tool(
            alias="VLC", dbus=VLC, command=None, mcp=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    )
    service.disconnect()
    assert attempt == failed("dbus", "no answer in time")


async def test_a_tool_without_a_d_bus_name_is_not_asked() -> None:
    assert await DbusIntrospection(timeout=PATIENCE, largest=64).commands(
        Tool(
            alias="gh", command="gh", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    ) == failed("dbus", "no D-Bus name declared")

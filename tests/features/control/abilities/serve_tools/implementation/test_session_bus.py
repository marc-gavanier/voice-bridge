import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final, cast

import pytest
from dbus_fast import Message, MessageType, SignatureTree, Variant
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.serve_tools.domain.calls import MethodCall, PropertyRead, PropertyWrite
from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed
from voice_bridge.features.control.abilities.serve_tools.implementation.session_bus import (
    NotCarriedError,
    SessionBus,
    dbus_value,
    json_value,
    snake_case,
)
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty

pytestmark = pytest.mark.anyio

VLC: Final = "org.mpris.MediaPlayer2.vlc"
PATH: Final = "/org/mpris/MediaPlayer2"
PLAYER: Final = "org.mpris.MediaPlayer2.Player"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"
SEEK: Final = DbusMethod(destination=VLC, path=PATH, interface=PLAYER, member="Seek", signature="x", returns="")
METADATA: Final = DbusMethod(
    destination=VLC, path=PATH, interface=PLAYER, member="GetMetadata", signature="a{sv}", returns="a{sv}"
)
BROKEN: Final = DbusMethod(destination=VLC, path=PATH, interface=PLAYER, member="Break", signature="", returns="")
LIAR: Final = DbusMethod(destination=VLC, path=PATH, interface=PLAYER, member="Lie", signature="", returns="s")
VOLUME: Final = DbusProperty(
    destination=VLC, path=PATH, interface=PLAYER, property="Volume", signature="d", operation="get"
)
SET_VOLUME: Final = DbusProperty(
    destination=VLC, path=PATH, interface=PLAYER, property="Volume", signature="d", operation="set"
)


@dataclass(slots=True)
class Player:
    received: list[tuple[str, list[object]]] = field(default_factory=list[tuple[str, list[object]]])

    def answer(self, message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL:
            return None
        body = cast("list[object]", message.body)
        self.received.append((message.member or "", body))
        replies: dict[str, Callable[[], Message]] = {
            "Seek": lambda: Message.new_method_return(message),
            "GetMetadata": lambda: Message.new_method_return(message, "a{sv}", body),
            "Lie": lambda: Message.new_method_return(message, "i", [1]),
            "Get": lambda: Message.new_method_return(message, "v", [Variant("d", 0.5)]),
            "Set": lambda: Message.new_method_return(message),
        }
        reply = replies.get(message.member or "")
        return Message.new_error(message, "org.example.Error.Broken", "broken") if reply is None else reply()


async def served(address: str, player: Player) -> MessageBus:
    service = await MessageBus(bus_address=address).connect()
    service.add_message_handler(player.answer)
    _ = await service.request_name(VLC)
    return service


async def test_a_method_is_called_with_its_arguments(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).call(MethodCall(action=SEEK, values=(5,)))
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("Seek", [5])])


async def test_what_a_method_returns_comes_back_as_json(bus: str) -> None:
    service = await served(bus, Player())
    call = MethodCall(action=METADATA, values=({"xesam:title": "Song", "xesam:trackNumber": 3},))
    outcome = await SessionBus(timeout=5.0, address=bus).call(call)
    service.disconnect()
    assert outcome == Done(value={"xesam:title": "Song", "xesam:trackNumber": 3})


async def test_a_property_is_read(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).read(PropertyRead(action=VOLUME))
    service.disconnect()
    assert outcome == Done(value=0.5)


async def test_a_property_is_set_to_its_value(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).write(PropertyWrite(action=SET_VOLUME, value=1))
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("Set", [PLAYER, "Volume", Variant("d", 1.0)])])


async def test_an_application_not_on_the_bus_is_not_running(bus: str) -> None:
    outcome = await SessionBus(timeout=5.0, address=bus).call(MethodCall(action=SEEK, values=(5,)))
    assert outcome == Failed(reason="the application is not running: launch it first")


async def test_an_error_of_the_application_is_said(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).call(MethodCall(action=BROKEN, values=()))
    service.disconnect()
    assert outcome == Failed(reason="org.example.Error.Broken: broken")


async def test_an_answer_of_another_type_than_described_is_refused(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).call(MethodCall(action=LIAR, values=()))
    service.disconnect()
    assert outcome == Failed(
        reason='com.dubstepdish.dbus.next.ClientError: method call returned unexpected signature: "i"'
    )


def silent(message: Message) -> bool:
    return message.member == "Get"


async def test_an_application_that_never_answers_fails_in_time(bus: str) -> None:
    service = await MessageBus(bus_address=bus).connect()
    service.add_message_handler(silent)
    _ = await service.request_name(VLC)
    outcome = await SessionBus(timeout=0.2, address=bus).read(PropertyRead(action=VOLUME))
    service.disconnect()
    assert outcome == Failed(reason="no answer in time")


def reason_start(outcome: Done | Failed) -> str:
    return outcome.reason[: len("session bus unreachable: ")] if isinstance(outcome, Failed) else ""


async def test_an_unreachable_bus_says_so() -> None:
    address = f"unix:abstract=voice-bridge-test-absent-{secrets.token_hex(8)}"
    outcome = await SessionBus(timeout=5.0, address=address).read(PropertyRead(action=VOLUME))
    assert reason_start(outcome) == "session bus unreachable: "


async def test_an_argument_of_the_wrong_type_is_refused_before_the_bus() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").call(
        MethodCall(action=SEEK, values=("5",))
    )
    assert outcome == Failed(reason="'5' cannot be passed as the D-Bus type x")


async def test_a_value_of_the_wrong_type_is_refused_before_the_bus() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").write(
        PropertyWrite(action=SET_VOLUME, value="loud")
    )
    assert outcome == Failed(reason="'loud' cannot be passed as the D-Bus type d")


@pytest.mark.parametrize(
    ("member", "snake"),
    [("PlayPause", "play_pause"), ("CanGoNext", "can_go_next"), ("OpenUri", "open_uri"), ("Volume", "volume")],
)
def test_a_member_is_named_as_dbus_fast_names_it(member: str, snake: str) -> None:
    assert snake_case(member) == snake


def converted(signature: str, value: object) -> object:
    return dbus_value(SignatureTree(signature).types[0], value)


@pytest.mark.parametrize(
    ("signature", "value", "expected"),
    [
        ("b", True, True),
        ("x", -5, -5),
        ("y", 255, 255),
        ("d", 1, 1.0),
        ("d", 0.5, 0.5),
        ("s", "Playlist", "Playlist"),
        ("o", "/org/mpris/track/1", "/org/mpris/track/1"),
        ("o", "/", "/"),
        ("g", "a{sv}", "a{sv}"),
        ("v", True, Variant("b", value=True)),
        ("v", 3, Variant("x", 3)),
        ("v", 0.5, Variant("d", 0.5)),
        ("v", "on", Variant("s", "on")),
        ("as", ["a", "b"], ["a", "b"]),
        ("a{sv}", {"rate": 1.5}, {"rate": Variant("d", 1.5)}),
        ("a{ix}", {"7": 8}, {7: 8}),
        ("a{ds}", {"0.5": "half"}, {0.5: "half"}),
        ("(sx)", ["a", 1], ["a", 1]),
    ],
)
def test_a_json_value_becomes_the_d_bus_value_of_its_type(signature: str, value: object, expected: object) -> None:
    assert converted(signature, value) == expected


@pytest.mark.parametrize(
    ("signature", "value"),
    [
        ("b", 1),
        ("x", True),
        ("x", 1.5),
        ("y", 256),
        ("y", -1),
        ("d", True),
        ("d", "1"),
        ("s", 1),
        ("v", None),
        ("v", [1]),
        ("as", "a"),
        ("as", {"a": "b"}),
        ("a{sv}", ["a"]),
        ("a{ix}", {"seven": 8}),
        ("(sx)", ["a"]),
        ("(sx)", "a1"),
        ("h", 3),
        ("s", "a\0b"),
        ("o", "not a path"),
        ("o", "/org/"),
        ("g", "a{"),
    ],
)
def test_a_json_value_of_another_type_is_refused(signature: str, value: object) -> None:
    with pytest.raises(NotCarriedError, match="cannot be passed as the D-Bus type"):
        _ = converted(signature, value)


def test_a_variant_comes_back_as_its_value() -> None:
    assert json_value(Variant("a{sv}", {"title": Variant("s", "Song")})) == {"title": "Song"}


def test_bytes_and_structures_come_back_as_lists() -> None:
    assert json_value((b"ab", ("x", 1))) == [[97, 98], ["x", 1]]


def test_keys_come_back_as_text() -> None:
    assert json_value({1: "one"}) == {"1": "one"}

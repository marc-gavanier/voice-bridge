from typing import Final

from voice_bridge.features.control.abilities.describe_tools.domain.dbus_commands import (
    Argument,
    DbusObject,
    Interface,
    Method,
    Property,
    dbus_commands,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, NO_INPUT, Command, Hints
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty

VLC: Final = "org.mpris.MediaPlayer2.vlc"
PATH: Final = "/org/mpris/MediaPlayer2"
PLAYER: Final = "org.mpris.MediaPlayer2.Player"
POSITION = Argument(name="Offset", signature="x")
POSITION_SCHEMA: Final = {"type": "integer", "minimum": -(2**63), "maximum": 2**63 - 1}
STRING_INPUT: Final = {
    "type": "object",
    "properties": {"value": {"type": "string"}},
    "required": ["value"],
    "additionalProperties": False,
}


def player(*, methods: tuple[Method, ...] = (), properties: tuple[Property, ...] = ()) -> tuple[DbusObject, ...]:
    return (DbusObject(path=PATH, interfaces=(Interface(name=PLAYER, methods=methods, properties=properties),)),)


def only(objects: tuple[DbusObject, ...]) -> Command:
    (command,) = dbus_commands(VLC, objects)
    return command


def test_a_method_without_arguments_takes_no_input() -> None:
    assert only(player(methods=(Method(name="PlayPause", returns=(), description="", arguments=()),))) == Command(
        name="org.mpris.MediaPlayer2.Player.PlayPause",
        title="PlayPause",
        input_schema={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        action=DbusMethod(destination=VLC, path=PATH, interface=PLAYER, member="PlayPause", signature="", returns=""),
        description="",
        hints=NO_HINTS,
    )


def test_a_method_takes_its_arguments_by_name_all_required() -> None:
    assert only(
        player(methods=(Method(name="Seek", arguments=(POSITION,), returns=(), description=""),))
    ).input_schema == {
        "type": "object",
        "properties": {"Offset": POSITION_SCHEMA},
        "required": ["Offset"],
        "additionalProperties": False,
    }


def test_an_unnamed_argument_is_named_after_its_position() -> None:
    arguments = (Argument(name=None, signature="o"), Argument(name=None, signature="x"))
    assert only(
        player(methods=(Method(name="SetPosition", arguments=arguments, returns=(), description=""),))
    ).input_schema == {
        "type": "object",
        "properties": {"arg0": {"type": "string"}, "arg1": POSITION_SCHEMA},
        "required": ["arg0", "arg1"],
        "additionalProperties": False,
    }


def test_a_method_calls_its_member_with_the_signature_of_its_arguments() -> None:
    arguments = (Argument(name="TrackId", signature="o"), POSITION)
    assert only(
        player(methods=(Method(name="SetPosition", arguments=arguments, returns=(), description=""),))
    ).action == DbusMethod(
        destination=VLC, path=PATH, interface=PLAYER, member="SetPosition", signature="ox", returns=""
    )


def test_a_method_with_an_argument_json_cannot_carry_is_left_out() -> None:
    arguments = (Argument(name="fd", signature="h"),)
    assert (
        dbus_commands(VLC, player(methods=(Method(name="Pass", arguments=arguments, returns=(), description=""),)))
        == ()
    )


def test_a_method_with_a_malformed_signature_is_left_out() -> None:
    arguments = (Argument(name="pair", signature="ss"),)
    assert (
        dbus_commands(VLC, player(methods=(Method(name="Pass", arguments=arguments, returns=(), description=""),)))
        == ()
    )


def test_a_readable_property_is_read_without_changing_anything() -> None:
    assert only(
        player(properties=(Property(name="PlaybackStatus", signature="s", access="read", description=""),))
    ) == Command(
        name="org.mpris.MediaPlayer2.Player.PlaybackStatus.Get",
        title="PlaybackStatus",
        hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=None),
        input_schema=NO_INPUT,
        action=DbusProperty(
            destination=VLC,
            path=PATH,
            interface=PLAYER,
            property="PlaybackStatus",
            signature="s",
            operation="get",
        ),
        description="",
    )


def test_a_writable_property_is_set_from_a_value() -> None:
    assert only(
        player(properties=(Property(name="LoopStatus", signature="s", access="write", description=""),))
    ) == Command(
        name="org.mpris.MediaPlayer2.Player.LoopStatus.Set",
        title="LoopStatus",
        input_schema=STRING_INPUT,
        action=DbusProperty(
            destination=VLC,
            path=PATH,
            interface=PLAYER,
            property="LoopStatus",
            signature="s",
            operation="set",
        ),
        description="",
        hints=NO_HINTS,
    )


def test_a_property_read_and_written_is_both_read_and_set() -> None:
    commands = dbus_commands(
        VLC, player(properties=(Property(name="Volume", signature="d", access="readwrite", description=""),))
    )
    assert tuple(command.name for command in commands) == (
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "org.mpris.MediaPlayer2.Player.Volume.Set",
    )


def test_a_property_json_cannot_carry_is_left_out() -> None:
    assert (
        dbus_commands(VLC, player(properties=(Property(name="Fd", signature="h", access="readwrite", description=""),)))
        == ()
    )


def test_the_standard_interfaces_of_d_bus_are_left_out() -> None:
    introspectable = Interface(
        name="org.freedesktop.DBus.Introspectable",
        methods=(Method(name="Introspect", returns=(), description="", arguments=()),),
        properties=(),
    )
    assert dbus_commands(VLC, (DbusObject(path=PATH, interfaces=(introspectable,)),)) == ()


def test_an_interface_merely_starting_like_the_standard_ones_is_kept() -> None:
    own = Interface(
        name="org.freedesktop.DBusExtra",
        methods=(Method(name="Do", returns=(), description="", arguments=()),),
        properties=(),
    )
    assert only((DbusObject(path=PATH, interfaces=(own,)),)).name == "org.freedesktop.DBusExtra.Do"


def test_methods_come_before_properties_and_objects_keep_their_order() -> None:
    first = player(
        methods=(Method(name="Play", returns=(), description="", arguments=()),),
        properties=(Property(name="Rate", signature="d", access="read", description=""),),
    )
    second = (
        DbusObject(
            path="/other",
            interfaces=(
                Interface(
                    name="org.example.Other",
                    methods=(Method(name="Go", returns=(), description="", arguments=()),),
                    properties=(),
                ),
            ),
        ),
    )
    assert tuple(command.title for command in dbus_commands(VLC, (*first, *second))) == ("Play", "Rate", "Go")


def test_a_method_returns_what_its_output_arguments_say() -> None:
    method = Method(name="GetTracks", returns=("ao", "s"), description="", arguments=())
    assert only(player(methods=(method,))).action == DbusMethod(
        destination=VLC, path=PATH, interface=PLAYER, member="GetTracks", signature="", returns="aos"
    )


def test_a_method_returning_a_file_descriptor_is_left_out() -> None:
    method = Method(name="GetArtworkFd", returns=("s", "h"), description="", arguments=())
    assert dbus_commands(VLC, player(methods=(method,))) == ()


def test_a_method_keeps_its_description() -> None:
    method = Method(name="Next", description="Skips to the next track in the tracklist.", returns=(), arguments=())
    assert only(player(methods=(method,))).description == "Skips to the next track in the tracklist."


def test_a_property_keeps_its_description_when_read() -> None:
    prop = Property(name="Volume", signature="d", access="read", description="The volume level.")
    assert only(player(properties=(prop,))).description == "The volume level."


def test_a_property_keeps_its_description_when_set() -> None:
    prop = Property(name="Volume", signature="d", access="write", description="The volume level.")
    assert only(player(properties=(prop,))).description == "The volume level."

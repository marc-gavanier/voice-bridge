from typing import Final

import pytest

from voice_bridge.features.control.abilities.serve_tools.domain.calls import (
    Launch,
    MethodCall,
    PropertyRead,
    PropertyWrite,
    Refused,
    Start,
    call_of,
    environment_for,
    served,
    target_refusal,
)
from voice_bridge.features.control.domain.action import (
    Argv,
    DbusMethod,
    DbusProperty,
    DesktopLaunch,
    McpTool,
    ProgramLaunch,
    Targets,
)

PLAYER: Final = {
    "destination": "org.mpris.MediaPlayer2.vlc",
    "path": "/org/mpris/MediaPlayer2",
    "interface": "org.mpris.MediaPlayer2.Player",
}
SET_POSITION: Final = DbusMethod(**PLAYER, member="SetPosition", signature="ox", returns="")
SET_POSITION_SCHEMA: Final = {"type": "object", "required": ["TrackId", "Position"]}
VOLUME_GET: Final = DbusProperty(**PLAYER, property="Volume", signature="d", operation="get")
VOLUME_SET: Final = DbusProperty(**PLAYER, property="Volume", signature="d", operation="set")
ENTRY: Final = "/usr/share/applications/vlc.desktop"
PLAYER_LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


def launch(targets: Targets | None) -> DesktopLaunch:
    return DesktopLaunch(entry=ENTRY, targets=targets)


@pytest.mark.parametrize("action", [SET_POSITION, VOLUME_GET, DesktopLaunch(entry=ENTRY, targets=None), PLAYER_LAUNCH])
def test_d_bus_calls_and_launches_are_served(action: DbusMethod | DbusProperty | DesktopLaunch | ProgramLaunch) -> None:
    assert served(action)


@pytest.mark.parametrize("action", [Argv(argv=("gh", "pr")), McpTool(name="lap")])
def test_programs_and_mcp_tools_are_not_served(action: Argv | McpTool) -> None:
    assert not served(action)


def test_a_method_is_called_with_its_arguments_in_their_order() -> None:
    call = call_of(SET_POSITION, SET_POSITION_SCHEMA, {"Position": 5, "TrackId": "/org/mpris/track/1"})
    assert call == MethodCall(action=SET_POSITION, values=("/org/mpris/track/1", 5))


def test_a_method_missing_an_argument_is_refused() -> None:
    assert call_of(SET_POSITION, SET_POSITION_SCHEMA, {"Position": 5}) == Refused(reason="missing: TrackId")


def test_every_missing_argument_is_said() -> None:
    assert call_of(SET_POSITION, SET_POSITION_SCHEMA, {}) == Refused(reason="missing: TrackId, Position")


def test_a_property_set_with_something_else_is_refused() -> None:
    assert call_of(VOLUME_SET, {}, {"value": 0.5, "rate": 1}) == Refused(reason="not taken: rate")


def test_a_method_given_an_argument_it_does_not_take_is_refused() -> None:
    arguments = {"Position": 5, "TrackId": "/t", "Rate": 2, "Mode": 1}
    assert call_of(SET_POSITION, SET_POSITION_SCHEMA, arguments) == Refused(reason="not taken: Mode, Rate")


@pytest.mark.parametrize("schema", [{}, {"required": "TrackId"}])
def test_a_method_whose_schema_lists_no_argument_takes_none(schema: dict[str, object]) -> None:
    assert call_of(SET_POSITION, schema, {}) == MethodCall(action=SET_POSITION, values=())


def test_a_listed_argument_that_is_not_a_name_is_ignored() -> None:
    assert call_of(SET_POSITION, {"required": [1, "Position"]}, {"Position": 5}) == MethodCall(
        action=SET_POSITION, values=(5,)
    )


def test_a_property_is_read_with_nothing() -> None:
    assert call_of(VOLUME_GET, {}, {}) == PropertyRead(action=VOLUME_GET)


def test_a_property_read_with_something_is_refused() -> None:
    assert call_of(VOLUME_GET, {}, {"value": 1}) == Refused(reason="not taken: value")


def test_a_property_is_set_to_its_value() -> None:
    assert call_of(VOLUME_SET, {}, {"value": 0.5}) == PropertyWrite(action=VOLUME_SET, value=0.5)


def test_a_property_set_without_a_value_is_refused() -> None:
    assert call_of(VOLUME_SET, {}, {}) == Refused(reason="missing: value")


def test_a_program_is_not_run_by_the_bridge() -> None:
    assert call_of(Argv(argv=("gh",)), {}, {}) == Refused(reason="this command is not run by the bridge")


def test_an_application_is_launched_with_its_targets() -> None:
    action = launch("uris")
    assert call_of(action, {}, {"targets": ["/home/me/a.ogg", "https://example.org/b.ogg"]}) == Launch(
        action=action, targets=("/home/me/a.ogg", "https://example.org/b.ogg")
    )


def test_an_application_is_launched_with_nothing_when_no_target_is_given() -> None:
    action = launch("uris")
    assert call_of(action, {}, {}) == Launch(action=action, targets=())


def test_an_application_taking_nothing_is_refused_a_target() -> None:
    assert call_of(launch(None), {}, {"targets": ["/home/me/a.ogg"]}) == Refused(
        reason="this application is launched without files or addresses"
    )


@pytest.mark.parametrize("targets", ["file", "uri"])
def test_an_application_taking_one_target_is_refused_two(targets: Targets) -> None:
    assert call_of(launch(targets), {}, {"targets": ["/a.ogg", "/b.ogg"]}) == Refused(
        reason="this application takes one file or address at most"
    )


def test_an_application_taking_one_target_takes_one() -> None:
    action = launch("file")
    assert call_of(action, {}, {"targets": ["/a.ogg"]}) == Launch(action=action, targets=("/a.ogg",))


def test_targets_that_are_not_a_list_are_refused() -> None:
    assert call_of(launch("uris"), {}, {"targets": "/a.ogg"}) == Refused(
        reason="targets is a list of paths or addresses"
    )


def test_a_launch_given_something_else_is_refused() -> None:
    assert call_of(launch("uris"), {}, {"options": ["--sout"]}) == Refused(reason="not taken: options")


def test_every_target_refused_is_said() -> None:
    assert call_of(launch("uris"), {}, {"targets": ["--sout=file", "song.ogg", "/ok.ogg"]}) == Refused(
        reason=(
            "'--sout=file' is neither an absolute path nor an absolute URI with its scheme; "
            "'song.ogg' is neither an absolute path nor an absolute URI with its scheme"
        )
    )


def test_a_declared_launch_starts_its_program_with_its_targets() -> None:
    assert call_of(PLAYER_LAUNCH, {}, {"targets": ["/home/me/a.ogg", "https://example.org/b.ogg"]}) == Start(
        action=PLAYER_LAUNCH, targets=("/home/me/a.ogg", "https://example.org/b.ogg")
    )


def test_a_declared_launch_starts_its_program_alone_when_no_target_is_given() -> None:
    assert call_of(PLAYER_LAUNCH, {}, {}) == Start(action=PLAYER_LAUNCH, targets=())


def test_a_declared_launch_refuses_what_is_not_a_target() -> None:
    assert call_of(PLAYER_LAUNCH, {}, {"targets": ["--sout=file", "/ok.ogg"]}) == Refused(
        reason="'--sout=file' is neither an absolute path nor an absolute URI with its scheme"
    )


def test_a_declared_launch_refuses_targets_that_are_not_a_list() -> None:
    assert call_of(PLAYER_LAUNCH, {}, {"targets": "/a.ogg"}) == Refused(
        reason="targets is a list of paths or addresses"
    )


def test_a_declared_launch_given_something_else_is_refused() -> None:
    assert call_of(PLAYER_LAUNCH, {}, {"options": ["--sout"]}) == Refused(reason="not taken: options")


@pytest.mark.parametrize("target", ["/home/me/song.ogg", "file:///home/me/song.ogg", "https://example.org/s.ogg"])
def test_an_absolute_path_or_uri_is_a_target(target: str) -> None:
    assert target_refusal(target) is None


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("-v", "'-v' is neither an absolute path nor an absolute URI with its scheme"),
        ("--", "'--' is neither an absolute path nor an absolute URI with its scheme"),
        ("song.ogg", "'song.ogg' is neither an absolute path nor an absolute URI with its scheme"),
        ("file:", "'file:' is neither an absolute path nor an absolute URI with its scheme"),
        ("1http://x", "'1http://x' is neither an absolute path nor an absolute URI with its scheme"),
        ("", "'' is neither an absolute path nor an absolute URI with its scheme"),
        ("/a\0b", "'/a\\x00b' holds a NUL character"),
        (3, "3 is not a path or an address"),
    ],
)
def test_anything_else_is_refused_as_a_target(target: object, reason: str) -> None:
    assert target_refusal(target) == reason


def test_a_launch_is_told_the_output_its_sound_goes_to() -> None:
    assert environment_for("voice-bridge") == {"PULSE_SINK": "voice-bridge"}


def test_a_launch_is_told_no_output_when_the_bridge_takes_no_sound() -> None:
    assert environment_for(None) == {}

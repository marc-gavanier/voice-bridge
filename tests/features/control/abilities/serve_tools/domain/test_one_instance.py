from dataclasses import replace
from typing import Final

from voice_bridge.features.control.abilities.serve_tools.domain.one_instance import (
    ALREADY_RUNNING,
    LAUNCHING,
    Opening,
    Presence,
    Unopened,
    next_step,
    presence_of,
)
from voice_bridge.features.control.domain.action import Action, Argv, DbusMethod, ProgramLaunch
from voice_bridge.features.control.domain.calls import MethodCall

NAME: Final = "org.mpris.MediaPlayer2.vlc"
FIP: Final = "https://radio.example/fip"
SONG: Final = "file:///home/me/song.ogg"
OPEN_URI: Final = DbusMethod(
    destination=NAME,
    path="/org/mpris/MediaPlayer2",
    interface="org.mpris.MediaPlayer2.Player",
    member="OpenUri",
    signature="s",
    returns="",
)
OPEN: Final = DbusMethod(
    destination=NAME,
    path="/org/mpris/MediaPlayer2/vlc",
    interface="org.freedesktop.Application",
    member="Open",
    signature="asa{sv}",
    returns="",
)
LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


def running(*actions: Action, uris: tuple[str, ...] = (FIP,)) -> object:
    return next_step(NAME, owned=True, actions=actions, uris=uris)


def test_a_free_name_launches_whatever_the_sheet_offers() -> None:
    assert next_step(NAME, owned=False, actions=(OPEN_URI, OPEN), uris=(FIP,)) == LAUNCHING


def test_a_free_name_launches_without_targets() -> None:
    assert next_step(NAME, owned=False, actions=(), uris=()) == LAUNCHING


def test_a_running_tool_without_targets_already_runs_even_with_an_opening_command() -> None:
    assert running(OPEN_URI, uris=()) == ALREADY_RUNNING


def test_one_target_is_opened_by_open_uri() -> None:
    assert running(LAUNCH, OPEN_URI) == Opening(call=MethodCall(action=OPEN_URI, values=(FIP,)))


def test_targets_are_opened_by_the_application_interface_with_no_platform_data() -> None:
    assert running(OPEN, uris=(FIP, SONG)) == Opening(call=MethodCall(action=OPEN, values=([FIP, SONG], {})))


def test_one_target_is_opened_by_the_application_interface_without_open_uri() -> None:
    assert running(OPEN) == Opening(call=MethodCall(action=OPEN, values=([FIP], {})))


def test_unopened_targets_are_kept() -> None:
    assert running(Argv(argv=("vlc",)), uris=(FIP, SONG)) == Unopened(uris=(FIP, SONG))


def test_an_open_uri_of_another_name_is_not_used() -> None:
    assert running(replace(OPEN_URI, destination="org.mpris.MediaPlayer2.mpv")) == Unopened(uris=(FIP,))


def test_an_open_uri_of_another_interface_is_not_used() -> None:
    assert running(replace(OPEN_URI, interface="org.example.Player")) == Unopened(uris=(FIP,))


def test_a_method_of_another_name_is_not_used() -> None:
    assert running(replace(OPEN_URI, member="Open")) == Unopened(uris=(FIP,))


def test_an_open_uri_with_another_signature_is_not_used() -> None:
    assert running(replace(OPEN_URI, signature="as")) == Unopened(uris=(FIP,))


def test_an_open_uri_that_returns_a_value_is_not_used() -> None:
    assert running(replace(OPEN_URI, returns="b")) == Unopened(uris=(FIP,))


def test_the_first_accepted_opening_command_is_used() -> None:
    other = replace(OPEN_URI, path="/other")
    assert running(OPEN_URI, other) == Opening(call=MethodCall(action=OPEN_URI, values=(FIP,)))


def test_a_stray_instance_of_the_name_is_reported() -> None:
    names = (":1.4", NAME, f"{NAME}.instance2047177", "org.freedesktop.Notifications")
    assert presence_of(NAME, names, owned=True) == Presence(owned=True, strays=(f"{NAME}.instance2047177",))


def test_stray_instances_are_sorted() -> None:
    names = (f"{NAME}.instance9", f"{NAME}.instance10")
    assert presence_of(NAME, names, owned=False).strays == (f"{NAME}.instance10", f"{NAME}.instance9")


def test_a_longer_name_is_not_a_stray_instance() -> None:
    assert presence_of(NAME, (f"{NAME}2", f"{NAME}.other"), owned=False) == Presence(owned=False, strays=())

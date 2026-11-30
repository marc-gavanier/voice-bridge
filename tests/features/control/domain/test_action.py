from typing import Final

import pytest

from voice_bridge.features.control.domain.action import (
    Argv,
    DbusMethod,
    DbusProperty,
    DesktopLaunch,
    ProgramLaunch,
    action_of,
    document_of,
)

SEEK: Final = DbusMethod(
    destination="org.mpris.MediaPlayer2.vlc",
    path="/org/mpris/MediaPlayer2",
    interface="org.mpris.MediaPlayer2.Player",
    member="Seek",
    signature="x",
    returns="",
)
VOLUME: Final = DbusProperty(
    destination="org.mpris.MediaPlayer2.vlc",
    path="/org/mpris/MediaPlayer2",
    interface="org.mpris.MediaPlayer2.Player",
    property="Volume",
    signature="d",
    operation="set",
)


def test_an_action_is_written_with_its_kind_and_its_fields() -> None:
    assert document_of(DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")) == {
        "kind": "desktop-launch",
        "entry": "/usr/share/applications/vlc.desktop",
        "targets": "uris",
    }


def test_an_argument_list_is_read_back_as_a_tuple() -> None:
    assert action_of({"kind": "argv", "argv": ["/usr/bin/gh", "pr"]}) == Argv(argv=("/usr/bin/gh", "pr"))


def test_a_method_is_read_back_with_what_it_returns() -> None:
    assert action_of({**document_of(SEEK), "returns": "s"}) == DbusMethod(
        destination=SEEK.destination,
        path=SEEK.path,
        interface=SEEK.interface,
        member="Seek",
        signature="x",
        returns="s",
    )


def test_a_declared_launch_is_written_with_its_arguments() -> None:
    assert document_of(ProgramLaunch(argv=("cvlc", "--control", "dbus"))) == {
        "kind": "program-launch",
        "argv": ("cvlc", "--control", "dbus"),
    }


def test_a_declared_launch_is_read_back_as_a_tuple() -> None:
    assert action_of({"kind": "program-launch", "argv": ["cvlc", "--control", "dbus"]}) == ProgramLaunch(
        argv=("cvlc", "--control", "dbus")
    )


def test_a_launch_taking_nothing_is_read_back() -> None:
    assert action_of({"kind": "desktop-launch", "entry": "/vlc.desktop", "targets": None}) == DesktopLaunch(
        entry="/vlc.desktop", targets=None
    )


@pytest.mark.parametrize(
    "document",
    [
        None,
        [],
        {},
        {"kind": 1},
        {"kind": ["argv"]},
        {"kind": "shell", "command": "rm"},
        {"kind": "argv", "argv": "gh pr"},
        {"kind": "argv", "argv": ["gh", 1]},
        {"kind": "mcp-tool", "name": None},
        {**document_of(SEEK), "returns": None},
        {**document_of(SEEK), "member": 2},
        {**document_of(VOLUME), "operation": "delete"},
        {**document_of(VOLUME), "signature": None},
        {"kind": "desktop-launch", "entry": "/vlc.desktop", "targets": "devices"},
        {"kind": "desktop-launch", "targets": "uris"},
        {"kind": "program-launch", "argv": "cvlc --control dbus"},
        {"kind": "program-launch", "argv": ["cvlc", None]},
        {"kind": "program-launch", "argv": []},
        {"kind": "program-launch"},
    ],
)
def test_a_document_that_is_no_action_of_the_family_is_none(document: object) -> None:
    assert action_of(document) is None

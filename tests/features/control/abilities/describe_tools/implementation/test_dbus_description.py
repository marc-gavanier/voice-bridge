from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    NO_HINTS,
    NO_INPUT,
    Attempt,
    Command,
    failed,
    listed,
)
from voice_bridge.features.control.abilities.describe_tools.implementation.dbus_description import DbusDescription
from voice_bridge.features.control.domain.action import DbusMethod, DesktopLaunch, ProgramLaunch
from voice_bridge.features.control.domain.documents import DesktopFile, Unreadable
from voice_bridge.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio

VLC: Final = "org.mpris.MediaPlayer2.vlc"
PATH: Final = "/org/mpris/MediaPlayer2"
ROOT_SPEC: Final = "https://gitlab.example.org/spec/org.mpris.MediaPlayer2.xml"
PLAYER_SPEC: Final = "/home/me/spec/org.mpris.MediaPlayer2.Player.xml"
ENTRY: Final = "/usr/share/applications/vlc.desktop"
TP: Final = 'xmlns:tp="http://telepathy.freedesktop.org/wiki/DbusSpec#extensions-v0"'
ROOT: Final = f"""<?xml version="1.0" ?>
<node name="/Media_Player" {TP}>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise" tp:name-for-bindings="Raise">
      <tp:docstring xmlns="http://www.w3.org/1999/xhtml">
        <p>Brings the media player's user interface
          to the front.</p>
      </tp:docstring>
    </method>
    <property name="Identity" type="s" access="read">
      <tp:docstring xmlns="http://www.w3.org/1999/xhtml"><p>A <strong>friendly</strong> name.</p></tp:docstring>
    </property>
  </interface>
</node>
""".encode()
PLAYER: Final = f"""<node name="/Player_Interface" {TP}>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="Seek"><arg direction="in" type="x" name="Offset"/></method>
    <signal name="Moved"><arg name="Position" type="x"/></signal>
  </interface>
</node>
""".encode()
VLC_ENTRY: Final = b"""[Desktop Entry]
Type=Application
Name=VLC media player
Comment=Read your streams
Exec=/usr/bin/vlc --started-from-file %U
"""
LIVE: Final = listed(
    "dbus",
    (
        Command(
            name="Live.Play",
            title="Play",
            action=DbusMethod(destination=VLC, path=PATH, interface="Live", member="Play", signature="", returns=""),
            description="",
            input_schema=NO_INPUT,
            hints=NO_HINTS,
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class Shelf:
    descriptions: Mapping[str, bytes | Unreadable] = field(default_factory=dict[str, bytes | Unreadable])
    entries: dict[str, DesktopFile] = field(default_factory=dict[str, DesktopFile])

    async def description(self, link: str, /) -> bytes | Unreadable:
        return self.descriptions[link]

    def desktop_file(self, desktop: str, /) -> DesktopFile | None:
        return self.entries.get(desktop)


@dataclass(frozen=True, slots=True)
class Live:
    attempt: Attempt

    async def commands(self, _tool: Tool, /) -> Attempt:
        return self.attempt


SPECS: Final = {ROOT_SPEC: ROOT, PLAYER_SPEC: PLAYER}


def described(*links: str, desktop: str | None = None) -> Tool:
    return Tool(
        alias="VLC",
        dbus=VLC,
        dbus_path=PATH,
        dbus_description=links,
        desktop=desktop,
        command=None,
        mcp=None,
        launch=(),
    )


def source(shelf: Shelf, live: Attempt = LIVE) -> DbusDescription:
    return DbusDescription(documents=shelf, live=Live(live))


def entry(content: bytes = VLC_ENTRY) -> dict[str, DesktopFile]:
    return {"vlc": DesktopFile(path=ENTRY, content=content)}


def names(attempt: Attempt) -> tuple[str, ...]:
    return tuple(command.name for command in attempt.commands)


async def test_the_commands_come_from_every_linked_description() -> None:
    attempt = await source(Shelf(SPECS)).commands(described(ROOT_SPEC, PLAYER_SPEC))
    assert names(attempt) == (
        "org.mpris.MediaPlayer2.Raise",
        "org.mpris.MediaPlayer2.Identity.Get",
        "org.mpris.MediaPlayer2.Player.Seek",
    )


async def test_the_source_says_the_sheet_comes_from_descriptions() -> None:
    attempt = await source(Shelf(SPECS)).commands(described(ROOT_SPEC))
    assert (attempt.source, attempt.outcome) == ("dbus-description", "2 commands")


async def test_a_described_member_is_called_on_the_declared_object() -> None:
    attempt = await source(Shelf(SPECS)).commands(described(PLAYER_SPEC))
    assert attempt.commands[0].action == DbusMethod(
        destination=VLC, path=PATH, interface="org.mpris.MediaPlayer2.Player", member="Seek", signature="x", returns=""
    )


async def test_a_member_is_described_by_its_docstring_as_plain_text() -> None:
    attempt = await source(Shelf(SPECS)).commands(described(ROOT_SPEC))
    assert tuple(command.description for command in attempt.commands) == (
        "Brings the media player's user interface to the front.",
        "A friendly name.",
    )


async def test_an_undocumented_member_has_no_description() -> None:
    attempt = await source(Shelf(SPECS)).commands(described(PLAYER_SPEC))
    assert attempt.commands[0].description == ""


async def test_a_description_that_cannot_be_read_gives_no_sheet() -> None:
    shelf = Shelf({ROOT_SPEC: Unreadable(reason=f"{ROOT_SPEC}: connection refused")})
    assert await source(shelf).commands(described(ROOT_SPEC)) == failed(
        "dbus-description", f"unreadable: {ROOT_SPEC}: connection refused"
    )


@pytest.mark.parametrize("content", [b"<node><broken", b"\xff\xfe", b"<node><interface/></node>"])
async def test_a_file_that_is_no_d_bus_description_gives_no_sheet(content: bytes) -> None:
    attempt = await source(Shelf({ROOT_SPEC: content})).commands(described(ROOT_SPEC))
    assert attempt.outcome.startswith(f"not a D-Bus description: {ROOT_SPEC}: ")


async def test_a_tool_without_a_description_is_introspected_live() -> None:
    assert (
        await source(Shelf()).commands(
            Tool(
                alias="VLC",
                dbus=VLC,
                command=None,
                mcp=None,
                dbus_path=None,
                dbus_description=(),
                desktop=None,
                launch=(),
            )
        )
        == LIVE
    )


async def test_a_tool_without_a_d_bus_name_is_not_asked() -> None:
    assert await source(Shelf()).commands(
        Tool(
            alias="gh", command="gh", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
        )
    ) == failed("dbus", "no D-Bus name declared")


async def test_the_desktop_entry_adds_the_launch_of_the_application() -> None:
    attempt = await source(Shelf(SPECS, entry())).commands(described(PLAYER_SPEC, desktop="vlc"))
    assert attempt.commands[-1].action == DesktopLaunch(entry=ENTRY, targets="uris")


async def test_the_launch_counts_among_the_commands() -> None:
    attempt = await source(Shelf(SPECS, entry())).commands(described(PLAYER_SPEC, desktop="vlc"))
    assert (attempt.source, attempt.outcome) == ("dbus-description", "2 commands")


async def test_a_live_application_gets_its_launch_too() -> None:
    attempt = await source(Shelf(entries=entry())).commands(
        Tool(
            alias="VLC", dbus=VLC, desktop="vlc", command=None, mcp=None, dbus_path=None, dbus_description=(), launch=()
        )
    )
    assert names(attempt) == ("Live.Play", "launch")


async def test_an_application_with_no_command_gets_no_launch() -> None:
    attempt = await source(Shelf(entries=entry()), failed("dbus", "not running")).commands(
        Tool(
            alias="VLC", dbus=VLC, desktop="vlc", command=None, mcp=None, dbus_path=None, dbus_description=(), launch=()
        )
    )
    assert attempt == failed("dbus", "not running")


async def test_a_missing_desktop_entry_is_said_and_leaves_the_rest() -> None:
    attempt = await source(Shelf(SPECS)).commands(described(PLAYER_SPEC, desktop="vlc"))
    assert (names(attempt), attempt.outcome) == (
        ("org.mpris.MediaPlayer2.Player.Seek",),
        "1 command, desktop entry vlc not found",
    )


async def test_a_desktop_entry_that_launches_nothing_is_said() -> None:
    attempt = await source(Shelf(SPECS, entry(b"[Desktop Entry]\nType=Link\n"))).commands(
        described(PLAYER_SPEC, desktop="vlc")
    )
    assert attempt.outcome == "1 command, desktop entry vlc launches no application"


def entry_trying(program: str) -> bytes:
    return VLC_ENTRY + f"TryExec={program}\n".encode()


@pytest.mark.parametrize("program", ["/nowhere/voice-bridge-no-such-vlc", "voice-bridge-no-such-vlc"])
async def test_a_desktop_entry_whose_program_is_not_installed_is_said(program: str) -> None:
    attempt = await source(Shelf(SPECS, entry(entry_trying(program)))).commands(described(PLAYER_SPEC, desktop="vlc"))
    assert attempt.outcome == "1 command, desktop entry vlc names a program that is not installed"


@pytest.mark.parametrize("program", [str(Path("/bin/sh").resolve()), "sh"])
async def test_a_desktop_entry_whose_program_is_installed_is_launched(program: str) -> None:
    attempt = await source(Shelf(SPECS, entry(entry_trying(program)))).commands(described(PLAYER_SPEC, desktop="vlc"))
    assert names(attempt)[-1] == "launch"


def launched(argv: tuple[str, ...]) -> Tool:
    return Tool(
        alias="VLC",
        dbus=VLC,
        dbus_path=PATH,
        dbus_description=(PLAYER_SPEC,),
        desktop=None,
        command=None,
        mcp=None,
        launch=argv,
    )


async def test_a_declared_launch_command_adds_the_launch_of_its_program() -> None:
    attempt = await source(Shelf(SPECS)).commands(launched(("sh", "-c", "true")))
    assert attempt.commands[-1].action == ProgramLaunch(argv=("sh", "-c", "true"))


async def test_a_declared_launch_command_counts_among_the_commands() -> None:
    attempt = await source(Shelf(SPECS)).commands(launched(("sh",)))
    assert (names(attempt), attempt.outcome) == (("org.mpris.MediaPlayer2.Player.Seek", "launch"), "2 commands")


async def test_a_declared_launch_command_whose_program_is_not_installed_is_said() -> None:
    attempt = await source(Shelf(SPECS)).commands(launched(("voice-bridge-no-such-player", "--play")))
    assert (names(attempt), attempt.outcome) == (
        ("org.mpris.MediaPlayer2.Player.Seek",),
        "1 command, the launch command names a program that is not installed: voice-bridge-no-such-player",
    )


async def test_an_application_with_no_command_gets_no_declared_launch() -> None:
    attempt = await source(Shelf(), failed("dbus", "not running")).commands(
        Tool(
            alias="VLC",
            dbus=VLC,
            desktop=None,
            command=None,
            mcp=None,
            dbus_path=None,
            dbus_description=(),
            launch=("sh",),
        )
    )
    assert attempt == failed("dbus", "not running")

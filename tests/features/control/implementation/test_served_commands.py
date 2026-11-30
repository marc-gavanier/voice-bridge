from collections.abc import Mapping
from typing import Final

import pytest
from mcp import types

from voice_bridge.features.control.domain.action import (
    Action,
    Argv,
    DbusMethod,
    DbusProperty,
    DesktopLaunch,
    document_of,
)
from voice_bridge.features.control.implementation.served_commands import ServedCommand, served_commands

PLAYER: Final = {
    "destination": "org.mpris.MediaPlayer2.vlc",
    "path": "/org/mpris/MediaPlayer2",
    "interface": "org.mpris.MediaPlayer2.Player",
}


def tool(name: str, action: Action | None) -> types.Tool:
    meta = {} if action is None else {"voice-bridge/action": document_of(action)}
    return types.Tool.model_validate({"name": name, "inputSchema": {"type": "object", "properties": {}}, "_meta": meta})


SHEET: Final = types.ListToolsResult(
    tools=[
        tool("org.mpris.MediaPlayer2.Player.Seek", DbusMethod(**PLAYER, member="Seek", signature="x", returns="")),
        tool(
            "org.mpris.MediaPlayer2.Player.Volume.Get",
            DbusProperty(**PLAYER, property="Volume", signature="d", operation="get"),
        ),
        tool("launch", DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")),
        tool("pr.create", Argv(argv=("gh", "pr", "create"))),
        tool("unknown", None),
    ]
).model_dump_json(by_alias=True, exclude_none=True)


def everything(_name: str, _schema: Mapping[str, object]) -> bool:
    return True


def nothing_but_seek(name: str, _schema: Mapping[str, object]) -> bool:
    return name.endswith(".Seek")


def names(commands: tuple[ServedCommand, ...]) -> list[str]:
    return [command.tool.name for command in commands]


def test_only_the_d_bus_calls_and_launches_of_a_sheet_are_served() -> None:
    assert names(served_commands(SHEET, everything)) == [
        "org.mpris.MediaPlayer2.Player.Seek",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "launch",
    ]


def test_only_the_accepted_commands_are_served() -> None:
    assert names(served_commands(SHEET, nothing_but_seek)) == ["org.mpris.MediaPlayer2.Player.Seek"]


@pytest.mark.parametrize("document", [None, "", "{}", "not json"])
def test_no_sheet_or_an_unreadable_one_serves_nothing(document: str | None) -> None:
    assert served_commands(document, everything) == ()

import json
from pathlib import Path
from typing import cast

import mcp_types

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    NO_HINTS,
    NO_INPUT,
    Command,
    Hints,
    Sheet,
    failed,
    listed,
)
from voice_bridge.features.control.abilities.describe_tools.implementation.sheet_directory import (
    SheetDirectory,
    sheet_document,
)
from voice_bridge.features.control.domain.action import Argv, DbusMethod, DbusProperty, DesktopLaunch, McpTool

PAUSE = Command(
    name="org.mpris.MediaPlayer2.Player.Pause",
    title="Pause",
    action=DbusMethod(
        destination="org.mpris.MediaPlayer2.vlc",
        path="/org/mpris/MediaPlayer2",
        interface="org.mpris.MediaPlayer2.Player",
        member="Pause",
        signature="",
        returns="",
    ),
    description="",
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
VOLUME = Command(
    name="org.mpris.MediaPlayer2.Player.Volume.Get",
    title="Volume",
    hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=None),
    action=DbusProperty(
        destination="org.mpris.MediaPlayer2.vlc",
        path="/org/mpris/MediaPlayer2",
        interface="org.mpris.MediaPlayer2.Player",
        property="Volume",
        signature="d",
        operation="get",
    ),
    description="",
    input_schema=NO_INPUT,
)
CREATE = Command(
    name="pr.create",
    title="pr create",
    description="Create one",
    action=Argv(argv=("/usr/bin/gh", "pr")),
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
LAP = Command(
    name="lap",
    title="lap",
    hints=Hints(read_only=False, destructive=False, idempotent=True, open_world=False),
    action=McpTool(name="lap"),
    description="",
    input_schema=NO_INPUT,
)
LAUNCH = Command(
    name="launch",
    title="Launch VLC media player",
    action=DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris"),
    description="",
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
SHEET = Sheet(
    alias="VLC",
    source="dbus",
    tried=(failed("mcp", "no MCP server declared"), listed("dbus", (PAUSE, VOLUME))),
    commands=(PAUSE, VOLUME, CREATE, LAP, LAUNCH),
)


def read(sheet: Sheet) -> mcp_types.ListToolsResult:
    return mcp_types.ListToolsResult.model_validate_json(sheet_document(sheet))


def test_a_sheet_is_a_valid_mcp_tool_listing() -> None:
    assert [tool.name for tool in read(SHEET).tools] == [
        "org.mpris.MediaPlayer2.Player.Pause",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "pr.create",
        "lap",
        "launch",
    ]


def test_a_sheet_names_its_alias_its_source_and_every_source_tried() -> None:
    assert read(SHEET).meta == {
        "voice-bridge/alias": "VLC",
        "voice-bridge/source": "dbus",
        "voice-bridge/tried": [
            {"source": "mcp", "outcome": "no MCP server declared"},
            {"source": "dbus", "outcome": "2 commands"},
        ],
    }


def test_a_sheet_holds_only_the_listing_and_its_meta() -> None:
    assert set(cast("dict[str, object]", json.loads(sheet_document(SHEET)))) == {"_meta", "tools"}


def test_each_command_says_how_it_is_run() -> None:
    assert [(tool.meta or {})["voice-bridge/action"] for tool in read(SHEET).tools] == [
        {
            "kind": "dbus-method",
            "destination": "org.mpris.MediaPlayer2.vlc",
            "path": "/org/mpris/MediaPlayer2",
            "interface": "org.mpris.MediaPlayer2.Player",
            "member": "Pause",
            "signature": "",
            "returns": "",
        },
        {
            "kind": "dbus-property",
            "destination": "org.mpris.MediaPlayer2.vlc",
            "path": "/org/mpris/MediaPlayer2",
            "interface": "org.mpris.MediaPlayer2.Player",
            "property": "Volume",
            "signature": "d",
            "operation": "get",
        },
        {"kind": "argv", "argv": ["/usr/bin/gh", "pr"]},
        {"kind": "mcp-tool", "name": "lap"},
        {"kind": "desktop-launch", "entry": "/usr/share/applications/vlc.desktop", "targets": "uris"},
    ]


def test_a_command_keeps_its_title_description_and_input() -> None:
    tool = read(SHEET).tools[2]
    assert (tool.title, tool.description, tool.input_schema) == (
        "pr create",
        "Create one",
        {"type": "object", "properties": {}, "additionalProperties": False},
    )


def test_a_command_without_a_description_has_none() -> None:
    assert read(SHEET).tools[0].description is None


def test_a_command_without_hints_has_no_annotations() -> None:
    assert read(SHEET).tools[0].annotations is None


def test_every_hint_becomes_an_mcp_annotation() -> None:
    assert read(SHEET).tools[3].annotations == mcp_types.ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )


def test_a_sheet_is_put_in_its_directory_under_its_alias(tmp_path: Path) -> None:
    where = SheetDirectory(tmp_path / "sheets").put(SHEET)
    assert (where, Path(where).read_text(encoding="utf-8")) == (
        str(tmp_path / "sheets" / "VLC.json"),
        sheet_document(SHEET),
    )


def test_a_new_sheet_replaces_the_old_one_and_leaves_no_draft(tmp_path: Path) -> None:
    shelf = SheetDirectory(tmp_path)
    _ = shelf.put(SHEET)
    _ = shelf.put(Sheet(alias="VLC", source="dbus", tried=(), commands=(PAUSE,)))
    assert [path.name for path in tmp_path.iterdir()] == ["VLC.json"]


def test_a_removed_sheet_is_gone(tmp_path: Path) -> None:
    shelf = SheetDirectory(tmp_path)
    _ = shelf.put(SHEET)
    shelf.remove("VLC")
    assert list(tmp_path.iterdir()) == []


def test_removing_a_sheet_that_does_not_exist_changes_nothing(tmp_path: Path) -> None:
    SheetDirectory(tmp_path).remove("VLC")
    assert list(tmp_path.iterdir()) == []

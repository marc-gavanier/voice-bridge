import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

import mcp_types

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Command, Hints, Sheet
from voice_bridge.features.control.domain.action import Action, Argv, DbusMethod, DbusProperty, DesktopLaunch, McpTool

META: Final = "voice-bridge"
KINDS: Final = {
    Argv: "argv",
    McpTool: "mcp-tool",
    DbusMethod: "dbus-method",
    DbusProperty: "dbus-property",
    DesktopLaunch: "desktop-launch",
}


def _action(action: Action) -> dict[str, object]:
    return {"kind": KINDS[type(action)], **asdict(action)}


def _annotations(hints: Hints) -> mcp_types.ToolAnnotations | None:
    if hints == Hints():
        return None
    return mcp_types.ToolAnnotations(
        read_only_hint=hints.read_only,
        destructive_hint=hints.destructive,
        idempotent_hint=hints.idempotent,
        open_world_hint=hints.open_world,
    )


def _tool(command: Command) -> mcp_types.Tool:
    return mcp_types.Tool(
        name=command.name,
        title=command.title,
        description=command.description or None,
        input_schema=dict(command.input_schema),
        annotations=_annotations(command.hints),
        _meta={f"{META}/action": _action(command.action)},
    )


def sheet_document(sheet: Sheet) -> str:
    listing = mcp_types.ListToolsResult(
        tools=[_tool(command) for command in sheet.commands],
        _meta={
            f"{META}/alias": sheet.alias,
            f"{META}/source": sheet.source,
            f"{META}/tried": [{"source": each.source, "outcome": each.outcome} for each in sheet.tried],
        },
    )
    return listing.model_dump_json(by_alias=True, exclude_none=True, include={"tools", "meta"}, indent=2) + "\n"


@dataclass(frozen=True, slots=True)
class SheetDirectory:
    directory: Path

    def _path(self, alias: str) -> Path:
        return self.directory / f"{alias}.json"

    def put(self, sheet: Sheet, /) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self._path(sheet.alias)
        descriptor, draft = tempfile.mkstemp(dir=self.directory, prefix=".", suffix=".json")
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            _ = file.write(sheet_document(sheet))
        _ = Path(draft).replace(path)
        return str(path)

    def remove(self, alias: str, /) -> None:
        self._path(alias).unlink(missing_ok=True)

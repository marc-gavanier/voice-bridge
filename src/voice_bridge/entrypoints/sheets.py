import sys
from typing import TYPE_CHECKING

import anyio

from voice_bridge.configuration.settings import CommandSheetsSettings, ToolSettings, load_settings
from voice_bridge.entrypoints.arguments import sheets_options
from voice_bridge.features.control.abilities.describe_tools.domain.tool import McpServer, Tool
from voice_bridge.features.control.abilities.describe_tools.implementation.argcomplete import Argcomplete
from voice_bridge.features.control.abilities.describe_tools.implementation.cobra import Cobra
from voice_bridge.features.control.abilities.describe_tools.implementation.dbus_introspection import (
    DbusIntrospection,
)
from voice_bridge.features.control.abilities.describe_tools.implementation.describe_tools import describe_all, summary
from voice_bridge.features.control.abilities.describe_tools.implementation.mcp_stdio import McpStdio
from voice_bridge.features.control.abilities.describe_tools.implementation.sheet_directory import SheetDirectory

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource


def _tool(declared: ToolSettings) -> Tool:
    mcp = declared.mcp
    return Tool(
        alias=declared.alias,
        command=declared.command,
        mcp=None if mcp is None else McpServer(command=mcp.command, args=mcp.args),
        dbus=declared.dbus,
    )


def _sources(settings: CommandSheetsSettings) -> tuple[CommandSource, ...]:
    built: dict[str, CommandSource] = {
        "mcp": McpStdio(timeout=settings.mcp.timeout, errlog=sys.stderr),
        "dbus": DbusIntrospection(timeout=settings.dbus.timeout, largest=settings.dbus.largest),
        "cobra": Cobra(timeout=settings.cobra.timeout, depth=settings.cobra.depth, largest=settings.cobra.largest),
        "argcomplete": Argcomplete(
            timeout=settings.argcomplete.timeout,
            depth=settings.argcomplete.depth,
            largest=settings.argcomplete.largest,
        ),
    }
    return tuple(built[name] for name in settings.sources)


def main(arguments: list[str] | None = None) -> None:
    options = sheets_options(arguments)
    settings = load_settings(options.config)
    declared = {tool.alias: tool for tool in settings.tools}
    unknown = [alias for alias in options.aliases if alias not in declared]
    if unknown:
        sys.exit(f"not declared in [[tools]]: {', '.join(unknown)}")
    chosen = [declared[alias] for alias in options.aliases] or list(declared.values())
    sheets = settings.command_sheets
    reports = anyio.run(describe_all, tuple(map(_tool, chosen)), _sources(sheets), SheetDirectory(sheets.directory))
    _ = sys.stdout.write("".join(f"{summary(report)}\n" for report in reports))

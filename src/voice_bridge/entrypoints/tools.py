import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import holds, signature
from voice_bridge.features.control.abilities.authorize_tools.implementation.authorize_tools import Authorization
from voice_bridge.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from voice_bridge.features.control.abilities.authorize_tools.implementation.program_files import ProgramFiles
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import sheet_of
from voice_bridge.features.control.abilities.describe_tools.implementation.argcomplete import Argcomplete
from voice_bridge.features.control.abilities.describe_tools.implementation.cobra import Cobra
from voice_bridge.features.control.abilities.describe_tools.implementation.dbus_description import DbusDescription
from voice_bridge.features.control.abilities.describe_tools.implementation.dbus_introspection import (
    DbusIntrospection,
)
from voice_bridge.features.control.abilities.describe_tools.implementation.describe_tools import attempts_for, tried
from voice_bridge.features.control.abilities.describe_tools.implementation.mcp_stdio import McpStdio
from voice_bridge.features.control.abilities.describe_tools.implementation.sheet_directory import SheetDirectory
from voice_bridge.features.control.domain.tool import McpServer, Tool
from voice_bridge.features.control.implementation.documents import HttpsFetch, LinkedDocuments
from voice_bridge.features.control.implementation.served_commands import ServedCommand, served_commands

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from voice_bridge.configuration.settings import CommandSheetsSettings, Settings, ToolSettings
    from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import Signature
    from voice_bridge.features.control.abilities.authorize_tools.domain.ports import Consent
    from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource
    from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, Sheet

STATE_FILE: Final = "authorizations.state.json"
SERVE_TOOL: Final = "voice-bridge-serve-tool"

type Launch = tuple[str, tuple[str, ...]]


def _tool(declared: ToolSettings) -> Tool:
    mcp = declared.mcp
    return Tool(
        alias=declared.alias,
        command=declared.command,
        mcp=None if mcp is None else McpServer(command=mcp.command, args=mcp.args),
        dbus=declared.dbus,
        dbus_path=declared.dbus_path,
        dbus_description=declared.dbus_description,
        desktop=declared.desktop,
        launch=declared.launch,
    )


def declared_tools(settings: Settings) -> tuple[Tool, ...]:
    return tuple(map(_tool, settings.tools))


def chosen_tools(settings: Settings, aliases: Sequence[str]) -> tuple[Tool, ...]:
    declared = {tool.alias: tool for tool in declared_tools(settings)}
    unknown = [alias for alias in aliases if alias not in declared]
    if unknown:
        sys.exit(f"not declared in [[tools]]: {', '.join(unknown)}")
    return tuple(declared[alias] for alias in aliases)


def ledger(settings: CommandSheetsSettings) -> LedgerFile:
    return LedgerFile(settings.directory / STATE_FILE)


def accepted_commands(settings: CommandSheetsSettings, tool: Tool) -> tuple[ServedCommand, ...]:
    choice = ledger(settings).load().get(tool.alias)
    accepted = frozenset(choice.commands if choice is not None and holds(tool, choice) else ())
    path = sheet_file(settings, tool.alias)
    document = path.read_text(encoding="utf-8") if path.is_file() else None

    def accepts(name: str, schema: Mapping[str, object]) -> bool:
        return signature(name, schema) in accepted

    return served_commands(document, accepts)


def _sources(settings: CommandSheetsSettings, documents: LinkedDocuments) -> tuple[CommandSource, ...]:
    live = DbusIntrospection(timeout=settings.dbus.timeout, largest=settings.dbus.largest)
    built: dict[str, CommandSource] = {
        "mcp": McpStdio(timeout=settings.mcp.timeout, errlog=sys.stderr),
        "dbus": DbusDescription(documents=documents, live=live),
        "cobra": Cobra(timeout=settings.cobra.timeout, depth=settings.cobra.depth, largest=settings.cobra.largest),
        "argcomplete": Argcomplete(
            timeout=settings.argcomplete.timeout,
            depth=settings.argcomplete.depth,
            largest=settings.argcomplete.largest,
        ),
    }
    return tuple(built[name] for name in settings.sources)


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnSheet:
    alias: str
    sheet: Sheet | None
    attempts: tuple[Attempt, ...]
    shelf: SheetDirectory

    @property
    def commands(self) -> tuple[Signature, ...]:
        listed = () if self.sheet is None else self.sheet.commands
        return tuple(signature(command.name, command.input_schema) for command in listed)

    @property
    def tried(self) -> str:
        return tried(self.attempts)

    def keep(self) -> str | None:
        if self.sheet is None:
            self.shelf.remove(self.alias)
            return None
        return self.shelf.put(self.sheet)


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcedSheets:
    sources: tuple[CommandSource, ...]
    shelf: SheetDirectory

    async def draw_up(self, tool: Tool, /) -> DrawnSheet:
        attempts = await attempts_for(tool, self.sources)
        return DrawnSheet(alias=tool.alias, sheet=sheet_of(tool.alias, attempts), attempts=attempts, shelf=self.shelf)

    def remove(self, alias: str, /) -> None:
        self.shelf.remove(alias)


def authorization(settings: CommandSheetsSettings, consent: Consent) -> Authorization:
    documents = LinkedDocuments(fetch=HttpsFetch(timeout=settings.dbus.timeout))
    return Authorization(
        consent=consent,
        sheets=SourcedSheets(sources=_sources(settings, documents), shelf=SheetDirectory(settings.directory)),
        ledger=ledger(settings),
        programs=ProgramFiles(documents=documents),
    )


def _served(tool: Tool, project: Path, config: Path) -> Launch:
    if tool.mcp is not None:
        return tool.mcp.command, tool.mcp.args
    run = ("run", "--project", str(project), "--frozen", "--quiet")
    return "uv", (*run, SERVE_TOOL, "--config", str(config), "--alias", tool.alias)


def tool_servers(accepted: Sequence[Tool], *, project: Path, config: Path) -> dict[str, Launch]:
    return {
        tool.alias: _served(tool, project, config) for tool in accepted if tool.mcp is not None or tool.dbus is not None
    }


def sheet_file(settings: CommandSheetsSettings, alias: str) -> Path:
    return settings.directory / f"{alias}.json"

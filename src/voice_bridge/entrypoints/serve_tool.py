from functools import partial
from typing import TYPE_CHECKING

import anyio

from voice_bridge.configuration.settings import PipeWireToolSoundSettings, ToolSoundSettings, load_settings
from voice_bridge.entrypoints.arguments import serve_tool_options
from voice_bridge.entrypoints.tools import chosen_tools, ledger, sheet_file
from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import holds, signature
from voice_bridge.features.control.abilities.serve_tools.domain.calls import environment_for
from voice_bridge.features.control.abilities.serve_tools.implementation.gio_launch import GioLaunch
from voice_bridge.features.control.abilities.serve_tools.implementation.program_start import ProgramStart
from voice_bridge.features.control.abilities.serve_tools.implementation.session_bus import SessionBus
from voice_bridge.features.control.abilities.serve_tools.implementation.tool_server import (
    Runners,
    serve_over_stdio,
    served_commands,
    tool_server,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mcp.server.lowlevel.server import Server


def sound_output(settings: ToolSoundSettings) -> str | None:
    if isinstance(settings, PipeWireToolSoundSettings):
        return settings.pipewire.target or settings.pipewire.sink
    return None


def server_for(arguments: list[str] | None) -> Server[object]:
    options = serve_tool_options(arguments)
    settings = load_settings(options.config)
    (tool,) = chosen_tools(settings, [options.alias])
    choice = ledger(settings.command_sheets).load().get(tool.alias)
    accepted = frozenset(choice.commands if choice is not None and holds(tool, choice) else ())
    path = sheet_file(settings.command_sheets, tool.alias)
    document = path.read_text(encoding="utf-8") if path.is_file() else None

    def accepts(name: str, schema: Mapping[str, object]) -> bool:
        return signature(name, schema) in accepted

    timeout = settings.command_sheets.dbus.timeout
    environment = environment_for(sound_output(settings.tool_sound))
    return tool_server(
        name=tool.alias,
        alias=tool.alias,
        commands=served_commands(document, accepts),
        runners=Runners(
            bus=SessionBus(timeout=timeout),
            launcher=GioLaunch(timeout=timeout, environment=environment),
            starter=ProgramStart(timeout=timeout, environment=environment),
        ),
    )


def main(
    arguments: list[str] | None = None,
    *,
    stdin: anyio.AsyncFile[str] | None = None,
    stdout: anyio.AsyncFile[str] | None = None,
) -> None:
    anyio.run(partial(serve_over_stdio, server_for(arguments), stdin=stdin, stdout=stdout))

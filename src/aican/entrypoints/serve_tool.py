import sys
from functools import partial
from typing import TYPE_CHECKING

import anyio

from aican.configuration.settings import PipeWireToolSoundSettings, ToolSoundSettings, load_settings
from aican.entrypoints.arguments import serve_tool_options
from aican.entrypoints.tools import accepted_commands, chosen_tools
from aican.features.control.abilities.serve_tools.implementation.bus_names import BusNames
from aican.features.control.abilities.serve_tools.implementation.gio_launch import GioLaunch
from aican.features.control.abilities.serve_tools.implementation.one_instance import OneInstance
from aican.features.control.abilities.serve_tools.implementation.program_start import ProgramStart
from aican.features.control.abilities.serve_tools.implementation.tool_server import (
    Runners,
    serve_over_stdio,
    tool_server,
)
from aican.features.control.domain.calls import environment_for
from aican.features.control.implementation.session_bus import SessionBus

if TYPE_CHECKING:
    from mcp.server.lowlevel.server import Server


def sound_output(settings: ToolSoundSettings) -> str | None:
    if isinstance(settings, PipeWireToolSoundSettings):
        return settings.pipewire.target or settings.pipewire.sink
    return None


def server_for(arguments: list[str] | None) -> Server[object]:
    options = serve_tool_options(arguments)
    settings = load_settings(options.config)
    (tool,) = chosen_tools(settings, [options.alias])
    if tool.dbus is None:
        sys.exit(f"{tool.alias} has no dbus name: aican-serve-tool serves only an application on D-Bus")
    timeout = settings.command_sheets.dbus.timeout
    environment = environment_for(sound_output(settings.tool_sound))
    commands = accepted_commands(settings.command_sheets, tool)
    bus = SessionBus(timeout=timeout)
    return tool_server(
        name=tool.alias,
        alias=tool.alias,
        commands=commands,
        runners=Runners(
            bus=bus,
            launcher=GioLaunch(timeout=timeout, environment=environment),
            starter=ProgramStart(timeout=timeout, environment=environment),
            instance=OneInstance(
                alias=tool.alias,
                name=tool.dbus,
                actions=tuple(command.action for command in commands),
                names=BusNames(timeout=timeout),
                bus=bus,
            ),
        ),
    )


def main(
    arguments: list[str] | None = None,
    *,
    stdin: anyio.AsyncFile[str] | None = None,
    stdout: anyio.AsyncFile[str] | None = None,
) -> None:
    anyio.run(partial(serve_over_stdio, server_for(arguments), stdin=stdin, stdout=stdout))

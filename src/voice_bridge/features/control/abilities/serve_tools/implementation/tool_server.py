import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.metadata import version
from typing import TYPE_CHECKING, Final, assert_never

from mcp import types
from mcp.server.lowlevel.server import Server
from mcp.server.stdio import stdio_server
from pydantic import ValidationError

from voice_bridge.features.control.abilities.serve_tools.domain.calls import (
    Launch,
    MethodCall,
    PropertyRead,
    PropertyWrite,
    Refused,
    Start,
    call_of,
    served,
)
from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed, Outcome
from voice_bridge.features.control.domain.action import Action, action_of

if TYPE_CHECKING:
    import anyio
    from mcp.server.context import ServerRequestContext

    from voice_bridge.features.control.abilities.serve_tools.domain.calls import Call
    from voice_bridge.features.control.abilities.serve_tools.domain.ports import Bus, Launcher, Starter

ACTION: Final = "voice-bridge/action"

type Accepts = Callable[[str, Mapping[str, object]], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedCommand:
    tool: types.Tool
    action: Action


@dataclass(frozen=True, slots=True, kw_only=True)
class Runners:
    bus: Bus
    launcher: Launcher
    starter: Starter


def _command(tool: types.Tool) -> ServedCommand | None:
    action = action_of((tool.meta or {}).get(ACTION))
    return None if action is None or not served(action) else ServedCommand(tool=tool, action=action)


def served_commands(document: str | None, accepts: Accepts) -> tuple[ServedCommand, ...]:
    if document is None:
        return ()
    try:
        listing = types.ListToolsResult.model_validate_json(document)
    except ValidationError:
        return ()
    commands = (_command(tool) for tool in listing.tools if accepts(tool.name, tool.input_schema))
    return tuple(command for command in commands if command is not None)


def _text(text: str, *, error: bool = False) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=error)


def _result(outcome: Outcome) -> types.CallToolResult:
    match outcome:
        case Done(value=None):
            return _text("done")
        case Done(value=value):
            return _text(json.dumps(value))
        case Failed(reason=reason):
            return _text(reason, error=True)
        case _:
            assert_never(outcome)


async def _run(call: Call, runners: Runners) -> Outcome:
    match call:
        case MethodCall():
            return await runners.bus.call(call)
        case PropertyRead():
            return await runners.bus.read(call)
        case PropertyWrite():
            return await runners.bus.write(call)
        case Launch():
            return await runners.launcher.launch(call)
        case Start():
            return await runners.starter.start(call)
        case _:
            assert_never(call)


def tool_server(*, name: str, alias: str, commands: tuple[ServedCommand, ...], runners: Runners) -> Server[object]:
    by_name = {command.tool.name: command for command in commands}

    async def list_tools(
        _context: ServerRequestContext[object], _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[command.tool for command in commands])

    async def call_tool(
        _context: ServerRequestContext[object], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        command = by_name.get(params.name)
        if command is None:
            return _text(f"{alias} has no accepted command {params.name}", error=True)
        call = call_of(command.action, command.tool.input_schema, params.arguments or {})
        if isinstance(call, Refused):
            return _text(call.reason, error=True)
        return _result(await _run(call, runners))

    return Server(
        name,
        version=version("voice-bridge"),
        title=alias,
        instructions=(
            f"The commands of {alias} the user accepted in the terminal before this session, drawn up from the "
            "machine-readable descriptions the application publishes; nothing else of the machine is reachable here."
        ),
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


async def serve_over_stdio(
    server: Server[object], *, stdin: anyio.AsyncFile[str] | None = None, stdout: anyio.AsyncFile[str] | None = None
) -> None:
    async with stdio_server(stdin, stdout) as (read, write):
        await server.run(read, write, server.create_initialization_options())

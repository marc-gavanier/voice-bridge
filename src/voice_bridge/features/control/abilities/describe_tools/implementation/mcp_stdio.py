import tempfile
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.exceptions import MCPError

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    NO_HINTS,
    Attempt,
    Command,
    Hints,
    failed,
    listed,
)
from voice_bridge.features.control.domain.action import McpTool

if TYPE_CHECKING:
    from typing import TextIO

    import mcp_types

    from voice_bridge.features.control.domain.tool import Tool

SOURCE: Final = "mcp"
LARGEST_PAGES: Final = 100


def _hints(annotations: mcp_types.ToolAnnotations | None) -> Hints:
    if annotations is None:
        return NO_HINTS
    return Hints(
        read_only=annotations.read_only_hint,
        destructive=annotations.destructive_hint,
        idempotent=annotations.idempotent_hint,
        open_world=annotations.open_world_hint,
    )


def _title(tool: mcp_types.Tool) -> str:
    annotated = tool.annotations.title if tool.annotations else None
    return tool.title or annotated or tool.name


def command_of(tool: mcp_types.Tool) -> Command:
    return Command(
        name=tool.name,
        title=_title(tool),
        description=tool.description or "",
        input_schema=tool.input_schema,
        hints=_hints(tool.annotations),
        action=McpTool(name=tool.name),
    )


class Lister(Protocol):
    async def list_tools(self, *, cursor: str | None = None) -> mcp_types.ListToolsResult: ...


type Connect = Callable[[], AbstractAsyncContextManager[Lister]]


async def all_tools(client: Lister) -> list[mcp_types.Tool]:
    tools: list[mcp_types.Tool] = []
    cursor: str | None = None
    for _ in range(LARGEST_PAGES):
        page = await client.list_tools(cursor=cursor)
        tools.extend(page.tools)
        cursor = page.next_cursor
        if cursor is None:
            break
    return tools


FAILURES: Final = (OSError, MCPError)


def _first(error: BaseException) -> BaseException:
    if not isinstance(error, BaseExceptionGroup):
        return error
    return _first(error.exceptions[0])


async def listing(connect: Connect) -> list[mcp_types.Tool] | str:
    try:
        async with connect() as client:
            return await all_tools(client)
    except FAILURES as error:
        return f"server failed: {error}"
    except ExceptionGroup as group:
        failure = group.subgroup(FAILURES)
        if failure is None:
            raise
        return f"server failed: {_first(failure)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class McpStdio:
    timeout: float
    errlog: TextIO

    async def commands(self, tool: Tool, /) -> Attempt:
        if tool.mcp is None:
            return failed(SOURCE, "no MCP server declared")
        with tempfile.TemporaryDirectory(prefix="voice-bridge-mcp-") as empty:
            server = StdioServerParameters(command=tool.mcp.command, args=list(tool.mcp.args), cwd=empty)
            tools: list[mcp_types.Tool] | str = "no answer in time"
            with anyio.move_on_after(self.timeout):
                tools = await listing(lambda: Client(stdio_client(server, errlog=self.errlog)))
        if isinstance(tools, str):
            return failed(SOURCE, tools)
        return listed(SOURCE, map(command_of, tools))

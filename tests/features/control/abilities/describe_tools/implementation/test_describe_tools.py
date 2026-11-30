from dataclasses import dataclass, field

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    NO_HINTS,
    NO_INPUT,
    Attempt,
    Command,
    failed,
    listed,
)
from voice_bridge.features.control.abilities.describe_tools.implementation.describe_tools import attempts_for, tried
from voice_bridge.features.control.domain.action import Argv
from voice_bridge.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio

GH = Tool(alias="gh", command="gh", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=())
PR = Command(
    name="pr",
    title="pr",
    action=Argv(argv=("/usr/bin/gh", "pr")),
    description="",
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)


@dataclass(slots=True)
class Source:
    attempt: Attempt
    asked: list[str] = field(default_factory=list[str])

    async def commands(self, tool: Tool, /) -> Attempt:
        self.asked.append(tool.alias)
        return self.attempt


def sources(*attempts: Attempt) -> tuple[CommandSource, ...]:
    return tuple(Source(attempt) for attempt in attempts)


async def test_each_source_is_tried_in_order_until_one_lists_commands() -> None:
    attempts = await attempts_for(GH, sources(failed("mcp", "no MCP server declared"), listed("cobra", (PR,))))
    assert attempts == (failed("mcp", "no MCP server declared"), listed("cobra", (PR,)))


async def test_the_sources_after_the_one_that_describes_the_tool_are_never_asked() -> None:
    later = Source(listed("argcomplete", (PR,)))
    _ = await attempts_for(GH, (Source(listed("cobra", (PR,))), later))
    assert later.asked == []


async def test_every_source_is_tried_when_none_lists_a_command() -> None:
    attempts = await attempts_for(GH, sources(failed("mcp", "no MCP server declared"), failed("cobra", "not cobra")))
    assert attempts == (failed("mcp", "no MCP server declared"), failed("cobra", "not cobra"))


def test_what_was_tried_says_the_outcome_of_each_source() -> None:
    assert tried((failed("mcp", "no MCP server declared"), listed("cobra", (PR,)))) == (
        "mcp: no MCP server declared; cobra: 1 command"
    )


def test_what_was_tried_says_when_no_source_was_tried() -> None:
    assert tried(()) == "no source"

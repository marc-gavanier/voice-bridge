from dataclasses import dataclass, field

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource
from voice_bridge.features.control.abilities.describe_tools.domain.ports import Shelf as ShelfPort
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import (
    Argv,
    Attempt,
    Command,
    Sheet,
    failed,
    listed,
)
from voice_bridge.features.control.abilities.describe_tools.domain.tool import Tool
from voice_bridge.features.control.abilities.describe_tools.implementation.describe_tools import (
    Report,
    describe,
    describe_all,
    summary,
)

pytestmark = pytest.mark.anyio

GH = Tool(alias="gh", command="gh")
GREP = Tool(alias="grep", command="grep")
PR = Command(name="pr", title="pr", action=Argv(argv=("/usr/bin/gh", "pr")))


@dataclass(slots=True)
class Source:
    attempt: Attempt
    asked: list[str] = field(default_factory=list[str])

    async def commands(self, tool: Tool, /) -> Attempt:
        self.asked.append(tool.alias)
        return self.attempt if tool.alias == "gh" else failed(self.attempt.source, "not recognized")


@dataclass(slots=True)
class Shelf:
    sheets: dict[str, Sheet] = field(default_factory=dict[str, Sheet])

    def put(self, sheet: Sheet, /) -> str:
        self.sheets[sheet.alias] = sheet
        return f"/sheets/{sheet.alias}.json"

    def remove(self, alias: str, /) -> None:
        _ = self.sheets.pop(alias, None)


def sources(*attempts: Attempt) -> tuple[CommandSource, ...]:
    return tuple(Source(attempt) for attempt in attempts)


def shelf_port(shelf: Shelf) -> ShelfPort:
    return shelf


def stale() -> Shelf:
    return Shelf({"gh": Sheet(alias="gh", source="cobra", tried=(), commands=(PR,))})


async def test_a_tool_described_by_a_source_has_its_sheet_put_on_the_shelf() -> None:
    shelf = Shelf()
    _ = await describe(GH, sources(failed("mcp", "no MCP server declared"), listed("cobra", (PR,))), shelf_port(shelf))
    assert shelf.sheets["gh"].commands == (PR,)


async def test_the_sources_after_the_one_that_describes_the_tool_are_never_asked() -> None:
    later = Source(listed("argcomplete", (PR,)))
    _ = await describe(GH, (Source(listed("cobra", (PR,))), later), Shelf())
    assert later.asked == []


async def test_a_report_says_where_the_sheet_is_and_what_was_tried() -> None:
    report = await describe(
        GH, (Source(failed("mcp", "no MCP server declared")), Source(listed("cobra", (PR,)))), Shelf()
    )
    assert report == Report(
        alias="gh",
        tried=(failed("mcp", "no MCP server declared"), listed("cobra", (PR,))),
        location="/sheets/gh.json",
    )


async def test_a_tool_no_source_describes_loses_its_old_sheet() -> None:
    shelf = stale()
    report = await describe(GH, (Source(failed("cobra", "no completion answer")),), shelf)
    assert (report.location, shelf.sheets) == (None, {})


async def test_every_declared_tool_is_described_in_order() -> None:
    reports = await describe_all((GH, GREP), (Source(listed("cobra", (PR,))),), Shelf())
    assert tuple((report.alias, report.location) for report in reports) == (("gh", "/sheets/gh.json"), ("grep", None))


def test_a_summary_says_how_many_commands_came_from_where() -> None:
    report = Report(alias="gh", tried=(failed("mcp", "no MCP server declared"), listed("cobra", (PR,))), location="/s")
    assert summary(report) == "gh: 1 command from cobra, in /s (mcp: no MCP server declared; cobra: 1 command)"


def test_a_summary_says_a_tool_without_a_sheet_has_no_direct_orders() -> None:
    report = Report(alias="grep", tried=(failed("cobra", "not built with cobra"),), location=None)
    assert summary(report) == "grep: no sheet, so no direct orders (cobra: not built with cobra)"


def test_a_summary_says_when_no_source_was_tried() -> None:
    assert summary(Report(alias="grep", tried=(), location=None)) == "grep: no sheet, so no direct orders (no source)"

from dataclasses import dataclass
from typing import TYPE_CHECKING

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, sheet_of

if TYPE_CHECKING:
    from collections.abc import Sequence

    from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource, Shelf
    from voice_bridge.features.control.abilities.describe_tools.domain.tool import Tool


@dataclass(frozen=True, slots=True, kw_only=True)
class Report:
    alias: str
    tried: tuple[Attempt, ...]
    location: str | None


async def describe(tool: Tool, sources: Sequence[CommandSource], shelf: Shelf) -> Report:
    attempts: list[Attempt] = []
    for source in sources:
        attempt = await source.commands(tool)
        attempts.append(attempt)
        if attempt.commands:
            break
    sheet = sheet_of(tool.alias, attempts)
    if sheet is None:
        shelf.remove(tool.alias)
        return Report(alias=tool.alias, tried=tuple(attempts), location=None)
    return Report(alias=tool.alias, tried=tuple(attempts), location=shelf.put(sheet))


async def describe_all(tools: Sequence[Tool], sources: Sequence[CommandSource], shelf: Shelf) -> tuple[Report, ...]:
    return tuple([await describe(tool, sources, shelf) for tool in tools])


def summary(report: Report) -> str:
    tried = "; ".join(f"{attempt.source}: {attempt.outcome}" for attempt in report.tried) or "no source"
    if report.location is None:
        return f"{report.alias}: no sheet, so no direct orders ({tried})"
    return f"{report.alias}: {report.tried[-1].outcome} from {report.tried[-1].source}, in {report.location} ({tried})"

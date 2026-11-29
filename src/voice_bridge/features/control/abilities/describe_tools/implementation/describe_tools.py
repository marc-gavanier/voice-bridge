from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource
    from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt
    from voice_bridge.features.control.domain.tool import Tool


async def attempts_for(tool: Tool, sources: Sequence[CommandSource]) -> tuple[Attempt, ...]:
    attempts: list[Attempt] = []
    for source in sources:
        attempt = await source.commands(tool)
        attempts.append(attempt)
        if attempt.commands:
            break
    return tuple(attempts)


def tried(attempts: Iterable[Attempt]) -> str:
    return "; ".join(f"{attempt.source}: {attempt.outcome}" for attempt in attempts) or "no source"

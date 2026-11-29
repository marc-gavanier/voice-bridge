from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.control.abilities.describe_tools.domain.completion import (
    Candidate,
    cli_command,
    cobra_argv,
    cobra_candidates,
    speaks_cobra,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, failed, listed
from voice_bridge.features.control.abilities.describe_tools.implementation.command_line import WHOLE, located, walk
from voice_bridge.features.control.abilities.describe_tools.implementation.probe import Run, probe

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.tool import Tool

SOURCE: Final = "cobra"


@dataclass(frozen=True, slots=True, kw_only=True)
class Cobra:
    timeout: float
    depth: int
    largest: int
    run: Run = probe

    async def commands(self, tool: Tool, /) -> Attempt:
        found = located(tool.command, WHOLE)
        if isinstance(found, str):
            return failed(SOURCE, found)
        path, content = found
        if not speaks_cobra(content):
            return failed(SOURCE, "not built with cobra")
        program = str(path)

        async def ask(words: tuple[str, ...]) -> tuple[Candidate, ...] | None:
            answer = None
            with anyio.move_on_after(self.timeout):
                answer = await self.run(cobra_argv(program, words), environment={})
            return None if answer is None else cobra_candidates(answer)

        entries = await walk(ask, depth=self.depth, largest=self.largest)
        if entries is None:
            return failed(SOURCE, "no completion answer")
        return listed(SOURCE, (cli_command(program, entry.words, entry.description) for entry in entries))

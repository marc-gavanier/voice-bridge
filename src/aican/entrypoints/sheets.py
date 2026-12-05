import sys
from typing import TYPE_CHECKING

import anyio

from aican.configuration.settings import load_settings
from aican.entrypoints.arguments import sheets_options
from aican.entrypoints.tools import authorization, chosen_tools, declared_tools
from aican.features.control.abilities.authorize_tools.implementation.authorize_tools import (
    Authorization,
    recheck,
)
from aican.features.control.abilities.authorize_tools.implementation.terminal_consent import TerminalConsent

if TYPE_CHECKING:
    from typing import TextIO

    from aican.features.control.domain.tool import Tool


async def _rechecked(tools: tuple[Tool, ...], ports: Authorization) -> tuple[str, ...]:
    return tuple([await recheck(tool, ports) for tool in tools])


def main(arguments: list[str] | None = None, *, answers: TextIO | None = None) -> None:
    options = sheets_options(arguments)
    settings = load_settings(options.config)
    tools = chosen_tools(settings, options.aliases) or declared_tools(settings)
    consent = TerminalConsent(incoming=answers or sys.stdin, outgoing=sys.stderr)
    lines = anyio.run(_rechecked, tools, authorization(settings.command_sheets, consent))
    _ = sys.stdout.write("".join(f"{line}\n" for line in lines))

import sys
from typing import TYPE_CHECKING

import anyio

from voice_bridge.configuration.settings import load_settings
from voice_bridge.entrypoints.arguments import authorize_options
from voice_bridge.entrypoints.tools import authorization, chosen_tools, declared_tools
from voice_bridge.features.control.abilities.authorize_tools.implementation.authorize_tools import (
    Authorization,
    reconsider,
    settle,
)
from voice_bridge.features.control.abilities.authorize_tools.implementation.terminal_consent import TerminalConsent

if TYPE_CHECKING:
    from typing import TextIO

    from voice_bridge.features.control.domain.tool import Tool


async def _authorized(declared: tuple[Tool, ...], named: tuple[Tool, ...], ports: Authorization) -> tuple[str, ...]:
    if not named:
        return await settle(declared, ports)
    return tuple([await reconsider(tool, ports) for tool in named])


def main(arguments: list[str] | None = None, *, answers: TextIO | None = None) -> None:
    options = authorize_options(arguments)
    settings = load_settings(options.config)
    named = chosen_tools(settings, options.aliases)
    consent = TerminalConsent(incoming=answers or sys.stdin, outgoing=sys.stderr)
    ports = authorization(settings.command_sheets, consent)
    lines = anyio.run(_authorized, declared_tools(settings), named, ports)
    _ = sys.stdout.write("".join(f"{line}\n" for line in lines))

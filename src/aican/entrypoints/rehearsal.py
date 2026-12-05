import logging
import math
import sys
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING

import anyio

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.settings import Settings, load_settings
from aican.entrypoints.arguments import config_file
from aican.entrypoints.crashes import crash_file_of, watching_crashes, watching_hangs
from aican.entrypoints.logs import configure_logging, run_logged
from aican.entrypoints.telemetry import report_errors
from aican.entrypoints.transport import Role, build_transport
from aican.entrypoints.voice import AssistantSide, converse
from aican.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
from aican.features.conversation.abilities.hold_conversation.implementation.echo import Echo
from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


def now() -> datetime:
    return datetime.now().astimezone()


async def rehearse(settings: Settings, language: LanguagePack, _rewatch: Callable[[float], None]) -> None:
    said_in, said_out = anyio.create_memory_object_stream[SessionUpdate](math.inf)
    async with said_in, said_out:
        side = AssistantSide(assistant=Echo(updates=said_in), updates=said_out, board=WorkBoard(clock=now))
        transport = build_transport(settings.transport, Role.REHEARSAL, anyio.current_time)
        await converse(settings, language, side, transport)


def main() -> None:
    settings = load_settings(config_file("Repeat everything the speaker says, to test the voice path.", sys.argv[1:]))
    configure_logging(settings.log_file.with_name("rehearsal.log"), settings.log_retention)
    _ = report_errors()
    with watching_crashes(crash_file_of(settings.log_file.with_name("rehearsal.log"))) as watch:
        run_logged(
            watching_hangs, watch, settings.hang_after, partial(rehearse, settings, language_pack(settings.language))
        )

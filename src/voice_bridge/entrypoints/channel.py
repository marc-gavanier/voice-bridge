import logging
import math
import os
import signal
import sys
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING, assert_never, cast

import anyio

from voice_bridge.configuration.language import LanguagePack, language_pack, load_instructions
from voice_bridge.configuration.log_config import logging_of, reapply_logging
from voice_bridge.configuration.reload import Loaded, kept_logging, logging_changed
from voice_bridge.configuration.settings import Settings, read_config
from voice_bridge.entrypoints.arguments import config_file
from voice_bridge.entrypoints.crashes import crash_file_of, watching_crashes, watching_hangs
from voice_bridge.entrypoints.hangup import reload_on
from voice_bridge.entrypoints.logs import configure_logging, run_logged
from voice_bridge.entrypoints.reload import PID_FILE
from voice_bridge.entrypoints.telemetry import report_errors
from voice_bridge.entrypoints.transport import Role, build_transport
from voice_bridge.entrypoints.voice import AssistantSide, Retune, audio_source, converse
from voice_bridge.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
from voice_bridge.features.conversation.abilities.hold_conversation.implementation.claude_activity import (
    listen_to_claude,
)
from voice_bridge.features.conversation.abilities.hold_conversation.implementation.claude_channel import (
    BoardTool,
    ChannelTools,
    EndSessionTool,
    PlayTool,
    ReplyTool,
    channel_server,
    serve_over_stdio,
)
from voice_bridge.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
from voice_bridge.features.speaking.abilities.play_clip.implementation.clip_file import check_clip
from voice_bridge.features.speaking.abilities.speak.implementation.openai_speech import voice_readiness
from voice_bridge.libraries.pid_file.pid_file import Taken, Written, written

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Callable
    from pathlib import Path

    from anyio.abc import TaskStatus

    from voice_bridge.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from voice_bridge.features.conversation.abilities.hold_conversation.domain.ports import Assistant

logger = logging.getLogger(__name__)


def now() -> datetime:
    return datetime.now().astimezone()


def _play_tool(settings: Settings, language: LanguagePack, rate: int) -> PlayTool:
    source = audio_source(settings.clips.source, rate)

    async def check(path: str) -> None:
        await anyio.to_thread.run_sync(partial(check_clip, path, source=source))

    directories = ", ".join(str(directory) for directory in settings.clips.source.folder.directories)
    return PlayTool(
        description=language.play_tool_description,
        path_description=language.play_path_description.format(directories=directories),
        label_description=language.play_label_description,
        check=check,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Logged:
    assistant: Assistant
    board: WorkBoard

    async def prompt(self, prompt: Prompt) -> None:
        logger.info(
            "forwarded %r%s, acknowledged with %r",
            prompt.text,
            " after an interruption" if prompt.interrupted else "",
            prompt.acknowledgement,
        )
        self.board.forwarded()
        await self.assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        logger.info("told the assistant %r", text)
        await self.assistant.tell(text)

    async def close(self) -> None:
        await self.assistant.close()


def _log_pid_file(outcome: Written | Taken) -> None:
    match outcome:
        case Written(path=path):
            logger.info("process %d written to %s, where voice-bridge-reload finds it", os.getpid(), path)
        case Taken(path=path):
            logger.warning("%s is held by another bridge: voice-bridge-reload reaches that one, not this one", path)
        case _:
            assert_never(outcome)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Reloading:
    config_file: Path
    running: Loaded
    hangups: AsyncIterable[object]
    rewatch: Callable[[float], None]


@dataclass(slots=True, kw_only=True)
class _Serving:
    settings: Settings


def _relogged(running: Settings, settings: Settings) -> Settings:
    if not logging_changed(running, settings):
        return settings
    refused = reapply_logging(
        logging_of(settings.log_file, settings.log_retention, settings.logging),
        running=logging_of(running.log_file, running.log_retention, running.logging),
    )
    if refused is not None:
        logger.warning("the logging is kept: %s", refused.reason)
        return kept_logging(settings, running=running)
    logger.info("logging reapplied")
    return settings


async def _retune_all(
    serving: _Serving, rewatch: Callable[[float], None], retune: Retune, settings: Settings
) -> Settings:
    logged = _relogged(serving.settings, settings)
    rewatch(logged.hang_after)
    serving.settings = await retune(logged)
    return serving.settings


async def serve(settings: Settings, language: LanguagePack, reloading: _Reloading) -> None:
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](math.inf)
    board = WorkBoard(clock=now)
    transport = build_transport(settings.transport, Role.BRIDGE, anyio.current_time)
    serving = _Serving(settings=settings)

    def health() -> str:
        return serving.settings.speech_synthesis.openai.health

    async with (
        updates_in,
        updates_out,
        voice_readiness(str(settings.speech_synthesis.openai.url), health) as voice_ready,
    ):
        server = channel_server(
            instructions=load_instructions(
                settings.assistant.claude_code.instructions_file, default=language.instructions
            ),
            tools=ChannelTools(
                reply=ReplyTool(
                    description=language.reply_tool_description,
                    text_description=language.reply_text_description,
                    voice_ready=voice_ready,
                ),
                end_session=EndSessionTool(
                    description=language.end_tool_description, text_description=language.end_text_description
                ),
                board=BoardTool(description=language.board_tool_description, read=board.report),
                play=_play_tool(settings, language, transport.rate),
            ),
            updates=updates_in,
        )

        async def talk_to(claude_code: Assistant) -> None:
            side = AssistantSide(
                assistant=_Logged(assistant=claude_code, board=board), updates=updates_out, board=board
            )
            async with anyio.create_task_group() as tasks:
                _ = tasks.start_soon(listen_to_claude, settings.assistant.claude_code.activity_socket, updates_in.send)

                async def conversing(*, task_status: TaskStatus[Retune]) -> None:
                    await converse(settings, language, side, transport, task_status=task_status)
                    tasks.cancel_scope.cancel()

                retune = cast("Retune", await tasks.start(conversing))
                _ = tasks.start_soon(
                    reload_on,
                    reloading.hangups,
                    reloading.config_file,
                    reloading.running,
                    os.environ,
                    partial(_retune_all, serving, reloading.rewatch, retune),
                )

        await serve_over_stdio(server, talk_to, pid=settings.assistant.claude_code.claude_pid)


async def _serve_reloading(
    settings: Settings, language: LanguagePack, path: Path, file: dict[str, object], rewatch: Callable[[float], None]
) -> None:
    with anyio.open_signal_receiver(signal.SIGHUP) as hangups, written(PID_FILE) as pid_file:
        _log_pid_file(pid_file)
        running = Loaded(settings=settings, file=file)
        await serve(settings, language, _Reloading(config_file=path, running=running, hangups=hangups, rewatch=rewatch))


def main() -> None:
    path = config_file("Talk to this Claude Code session over Mumble.", sys.argv[1:])
    file = read_config(path)
    settings = Settings.model_validate(file)
    configure_logging(settings.log_file, settings.log_retention, settings.logging)
    _ = report_errors()
    with watching_crashes(crash_file_of(settings.log_file)) as watch:
        run_logged(
            watching_hangs,
            watch,
            settings.hang_after,
            partial(_serve_reloading, settings, language_pack(settings.language), path, file),
        )

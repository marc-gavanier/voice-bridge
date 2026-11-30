import json
import logging
import subprocess
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, cast

import anyio
from anyio.streams.buffered import BufferedByteReceiveStream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from anyio.abc import ByteReceiveStream, ByteSendStream, Process, TaskGroup
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

logger = logging.getLogger(__name__)

KEPT_ENVIRONMENT: Final = (
    "HOME",
    "PATH",
    "USER",
    "LOGNAME",
    "LANG",
    "LC_ALL",
    "XDG_CONFIG_HOME",
    "XDG_RUNTIME_DIR",
    "CLAUDE_CONFIG_DIR",
)
SETTINGS: Final = json.dumps({"disableAllHooks": True, "alwaysThinkingEnabled": False})
SUBSCRIPTION: Final = "none"
LONGEST_LINE: Final = 4 * 1024 * 1024


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeCodeSetup:
    executable: str
    model: str
    effort: str
    prompt: str
    warm_up: str
    turns: int
    timeout: float
    retry: float
    grace: float


def environment_of(environ: Mapping[str, str]) -> dict[str, str]:
    return {key: environ[key] for key in KEPT_ENVIRONMENT if key in environ}


def claude_code_argv(setup: ClaudeCodeSetup) -> list[str]:
    return [
        setup.executable,
        "--print",
        "--model",
        setup.model,
        "--effort",
        setup.effort,
        "--system-prompt",
        setup.prompt,
        "--tools",
        "",
        "--setting-sources",
        "project",
        "--settings",
        SETTINGS,
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
    ]


class _BrokenSessionError(Exception):
    pass


def _message(words: str) -> bytes:
    return (json.dumps({"type": "user", "message": {"role": "user", "content": words}}) + "\n").encode()


@dataclass(slots=True, kw_only=True)
class Session:
    process: Process
    stdin: ByteSendStream
    lines: BufferedByteReceiveStream
    timeout: float
    grace: float
    subscribed: bool = False
    turns: int = 0

    def _read(self, line: bytes) -> dict[str, object]:
        try:
            event = cast("object", json.loads(line))
        except ValueError as error:
            raise _BrokenSessionError from error
        return cast("dict[str, object]", event) if isinstance(event, dict) else {}

    def _check_init(self, event: dict[str, object]) -> None:
        source = event.get("apiKeySource")
        if source != SUBSCRIPTION:
            logger.warning("Claude Code is refused: it would be paid by %s, not by the subscription", source)
            raise _BrokenSessionError
        self.subscribed = True

    def _reply(self, event: dict[str, object]) -> str | None:
        if not self.subscribed:
            logger.warning("Claude Code answered before telling how it is paid")
            raise _BrokenSessionError
        self.turns += 1
        result = event.get("result")
        if event.get("is_error") is not False or not isinstance(result, str):
            logger.warning("Claude Code gave no phrase: %s", result)
            return None
        return result

    async def _result(self) -> str | None:
        while True:
            event = self._read(await self.lines.receive_until(b"\n", LONGEST_LINE))
            match event.get("type"), event.get("subtype"):
                case "system", "init":
                    self._check_init(event)
                case "result", _:
                    return self._reply(event)
                case _:
                    pass

    async def ask(self, words: str) -> str | None:
        try:
            with anyio.fail_after(self.timeout):
                await self.stdin.send(_message(words))
                return await self._result()
        except TimeoutError:
            logger.warning("Claude Code took more than %.1f s to phrase %r", self.timeout, words)
        except _BrokenSessionError, anyio.EndOfStream, anyio.IncompleteRead, anyio.DelimiterNotFound:
            logger.warning("the Claude Code session broke while phrasing %r", words)
        except OSError, anyio.BrokenResourceError:
            logger.warning("the Claude Code session ended before phrasing %r", words)
        return None

    async def close(self) -> None:
        with anyio.CancelScope(shield=True):
            with anyio.move_on_after(self.grace):
                await self.stdin.aclose()
                _ = await self.process.wait()
            if self.process.returncode is None:
                self.process.kill()
            await self.process.aclose()


async def warmed_session(setup: ClaudeCodeSetup, directory: str, environment: Mapping[str, str]) -> Session | None:
    started = anyio.current_time()
    try:
        process = await anyio.open_process(
            claude_code_argv(setup),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=directory,
            env=dict(environment),
        )
    except OSError as error:
        logger.warning("Claude Code cannot be run: %s", error)
        return None
    session = Session(
        process=process,
        stdin=cast("ByteSendStream", process.stdin),
        lines=BufferedByteReceiveStream(cast("ByteReceiveStream", process.stdout)),
        timeout=setup.timeout,
        grace=setup.grace,
    )
    try:
        warmed = await session.ask(setup.warm_up)
    except anyio.get_cancelled_exc_class():
        await session.close()
        raise
    if warmed is None:
        await session.close()
        return None
    session.turns = 0
    logger.info("a Claude Code session on %s is warm after %.2f s", setup.model, anyio.current_time() - started)
    return session


async def _keep_spares(
    setup: ClaudeCodeSetup, directory: str, environment: Mapping[str, str], spares: MemoryObjectSendStream[Session]
) -> None:
    async with spares:
        while True:
            session = await warmed_session(setup, directory, environment)
            if session is None:
                await anyio.sleep(setup.retry)
                continue
            try:
                await spares.send(session)
            except anyio.get_cancelled_exc_class():
                await session.close()
                raise


@dataclass(slots=True, kw_only=True)
class ClaudeCode:
    turns: int
    spares: MemoryObjectReceiveStream[Session]
    tasks: TaskGroup
    lock: anyio.Lock = field(default_factory=anyio.Lock)
    current: Session | None = None

    def _session(self) -> Session | None:
        if self.current is None:
            try:
                self.current = self.spares.receive_nowait()
            except anyio.WouldBlock:
                return None
        return self.current

    async def __call__(self, words: str, /) -> str | None:
        async with self.lock:
            session = self._session()
            if session is None:
                logger.info("no warm Claude Code session to phrase %r", words)
                return None
            reply = await session.ask(words)
            if reply is None or session.turns >= self.turns:
                self.current = None
                _ = self.tasks.start_soon(session.close)
            return reply


@asynccontextmanager
async def claude_code(setup: ClaudeCodeSetup, environment: Mapping[str, str]) -> AsyncGenerator[ClaudeCode]:
    spares_in, spares_out = anyio.create_memory_object_stream[Session](0)
    async with anyio.TemporaryDirectory() as directory, spares_out, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(_keep_spares, setup, directory, environment, spares_in)
        phrasing = ClaudeCode(turns=setup.turns, spares=spares_out, tasks=tasks)
        try:
            yield phrasing
        finally:
            tasks.cancel_scope.cancel()
            if phrasing.current is not None:
                await phrasing.current.close()

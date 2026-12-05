import json
import logging
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import anyio

if TYPE_CHECKING:
    from collections.abc import Callable

    from anyio.abc import ByteReceiveStream, Process

logger = logging.getLogger(__name__)

LOWEST_PRIORITY = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class PipeWireCapture:
    program: str
    rate: int
    sink: str
    description: str
    target: str | None
    latency: str
    grace: float = 1.0

    def _properties(self) -> dict[str, object]:
        if self.target is None:
            return {
                "media.class": "Audio/Sink",
                "node.name": self.sink,
                "node.description": self.description,
                "priority.session": LOWEST_PRIORITY,
                "priority.driver": LOWEST_PRIORITY,
            }
        return {"stream.capture.sink": True, "node.description": self.description}

    def command(self) -> tuple[str, ...]:
        target = () if self.target is None else ("--target", self.target)
        return (
            self.program,
            "--rate",
            str(self.rate),
            "--channels",
            "1",
            "--format",
            "s16",
            "--latency",
            self.latency,
            *target,
            "-P",
            json.dumps(self._properties()),
            "-",
        )

    async def _end(self, process: Process) -> None:
        with anyio.CancelScope(shield=True):
            if process.returncode is None:
                process.terminate()
                with anyio.move_on_after(self.grace):
                    _ = await process.wait()
            if process.returncode is None:
                process.kill()
            await process.aclose()

    async def __call__(self, hear: Callable[[bytes], None], /) -> None:
        try:
            process = await anyio.open_process(
                self.command(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
        except OSError as error:
            logger.warning("the tools' sound cannot be captured: %s", error)
            return
        logger.info("capturing the tools' sound from %s", self.target or self.sink)
        try:
            async for chunk in cast("ByteReceiveStream", process.stdout):
                hear(chunk)
            reason = (await _text(cast("ByteReceiveStream", process.stderr))).strip()
            code = await process.wait()
            logger.warning("the capture of the tools' sound ended with code %d: %s", code, reason)
        finally:
            await self._end(process)


async def _text(stream: ByteReceiveStream) -> str:
    return b"".join([chunk async for chunk in stream]).decode(errors="replace")

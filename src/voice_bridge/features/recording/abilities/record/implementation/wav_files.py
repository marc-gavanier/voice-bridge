import logging
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.recording.domain.take import Take, expired, file_name, laid, longest_gap
from voice_bridge.libraries.audio.pcm import duration
from voice_bridge.libraries.audio.wav import encode

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime
    from pathlib import Path

logger = logging.getLogger(__name__)

PRIVATE: Final = 0o700


@dataclass(frozen=True, slots=True, kw_only=True)
class WavFiles:
    directory: Path
    rate: int
    jitter: float
    wall: Callable[[float], datetime]
    kept: int | None

    async def keep(self, take: Take, /) -> None:
        path = self.directory / file_name(take, self.wall(take.start))
        pcm = laid(take, self.rate, self.jitter)
        await anyio.Path(self.directory).mkdir(mode=PRIVATE, parents=True, exist_ok=True)
        await anyio.Path(path.parent).mkdir(mode=PRIVATE, exist_ok=True)
        _ = await anyio.Path(path).write_bytes(encode(pcm, rate=self.rate))
        logger.info(
            "kept %s: %.1f s, longest gap %.0f ms", path.name, duration(pcm, self.rate), longest_gap(take) * 1000
        )
        await self._prune()

    async def _prune(self) -> None:
        folders = tuple([folder.name async for folder in anyio.Path(self.directory).iterdir() if await folder.is_dir()])
        for day in expired(folders, self.kept):
            await anyio.to_thread.run_sync(shutil.rmtree, self.directory / day)
            logger.info("deleted the recordings of %s", day)

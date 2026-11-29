import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio

from voice_bridge.features.recording.domain.take import Take, file_name, summary
from voice_bridge.libraries.audio.wav import encode

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class WavFiles:
    directory: Path
    rate: int

    async def keep(self, take: Take, /) -> None:
        path = self.directory / file_name(take)
        await anyio.Path(path.parent).mkdir(parents=True, exist_ok=True)
        _ = await anyio.Path(path).write_bytes(encode(take.pcm, rate=self.rate))
        logger.info("%s: %s", path.name, summary(take, self.rate))

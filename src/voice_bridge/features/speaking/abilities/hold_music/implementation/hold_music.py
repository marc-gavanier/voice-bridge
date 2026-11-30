import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.speaking.domain.audio import AudioRefused, AudioUnreadable
from voice_bridge.libraries.audio.pcm import SAMPLE_BYTES, ramp, scaled

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from voice_bridge.features.speaking.abilities.hold_music.domain.ports import Speaker
    from voice_bridge.features.speaking.domain.audio import Audio
    from voice_bridge.features.speaking.domain.ports import AudioSource

logger = logging.getLogger(__name__)

HELD_BACK: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Playing:
    audio: Audio
    sounded: bool


def _picked(source: AudioSource) -> Playing | None:
    match source.pick():
        case AudioRefused(reason=reason):
            logger.warning("hold music silent: %s", reason)
            return None
        case audio:
            logger.info("hold music plays %s", audio.name)
            return Playing(audio=audio, sounded=False)


def _next_frame(playing: Playing) -> bytes | None:
    match next(playing.audio.frames, None):
        case AudioUnreadable(reason=reason):
            logger.warning("hold music cut short: %s: %s", playing.audio.name, reason)
            return None
        case frame:
            return frame


def _frame(source: AudioSource, playing: Playing | None) -> tuple[Playing | None, bytes]:
    while True:
        current = playing or _picked(source)
        if current is None:
            return None, b""
        frame = _next_frame(current)
        if frame:
            return Playing(audio=current.audio, sounded=True), frame
        if frame is None and not current.sounded:
            logger.warning("hold music silent: %s gave no sound", current.audio.name)
            return None, b""
        playing = None if frame is None else current


@dataclass(slots=True, kw_only=True)
class HoldMusic:
    source: AudioSource
    speaker: Speaker
    rate: int
    volume: float
    chunk: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    sleep: Callable[[float], Awaitable[None]] = field(default=anyio.sleep)
    playing: Playing | None = field(default=None, init=False)
    ahead: bytes = field(default=b"", init=False)

    def _size(self, seconds: float) -> int:
        return round(self.rate * seconds) * SAMPLE_BYTES

    async def _fill(self, size: int) -> None:
        while len(self.ahead) < size:
            self.playing, frame = await anyio.to_thread.run_sync(_frame, self.source, self.playing)
            if not frame:
                return
            self.ahead += scaled(frame, self.volume)

    def _split(self, size: int) -> bytes:
        piece, self.ahead = self.ahead[:size], self.ahead[size:]
        return piece

    async def _take(self, seconds: float) -> bytes:
        size = self._size(seconds)
        await self._fill(size + self._size(self.fade_out))
        return self._split(size)

    def _play(self, pcm: bytes) -> None:
        if pcm:
            self.speaker.play(pcm)

    def fade(self) -> None:
        self.speaker.stop()
        if self.fade_out > 0:
            self._play(ramp(self._split(self._size(self.fade_out)), 1.0, 0.0))
        if self.playing is not None and self.playing.audio.live:
            self.playing, self.ahead = None, b""

    async def __call__(self) -> None:
        if self.fade_in > 0:
            self._play(ramp(await self._take(self.fade_in), 0.0, 1.0))
        self._play(await self._take(self.chunk))
        while piece := await self._take(self.chunk):
            self.speaker.play(piece)
            await self._paced()

    async def _paced(self) -> None:
        await self.sleep(self.chunk)
        while self.speaker.queued() > HELD_BACK * self._size(self.chunk):
            if self.playing is not None and self.playing.audio.live:
                _ = await self._take(self.chunk)
            await self.sleep(self.chunk)

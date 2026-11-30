import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused, AudioUnreadable
from voice_bridge.libraries.audio.pcm import duration, scaled

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator

    from voice_bridge.features.speaking.domain.ports import AudioSource

PIECE: Final = 0.5
AHEAD: Final = 5.0

logger = logging.getLogger(__name__)


class ClipRefusedError(ValueError):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Pace:
    ahead: float = AHEAD
    clock: Callable[[], float] = anyio.current_time
    sleep: Callable[[float], Awaitable[None]] = anyio.sleep


def _first_sound(audio: Audio) -> bytes | AudioUnreadable:
    return next((frame for frame in audio.frames if frame), b"")


def _refusal(path: str, found: Audio | AudioRefused) -> str | None:
    match found:
        case AudioRefused(reason=reason):
            return reason
        case audio:
            match _first_sound(audio):
                case AudioUnreadable():
                    return f"{path} holds no audio FFmpeg can read"
                case b"":
                    return f"{path} holds no sound"
                case _:
                    return None


def check_clip(path: str, *, source: AudioSource) -> None:
    message = _refusal(path, source.find(path))
    if message is not None:
        raise ClipRefusedError(message)


def _next_piece(frames: Iterator[bytes | AudioUnreadable], size: int) -> bytes | AudioUnreadable:
    piece = bytearray()
    for frame in frames:
        if isinstance(frame, AudioUnreadable):
            return frame
        piece += frame
        if len(piece) >= size:
            break
    return bytes(piece)


@dataclass(frozen=True, slots=True, kw_only=True)
class ClipStream:
    source: AudioSource
    volume: float
    rate: int
    pace: Pace = field(default_factory=Pace)

    async def __call__(self, path: str, hear: Callable[[bytes], Awaitable[None]], /) -> bool:
        match await anyio.to_thread.run_sync(self.source.find, path):
            case AudioRefused(reason=reason):
                logger.warning("clip no longer played: %s", reason)
                return False
            case audio:
                pass
        size = 2 * max(1, round(PIECE * self.rate))
        started, sent = self.pace.clock(), 0.0
        while piece := await anyio.to_thread.run_sync(_next_piece, audio.frames, size):
            if isinstance(piece, AudioUnreadable):
                logger.warning("clip cut short: %s", piece.reason)
                return False
            await self.pace.sleep(max(0.0, started + sent - self.pace.ahead - self.pace.clock()))
            await hear(scaled(piece, self.volume))
            sent += duration(piece, self.rate)
        return True

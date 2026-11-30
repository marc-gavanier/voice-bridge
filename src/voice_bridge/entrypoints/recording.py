import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final, Self, assert_never

import anyio

from voice_bridge.configuration.settings import FilesRecordingSettings, NoRecordingSettings
from voice_bridge.features.recording.abilities.record.implementation.record import Recorder, Tap, record
from voice_bridge.features.recording.abilities.record.implementation.wav_files import WavFiles
from voice_bridge.features.recording.domain.take import Cut, Sound, Stream

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from voice_bridge.configuration.settings import RecordingFilesSettings, RecordingSettings
    from voice_bridge.features.speaking.abilities.mix.domain.played import Played
    from voice_bridge.features.speaking.abilities.mix.domain.ports import Reference
    from voice_bridge.features.transport.abilities.carry.domain.received import Frame

logger = logging.getLogger(__name__)

CUT: Final = Cut(silence=1.5, longest=300.0)
PATIENCE: Final = 0.5
JITTER: Final = 0.06

type Heard = Callable[[Frame], Awaitable[None]]


def _kept_nowhere(_played: Played, /) -> None:
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Unrecorded:
    def heard(self, frames: Heard) -> Heard:
        return frames

    @property
    def played(self) -> Reference:
        return _kept_nowhere

    async def keep(self) -> None:
        return None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception: object) -> None:
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Recording:
    recorder: Recorder
    streams: frozenset[Stream]
    sounds_in: MemoryObjectSendStream[Sound]
    sounds_out: MemoryObjectReceiveStream[Sound]
    clock: Callable[[], float]

    def _tap(self, stream: Stream) -> Tap | None:
        return Tap(stream=stream, sounds=self.sounds_in) if stream in self.streams else None

    def heard(self, frames: Heard) -> Heard:
        heard = self._tap(Stream.HEARD)
        if heard is None:
            return frames

        async def tapped(frame: Frame) -> None:
            heard(frame)
            await frames(frame)

        return tapped

    @property
    def played(self) -> Reference:
        played = self._tap(Stream.PLAYED)
        return _kept_nowhere if played is None else played

    async def keep(self) -> None:
        await record(self.recorder, self.sounds_out, self.clock)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception: object) -> None:
        await self.sounds_in.aclose()
        await self.sounds_out.aclose()


def wall_clock(clock: Callable[[], float], now: Callable[[], float]) -> Callable[[float], datetime]:
    offset = now() - clock()

    def wall(at: float) -> datetime:
        return datetime.fromtimestamp(at + offset, tz=UTC).astimezone()

    return wall


def _streams(files: RecordingFilesSettings) -> frozenset[Stream]:
    return frozenset({stream for stream, kept in ((Stream.HEARD, files.heard), (Stream.PLAYED, files.played)) if kept})


def _in_files(
    settings: FilesRecordingSettings, rate: int, clock: Callable[[], float], now: Callable[[], float]
) -> Recording:
    files = settings.files
    streams = _streams(files)
    kept = ", ".join(sorted(stream.value for stream in streams)) or "nothing"
    logger.info("recording %s to %s", kept, files.directory)
    sounds_in, sounds_out = anyio.create_memory_object_stream[Sound](math.inf)
    takes = WavFiles(
        directory=files.directory,
        rate=rate,
        jitter=JITTER,
        wall=wall_clock(clock, now),
        kept=None if settings.retention == "forever" else settings.retention,
    )
    return Recording(
        recorder=Recorder(takes=takes, cut=CUT, patience=PATIENCE),
        streams=streams,
        sounds_in=sounds_in,
        sounds_out=sounds_out,
        clock=clock,
    )


def chosen_recording(
    settings: RecordingSettings, rate: int, clock: Callable[[], float], now: Callable[[], float]
) -> Recording | Unrecorded:
    match settings:
        case NoRecordingSettings():
            return Unrecorded()
        case FilesRecordingSettings():
            return _in_files(settings, rate, clock, now)
        case _:
            assert_never(settings)

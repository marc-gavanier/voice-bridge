from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio

from voice_bridge.features.recording.domain.take import Cut, Sound, Stream, Take, advance

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from anyio.abc import ObjectReceiveStream
    from anyio.streams.memory import MemoryObjectSendStream

    from voice_bridge.features.recording.abilities.record.domain.ports import Audio, Takes


@dataclass(frozen=True, slots=True, kw_only=True)
class Recorder:
    takes: Takes
    cut: Cut
    patience: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Tap:
    stream: Stream
    sounds: MemoryObjectSendStream[Sound]

    def __call__(self, audio: Audio, /) -> None:
        self.sounds.send_nowait(Sound(stream=self.stream, pcm=audio.pcm, at=audio.at))


async def _receive_or_none(sounds: ObjectReceiveStream[Sound], patience: float) -> Sound | None:
    with anyio.move_on_after(patience):
        return await sounds.receive()
    return None


async def _with_pauses(sounds: ObjectReceiveStream[Sound], patience: float) -> AsyncGenerator[Sound | None]:
    try:
        while True:
            yield await _receive_or_none(sounds, patience)
    except anyio.EndOfStream:
        return


async def _keep(takes: Takes, each: tuple[Take, ...]) -> None:
    for take in each:
        await takes.keep(take)


async def record(recorder: Recorder, sounds: ObjectReceiveStream[Sound], clock: Callable[[], float]) -> None:
    ongoing: tuple[Take, ...] = ()
    try:
        async for sound in _with_pauses(sounds, recorder.patience):
            ongoing, finished = advance(ongoing, sound, clock(), recorder.cut)
            await _keep(recorder.takes, finished)
    finally:
        with anyio.CancelScope(shield=True):
            await _keep(recorder.takes, ongoing)

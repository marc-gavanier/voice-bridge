from dataclasses import dataclass
from typing import TYPE_CHECKING

from voice_bridge.features.recording.domain.take import Heard, Take, advance
from voice_bridge.libraries.audio.pcm import duration

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Callable

    from voice_bridge.features.recording.abilities.record.domain.ports import Sound, Takes


@dataclass(frozen=True, slots=True, kw_only=True)
class Recorder:
    takes: Takes
    rate: int
    silence: float = 1.5


def _heard(recorder: Recorder, sound: Sound) -> Heard:
    return Heard(
        pcm=sound.pcm, at=sound.at, frame_number=sound.frame_number, duration=duration(sound.pcm, recorder.rate)
    )


async def record(recorder: Recorder, ticks: AsyncIterable[Sound | None], clock: Callable[[], float]) -> None:
    take: Take | None = None
    async for tick in ticks:
        heard = None if tick is None else _heard(recorder, tick)
        take, finished = advance(take, heard, clock(), recorder.silence)
        if finished:
            await recorder.takes.keep(finished)
